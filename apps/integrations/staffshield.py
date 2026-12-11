"""StaffShield security training (staffshield.io), run from here.

- Settings › Integrations › StaffShield: paste the connection code from StaffShield (Owner › Weststar ONE). It holds
  StaffShield's address, an API key for this app and the secret for sign-in links. Stored encrypted.
- A client's Training tab: "Add to StaffShield" (paid add-on, so only clients you add). Name, industry, main contact and
  status are pushed when they change; making a client Inactive/Former or archiving it removes it from StaffShield.
- Totals (seats, finished, due date) come back every hour. Only counts are stored here: no names, emails or scores.
- Billing: seats × the price per seat go on the client's recurring invoice when it's made; a client with no
  recurring invoice gets its own draft invoice on the 1st.
- The StaffShield button signs staff straight in: admins and managers as StaffShield admins; help desk and techs with
  enroll / add staff / remind only, limited to the clients they can see here.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from apps.core.models import Setting

REF = "wone:"
USER_AGENT = "WeststarONE-StaffShield/1.0 (+https://weststarmsp.com)"
ADMIN_ROLES = ("admin", "manager")
HELPDESK_ROLES = ("help_desk", "tech")


class StaffShieldError(Exception):
    pass


# ── settings ──
def cfg() -> dict:
    try:
        raw = json.loads(Setting.get("staffshield.connection", "") or "{}")
    except ValueError:
        raw = {}
    return {"url": (raw.get("url") or "").rstrip("/"), "key_id": raw.get("key_id", ""), "secret": raw.get("secret", ""), "sso_secret": raw.get("sso_secret", "")}


def configured() -> bool:
    c = cfg()
    return bool(c["url"] and c["key_id"] and c["secret"] and c["sso_secret"])


def parse_code(code: str) -> dict:
    code = "".join((code or "").split())
    if not code.startswith("ssc1."):
        raise StaffShieldError("That isn't a StaffShield connection code (it starts with ssc1.).")
    try:
        body = code[5:]
        d = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (ValueError, UnicodeDecodeError):
        raise StaffShieldError("That connection code is damaged. Copy it again from StaffShield.") from None
    if d.get("v") != 1 or not all(isinstance(d.get(k), str) and d.get(k) for k in ("url", "key_id", "secret", "sso_secret")):
        raise StaffShieldError("That connection code is incomplete. Copy it again from StaffShield.")
    if not d["url"].startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise StaffShieldError("StaffShield's address in that code isn't https.")
    return {"url": d["url"].rstrip("/"), "key_id": d["key_id"], "secret": d["secret"], "sso_secret": d["sso_secret"]}


def save_connection(c: dict, user=None) -> None:
    Setting.put("staffshield.connection", json.dumps(c), secret=True, user=user)


def seat_price() -> Decimal:
    try:
        return max(Decimal("0"), Decimal(Setting.get("staffshield.seat_price", "0") or "0"))
    except InvalidOperation:
        return Decimal("0")


def price_for(link) -> Decimal:
    """What this client pays per trainee a month: its own price when its contract set one, else the standard price."""
    return link.seat_price if link is not None and link.seat_price is not None else seat_price()


def billing_on(link=None) -> bool:
    return Setting.get("staffshield.billing", "true") == "true" and price_for(link) > 0


def line_text() -> str:
    return Setting.get("staffshield.line_text", "") or "StaffShield security awareness training"


# ── HTTP ──
def _http(method: str, url: str, body: bytes, headers: dict) -> tuple[int, object]:
    """Returns (status, parsed JSON or text). Tests replace this function."""
    req = urllib.request.Request(url, data=body if method != "GET" else None, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 — https address from the connection code
            raw, code = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read().decode("utf-8", "replace"), e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise StaffShieldError(f"Couldn't reach StaffShield: {getattr(e, 'reason', e)}") from e
    try:
        return code, json.loads(raw) if raw else None
    except ValueError:
        return code, raw


def api(method: str, path: str, payload: dict | None = None, c: dict | None = None) -> dict:
    """Signed call to StaffShield's API v1 (X-Key-Id / X-Timestamp / X-Signature over METHOD\\nPATH\\nTS\\nsha256(body))."""
    c = c or cfg()
    if not (c["url"] and c["key_id"] and c["secret"]):
        raise StaffShieldError("StaffShield isn't connected. Settings › Integrations › StaffShield.")
    body = b"" if payload is None else json.dumps(payload).encode()
    full = "/api/v1" + path
    sign_path = full.split("?", 1)[0]
    ts = str(int(time.time()))
    canonical = f"{method}\n{sign_path}\n{ts}\n{hashlib.sha256(body).hexdigest()}"
    sig = hmac.new(c["secret"].encode(), canonical.encode(), hashlib.sha256).hexdigest()
    code, data = _http(method, c["url"] + full, body, {"X-Key-Id": c["key_id"], "X-Timestamp": ts, "X-Signature": sig,
                                                       "Content-Type": "application/json", "Accept": "application/json",
                                                       # Cloudflare's Browser Integrity Check blocks Python's default
                                                       # "Python-urllib" user agent (error 1010), so say who we are.
                                                       "User-Agent": USER_AGENT})
    if code >= 400 or not isinstance(data, dict):
        msg = (data.get("error") or {}).get("message") if isinstance(data, dict) and isinstance(data.get("error"), dict) else None
        raise StaffShieldError(f"StaffShield said {code}: {msg or str(data)[:200]}")
    return data


def test(c: dict | None = None) -> str:
    d = api("GET", "/ping", c=c)
    data = d.get("data") if isinstance(d.get("data"), dict) else {}
    return str(data.get("partner") or "")


# ── clients ──
def wanted_active(client) -> bool:
    return client.archived_at is None and client.status in ("Active", "Lead")


def client_payload(client) -> dict:
    main = client.contacts.filter(is_primary=True, archived_at__isnull=True).first() if hasattr(client, "contacts") else None
    link = getattr(client, "staffshield", None)
    return {"name": client.name[:150], "external_ref": f"{REF}{client.pk}", "industry": (client.industry or "")[:100],
            "contact_name": (main.name if main else "")[:120], "contact_email": ((main.email if main else "") or client.email or "")[:190].lower(),
            "contact_phone": ((main.phone or main.mobile) if main else client.phone or "")[:40], "timezone": client.hours_timezone or "",
            "status": "active" if (link is None or link.enabled) and wanted_active(client) else "archived"}


def push(link) -> None:
    """Send this client's details (and whether it's in StaffShield at all) to StaffShield."""
    payload = client_payload(link.client)
    if payload["contact_email"] and "@" not in payload["contact_email"]:
        payload["contact_email"] = ""
    if link.ss_client_id is None and payload["status"] == "archived":
        link.dirty = False
        link.save(update_fields=["dirty"])
        return
    try:
        d = api("POST", "/clients", payload)       # upsert on external_ref
        link.ss_client_id = d["data"]["id"]
        if payload["status"] == "archived":      # POST doesn't archive an existing client; PATCH does
            api("PATCH", f"/clients/{link.ss_client_id}", {"status": "archived"})
        link.dirty, link.last_error, link.pushed_at = False, "", timezone.now()
    except StaffShieldError as e:
        link.last_error = str(e)[:300]
    link.save(update_fields=["ss_client_id", "dirty", "last_error", "pushed_at"])
    if link.last_error:
        raise StaffShieldError(link.last_error)


# ── clients that were already in StaffShield before the connection ──
def remote_clients() -> list[dict]:
    """Every client in StaffShield (active and archived), all pages."""
    out, page = [], 1
    while page <= 50:
        d = api("GET", f"/clients?status=all&per_page=100&page={page}")
        out += [r for r in d.get("data", []) if isinstance(r, dict)]
        meta = d.get("meta") or {}
        if page >= int(meta.get("total_pages") or 1):
            break
        page += 1
    return out


def _norm(name: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    words = [w for w in s.split() if w not in ("llc", "inc", "pllc", "pc", "pa", "ltd", "co", "company", "corp", "corporation", "the", "dds", "dmd", "md", "and")]
    return " ".join(words)


def _similar(a: str, b: str) -> float:
    """0..1: how alike two normalized names are (word overlap and spelling)."""
    from difflib import SequenceMatcher
    if not a or not b:
        return 0.0
    wa, wb = set(a.split()), set(b.split())
    overlap = len(wa & wb) / max(1, min(len(wa), len(wb)))      # "sunrise dental" vs "sunrise dental group" = 1.0
    return max(SequenceMatcher(None, a, b).ratio(), overlap * 0.95 if len(wa & wb) >= 1 and min(len(wa), len(wb)) >= 1 else 0)


SURE = ("linked in the old app", "same name", "contact email domain")


def suggest(one_client_list=None, remote=None) -> list[dict]:
    """StaffShield clients not linked yet, each with the Weststar ONE client it most likely is:
    1) the old app's link (external_ref "MF-<old client id>" = this app's legacy_id), 2) the same name (ignoring
    LLC/Inc/Co. and punctuation), 3) the contact email's domain in the client's email domains, 4) a close name
    (e.g. "Sunrise Dental" vs "Sunrise Dental Group") — those last ones are shown for a person to check."""
    from apps.crm.models import Client

    from .models import StaffShieldLink
    remote = remote_clients() if remote is None else remote
    taken = set(StaffShieldLink.objects.filter(ss_client_id__isnull=False).values_list("client_id", flat=True)) if one_client_list is None else set()
    clients = [c for c in (one_client_list if one_client_list is not None else
                           Client.objects.filter(archived_at__isnull=True).only("id", "name", "legacy_id", "email_domains", "email", "status"))
               if c.pk not in taken]
    by_legacy = {c.legacy_id: c for c in clients if c.legacy_id}
    by_name = {}
    for c in clients:
        by_name.setdefault(_norm(c.name), c)
    by_domain = {}
    for c in clients:
        for dom in [d.strip().lower().lstrip("@") for d in (c.email_domains or "").replace(";", ",").split(",") if d.strip()] + \
                   ([c.email.split("@", 1)[1].lower()] if c.email and "@" in c.email else []):
            if dom not in ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "icloud.com", "msn.com", "live.com"):
                by_domain.setdefault(dom, c)
    rows, used = [], set()
    for r in remote:
        ref = r.get("external_ref") or ""
        if ref.startswith(REF):
            continue
        name = _norm(r.get("name", ""))
        email = (r.get("contact_email") or "").lower()
        match, why = None, ""
        if ref.upper().startswith("MF-") and ref[3:].isdigit() and int(ref[3:]) in by_legacy:
            match, why = by_legacy[int(ref[3:])], "linked in the old app"
        elif name and name in by_name:
            match, why = by_name[name], "same name"
        elif email.count("@") == 1 and email.split("@")[1] in by_domain:
            match, why = by_domain[email.split("@")[1]], "contact email domain"
        else:
            best, score = None, 0.0
            for c in clients:
                sc = _similar(name, _norm(c.name))
                if sc > score:
                    best, score = c, sc
            if best is not None and score >= 0.8:
                match, why = best, f"similar name ({round(score * 100)}%) — check it"
        rows.append({"ss": r, "match": match, "why": why, "sure": why in SURE})
    # one Weststar ONE client can only take one StaffShield client: keep the surest, the rest go back to "choose"
    rows.sort(key=lambda x: (not x["sure"], x["match"] is None))
    for row in rows:
        if row["match"] is not None:
            if row["match"].pk in used:
                row["match"], row["why"], row["sure"] = None, "another StaffShield client already matches the same client here", False
            else:
                used.add(row["match"].pk)
    rows.sort(key=lambda x: (x["match"] is None, not x["sure"], (x["ss"].get("name") or "").lower()))
    return rows


def auto_link(user=None) -> dict:
    """Link every StaffShield client whose match is certain (old app's link, same name, or email domain) to its
    client here, and send Weststar ONE's names over. Close-name guesses wait for a person on the settings page."""
    linked, problems = [], []
    for row in suggest():
        if row["match"] is None or not row["sure"]:
            continue
        try:
            link_existing(row["match"], row["ss"]["id"], user)
            linked.append(row["match"].name)
        except StaffShieldError as e:
            problems.append(f"{row['ss'].get('name')}: {e}")
    if linked:
        pull_totals()
    return {"linked": linked, "problems": problems}


def link_existing(client, ss_client_id: int, user=None):
    """Tie a client that's already in StaffShield to this Weststar ONE client (keeps all its training), then send
    Weststar ONE's details over. Seats are billed from now on."""
    from .models import StaffShieldLink
    if StaffShieldLink.objects.filter(ss_client_id=ss_client_id).exclude(client=client).exists():
        raise StaffShieldError("That StaffShield client is already linked to another client here.")
    api("PATCH", f"/clients/{int(ss_client_id)}", {"external_ref": f"{REF}{client.pk}"})
    link, _ = StaffShieldLink.objects.get_or_create(client=client)
    link.ss_client_id, link.enabled, link.dirty = int(ss_client_id), True, True
    if not link.added_at:
        link.added_at, link.added_by = timezone.now(), user
    link.save()
    push(link)
    return link


def add(client, user=None):
    from .models import StaffShieldLink
    if not StaffShieldLink.objects.filter(client=client, ss_client_id__isnull=False).exists():
        # Already in StaffShield from before the connection (same old-app link or same name)? Use it, don't duplicate it.
        for row in suggest([client]):
            if row["match"] is not None:
                link_existing(client, row["ss"]["id"], user)
                pull_totals()
                return StaffShieldLink.objects.get(client=client)
    link, _ = StaffShieldLink.objects.get_or_create(client=client)
    link.enabled, link.dirty = True, True
    if not link.added_at:
        link.added_at, link.added_by = timezone.now(), user
    link.save()
    push(link)
    pull_totals()
    return link


def remove(client):
    link = getattr(client, "staffshield", None)
    if link is None:
        return
    link.enabled, link.dirty = False, True
    link.save(update_fields=["enabled", "dirty"])
    push(link)


def pull_totals() -> int:
    from .models import StaffShieldLink
    d = api("GET", f"/clients/summary?external_ref_prefix={REF}")
    rows = {r.get("external_ref"): r for r in d.get("data", []) if isinstance(r, dict)}
    n = 0
    for link in StaffShieldLink.objects.select_related("client"):
        r = rows.get(f"{REF}{link.client_id}")
        if not r:
            continue
        link.ss_client_id = r.get("id") or link.ss_client_id
        link.seats, link.learners, link.completed = int(r.get("seats") or 0), int(r.get("learners") or 0), int(r.get("completed") or 0)
        link.not_finished, link.certificates_12mo = int(r.get("not_finished") or 0), int(r.get("certificates_12mo") or 0)
        try:
            link.next_due = date.fromisoformat(r["next_due"]) if r.get("next_due") else None
        except ValueError:
            link.next_due = None
        link.totals_at = timezone.now()
        link.save()
        n += 1
    Setting.put("staffshield.last_sync", timezone.now().isoformat())
    return n


def sync() -> dict:
    """Background job: push changed clients, then refresh totals (hourly)."""
    from .models import StaffShieldLink
    if not configured():
        return {"skipped": "not connected"}
    pushed = errors = 0
    for link in StaffShieldLink.objects.filter(dirty=True).select_related("client"):
        try:
            push(link)
            pushed += 1
        except StaffShieldError:
            errors += 1
    last = Setting.get("staffshield.last_sync", "")
    pulled = None
    try:
        stale = not last or (timezone.now() - timezone.datetime.fromisoformat(last)).total_seconds() > 3600
    except ValueError:
        stale = True
    linked = []
    if stale:
        try:
            linked = auto_link()["linked"]
            pulled = pull_totals()
            Setting.put("staffshield.last_error", "")
        except StaffShieldError as e:
            Setting.put("staffshield.last_error", str(e)[:300])
            errors += 1
    return {"pushed": pushed, "linked": len(linked), "totals": pulled, "errors": errors}


def mark_dirty(client_id: int) -> None:
    from .models import StaffShieldLink
    StaffShieldLink.objects.filter(client_id=client_id).update(dirty=True)


# ── sign-in links ──
def role_for(user) -> str | None:
    if not user.is_active:
        return None
    if user.role in ADMIN_ROLES and not user.scoped_clients.exists():
        return "admin"
    if user.role in HELPDESK_ROLES or user.scoped_clients.exists():
        return "helpdesk"
    return None


def sign_in_url(user, client=None) -> str:
    c = cfg()
    role = role_for(user)
    if not configured() or role is None:
        raise StaffShieldError("StaffShield isn't available for your login.")
    scoped = list(user.scoped_clients.values_list("id", flat=True))
    now = int(time.time())
    claims = {"v": 1, "iss": "weststar-one", "email": user.email.lower(), "name": user.name or user.email, "role": role,
              "clients": [f"{REF}{i}" for i in scoped] if scoped else None, "iat": now, "exp": now + 60,
              "nonce": secrets.token_urlsafe(24)}
    if client is not None:
        claims["go"] = f"{REF}{client.pk}"
    payload = base64.urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(c["sso_secret"].encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{c['url']}/sso/weststar-one/?t={payload}.{sig}"


# ── billing ──
MONTHS = {"Month": 1, "Quarter": 3, "Year": 12}


def invoice_line(link, months: int = 1) -> dict | None:
    """{description, qty, rate} for this client's seats, or None when there's nothing to bill."""
    if not billing_on(link) or not link.enabled or link.seats <= 0 or not wanted_active(link.client):
        return None
    rate = (price_for(link) * months).quantize(Decimal("0.01"))
    period = "" if months == 1 else f" ({months} months)"
    return {"description": f"{line_text()}{period}: {link.seats} trainee{'s' if link.seats != 1 else ''}", "qty": link.seats, "rate": rate}


def add_to_recurring(inv, schedule) -> bool:
    """Called when a recurring invoice is made: add the client's StaffShield seats as a line."""
    from apps.billing.models import InvoiceLine
    link = getattr(schedule.client, "staffshield", None)
    month = inv.invoice_date.strftime("%Y-%m")
    if link is None or link.billed_month == month:
        return False
    ln = invoice_line(link, MONTHS.get(schedule.frequency, 1))
    if not ln:
        return False
    InvoiceLine.objects.create(invoice=inv, description=ln["description"], qty=ln["qty"], rate=ln["rate"], taxable=False, sort_order=999)
    link.billed_month = month
    link.save(update_fields=["billed_month"])
    return True


def monthly_invoices() -> dict:
    """On the 1st: a draft invoice for each StaffShield client that has no active recurring invoice to carry the seats."""
    from django.db import transaction

    from apps.billing.models import Invoice, InvoiceLine, RecurringInvoice
    from apps.core.numbering import next_number

    from .models import StaffShieldLink
    today = timezone.localdate()
    month = today.strftime("%Y-%m")
    if not configured() or Setting.get("staffshield.billing", "true") != "true" or today.day > 5:
        return {"created": 0}
    created = 0
    for link in StaffShieldLink.objects.filter(enabled=True).exclude(billed_month=month).select_related("client"):
        if RecurringInvoice.objects.filter(client=link.client, status="Active", archived_at__isnull=True).exists():
            continue   # its recurring invoice carries the seats
        ln = invoice_line(link)
        if not ln:
            continue
        with transaction.atomic():
            inv = Invoice.objects.create(number=next_number("invoice"), client=link.client, status="Draft", invoice_date=today,
                                         due_date=today + timezone.timedelta(days=link.client.net_terms or 30), tax_rate=link.client.tax_rate,
                                         scope=f"{line_text()} — {today:%B %Y}")
            InvoiceLine.objects.create(invoice=inv, description=ln["description"], qty=ln["qty"], rate=ln["rate"], taxable=False, sort_order=0)
            inv.recalc()
            link.billed_month = month
            link.save(update_fields=["billed_month"])
        created += 1
    return {"created": created}


# ── trainees: a client's contacts sent to StaffShield as people to train ──
def _rows(d) -> list:
    return d.get("data") if isinstance(d.get("data"), list) else []


def open_enrollments(link) -> list[dict]:
    """The client's open training rosters in StaffShield: [{id, courses, due_date, learners}]."""
    out = []
    for e in _rows(api("GET", f"/clients/{link.ss_client_id}/enrollments?status=active&per_page=50")):
        stats = e.get("stats") if isinstance(e.get("stats"), dict) else {}
        out.append({"id": e.get("id"), "courses": e.get("course_names") or ", ".join(e.get("courses") or []), "due_date": e.get("due_date") or "",
                    "learners": stats.get("learners", "")})
    return out


def courses() -> list[dict]:
    return [{"key": c.get("key"), "name": c.get("name") or c.get("key"), "minutes": c.get("minutes")} for c in _rows(api("GET", "/courses")) if c.get("key")]


def add_trainees(link, people: list[dict], send_emails=False, enrollment_id=None, course_keys=None, due_date="") -> dict:
    """Send people ({name, email}) to StaffShield as trainees: onto an open roster, or onto a new one for the picked courses.
    Returns {"added": n, "already": n, "invalid": [...]}. Names and emails are not kept here afterwards."""
    if not people:
        raise StaffShieldError("Tick at least one person.")
    if enrollment_id:
        d = api("POST", f"/enrollments/{int(enrollment_id)}/learners", {"learners": people, "send_emails": bool(send_emails)}).get("data") or {}
        rows = d.get("learners") or []
        added = sum(1 for r in rows if r.get("created"))
        out = {"added": added, "already": len(rows) - added, "invalid": d.get("invalid") or []}
    else:
        if not course_keys:
            raise StaffShieldError("Pick at least one course for the new training.")
        body = {"courses": list(course_keys), "learners": people, "send_learner_emails": bool(send_emails), "send_manager_email": False}
        if due_date:
            body["due_date"] = due_date
        d = api("POST", f"/clients/{link.ss_client_id}/enrollments", body).get("data") or {}
        out = {"added": len(d.get("learners") or []), "already": 0, "invalid": []}
    pull_totals()
    return out
