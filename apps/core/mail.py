"""Sending email with the settings in Settings › Email: Google Workspace / Gmail SMTP (or any SMTP), or
SMTP2GO over HTTPS — for servers whose hosting company blocks outgoing email ports (DigitalOcean does).

Nothing here raises: if email isn't set up, or the mail server refuses, the problem is logged and
the caller carries on (a ticket reply is still saved even when its email can't be sent).
"""
import json
import logging
import re
import secrets
import smtplib
import socket
import urllib.error
import urllib.request
from email.utils import formataddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.mail.backends.smtp import EmailBackend
from django.template.loader import render_to_string

from .models import Setting

log = logging.getLogger("weststar.mail")
_ADDR = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
_MSGID = re.compile(r"<[^<>\s]+@[^<>\s]+>")


GMAIL_API = "Google Workspace (Gmail API)"


def provider() -> str:
    p = Setting.get("email.provider", "")
    if p == GMAIL_API:
        return "gmail"
    return "smtp2go" if p == "SMTP2GO (HTTPS)" else "smtp"


def test(to: str) -> str:
    """Sends a test email. Returns '' when it worked, otherwise the problem in plain words."""
    if not configured():
        return {"smtp2go": "Paste the SMTP2GO API key first.", "gmail": "Click “Connect Google mailbox” first."}.get(
            provider(), "Fill in the SMTP host, username and password first.")
    msg = EmailMultiAlternatives(subject="Test email from Weststar ONE", body="Sending email from Weststar ONE works.", from_email=from_address(), to=[to])
    try:
        _deliver(msg)
        return ""
    except Exception as e:  # noqa: BLE001
        return explain(e)


def explain(e: Exception) -> str:
    text = str(e)
    if provider() == "gmail":
        return text[:400]
    if provider() == "smtp2go":
        return f"SMTP2GO said: {text[:300]}"
    if "535" in text or "Username and Password not accepted" in text:
        return "Google didn't accept the username or app password. Make a new app password for this mailbox and paste it in."
    if isinstance(e, (OSError, socket.timeout)) and not isinstance(e, socket.gaierror):
        port = Setting.get("email.smtp_port", "587") or "587"
        if not port_open(Setting.get("email.smtp_host") or "smtp.gmail.com", int(port)) and port_open("gmail.googleapis.com", 443):
            return (f"This server can't open a connection to {Setting.get('email.smtp_host') or 'smtp.gmail.com'} on port {port}, but web (HTTPS) "
                    "connections work. Click “Check this server's connections” below to see exactly what's open. Fix: “Connect Google "
                    "mailbox” (sends through Google over HTTPS) or SMTP2GO.")
    return f"The mail server said: {text[:300]}"


def port_open(host: str, port: int, timeout=6) -> bool:
    """Can this server open a connection to host:port over IPv4?"""
    try:
        for *_x, sa in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
            with socket.create_connection(sa[:2], timeout=timeout):
                return True
    except OSError:
        return False
    return False


def configured() -> bool:
    if provider() == "gmail":
        from . import gmail
        return gmail.connected()
    if provider() == "smtp2go":
        return bool(Setting.get("email.smtp2go_api_key") and (Setting.get("email.from_address") or Setting.get("email.smtp_user")))
    return bool(Setting.get("email.smtp_host") and Setting.get("email.smtp_user") and Setting.get("email.smtp_password"))


def _deliver(msg: EmailMultiAlternatives) -> None:
    if provider() == "gmail":
        from . import gmail
        gmail.send_raw(msg.message().as_bytes())
        return
    if provider() != "smtp2go":
        msg.connection = _connection()
        msg.send()
        return
    _smtp2go(msg)


def clean_address(a: str) -> str:
    """One usable address ('Name <a@b.com>' or 'a@b.com') or '' — strips stray spaces, commas, angle junk and line breaks."""
    from email.utils import parseaddr
    name, addr = parseaddr(" ".join(str(a or "").split()).strip(" ,;"))
    addr = addr.strip(" .,;<>\"'")
    if not _ADDR.match(addr):
        return ""
    name = " ".join(name.replace('"', "").split())
    return formataddr((name, addr)) if name else addr


def clean_ids(values) -> list[str]:
    """Message-IDs as mail servers want them: '<id@host>', one token each, no line breaks; our own placeholders dropped."""
    out = []
    for v in values or []:
        for tok in _MSGID.findall(str(v or "")):
            if not tok.endswith("@local>") and tok not in out:
                out.append(tok)
    return out


def _header_value(v) -> str:
    return " ".join(str(v or "").split())[:900]


def _smtp2go(msg: EmailMultiAlternatives) -> None:
    import base64
    import mimetypes
    html = next((c for c, mime in getattr(msg, "alternatives", []) if mime == "text/html"), None)
    headers = [{"header": k, "value": _header_value(v)} for k, v in msg.extra_headers.items() if _header_value(v)]
    reply = [a for a in (clean_address(x) for x in (msg.reply_to or [])) if a]
    if reply:
        headers.append({"header": "Reply-To", "value": ", ".join(reply)})
    files = [{"filename": (a[0] or "attachment")[:200], "fileblob": base64.b64encode(a[1] if isinstance(a[1], bytes) else a[1].encode()).decode(),
              "mimetype": a[2] or mimetypes.guess_type(a[0] or "")[0] or "application/octet-stream"}
             for a in msg.attachments if isinstance(a, tuple) and a[1]]
    to = list(dict.fromkeys(a for a in (clean_address(x) for x in msg.to) if a))
    cc = list(dict.fromkeys(a for a in (clean_address(x) for x in (msg.cc or [])) if a and a not in to))
    if not to:
        raise RuntimeError(f"No usable email address in: {', '.join(msg.to) or '(nothing)'}")
    body = {"sender": clean_address(msg.from_email) or msg.from_email, "to": to, "cc": cc or None, "subject": " ".join((msg.subject or "").split()) or "(no subject)",
            "text_body": msg.body or " ", "html_body": html, "custom_headers": headers or None, "attachments": files or None}
    try:
        _smtp2go_post(body)
    except Smtp2goRejected as e:
        # SMTP2GO refused the request itself (not the mailbox). The usual cause is a header it won't take, so send the
        # email without the conversation-threading headers rather than not at all.
        keep = [h for h in headers if h["header"] == "Reply-To"]
        if keep == headers:
            raise
        log.warning("SMTP2GO refused the headers on %r; sending without them", msg.subject)
        try:  # shown in Settings › Email sending, so the cause can be fixed for good
            from django.utils import timezone
            Setting.put("email.smtp2go_refused", f"{timezone.localtime():%b %-d, %-I:%M %p}: {str(e)[:300]}")
        except Exception:  # noqa: BLE001, S110
            pass
        _smtp2go_post({**body, "custom_headers": keep or None})


class Smtp2goRejected(RuntimeError):
    """SMTP2GO said the request was malformed (as opposed to a bad key, a blocked sender, a bounced address…)."""


def _smtp2go_post(body: dict) -> None:
    req = urllib.request.Request("https://api.smtp2go.com/v3/email/send", data=json.dumps({k: v for k, v in body.items() if v}).encode(),
                                 headers={"Content-Type": "application/json", "X-Smtp2go-Api-Key": Setting.get("email.smtp2go_api_key"),
                                          "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 — fixed https URL
            data = json.loads(r.read() or b"{}").get("data", {})
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read() or b"{}").get("data", {})
        except ValueError:
            data = {}
        text = data.get("error") or f"HTTP {e.code}"
        detail = data.get("field_validation_errors")
        if detail:  # which field SMTP2GO didn't like, in its words
            d = detail if isinstance(detail, dict) else {"message": str(detail)}
            text = f"{d.get('fieldname', 'request')}: {d.get('message', '')} — {text}"[:600]
        if detail or "json data" in text or "NON_VALIDATING" in str(data.get("error_code", "")):
            raise Smtp2goRejected(text) from e
        raise RuntimeError(text) from e
    if not data.get("succeeded"):
        raise RuntimeError(data.get("error") or str((data.get("failures") or ["not accepted"])[0]))


def _ipv4_first(host, port, timeout):
    """Connect over IPv4 first (Docker networks often have no IPv6 route: "Network is unreachable"), then IPv6."""
    last = None
    infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    for _f, _t, _p, _c, sa in sorted(infos, key=lambda i: i[0] != socket.AF_INET):
        try:
            return socket.create_connection(sa[:2], timeout)
        except OSError as e:
            last = e
    raise last or OSError("no address for " + host)


class _SMTP(smtplib.SMTP):
    def _get_socket(self, host, port, timeout):
        return _ipv4_first(host, port, timeout)


class _SMTPSSL(smtplib.SMTP_SSL):
    def _get_socket(self, host, port, timeout):
        sock = _ipv4_first(host, port, timeout)
        return self.context.wrap_socket(sock, server_hostname=self._host)


class _Backend(EmailBackend):
    @property
    def connection_class(self):
        return _SMTPSSL if self.use_ssl else _SMTP


def diagnose() -> list[tuple[str, str, bool, str]]:
    """Settings › Email sending › Check this server's connections: plain facts instead of guesses."""
    checks = [("Gmail SMTP", "smtp.gmail.com", 587), ("Gmail SMTP (SSL)", "smtp.gmail.com", 465), ("Office 365 SMTP", "smtp.office365.com", 587),
              ("Gmail IMAP (email to ticket)", "imap.gmail.com", 993), ("Google API (HTTPS)", "gmail.googleapis.com", 443),
              ("SMTP2GO API (HTTPS)", "api.smtp2go.com", 443), ("SMTP2GO SMTP alt port", "mail.smtp2go.com", 2525)]
    out = []
    for label, host, port in checks:
        for fam, name in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6")):
            try:
                sa = socket.getaddrinfo(host, port, fam, socket.SOCK_STREAM)[0][4]
            except OSError:
                out.append((label, f"{host}:{port} {name}", False, "no address"))
                continue
            t0 = __import__("time").monotonic()
            try:
                with socket.create_connection(sa[:2], timeout=6):
                    out.append((label, f"{host}:{port} {name}", True, f"open ({int((__import__('time').monotonic() - t0) * 1000)} ms)"))
            except TimeoutError:
                out.append((label, f"{host}:{port} {name}", False, "timed out — blocked by a firewall"))
            except OSError as e:
                out.append((label, f"{host}:{port} {name}", False, e.strerror or str(e)))
    return out


def _connection():
    try:
        port = int(Setting.get("email.smtp_port", "587") or 587)
    except ValueError:
        port = 587
    return _Backend(
        host=Setting.get("email.smtp_host"), port=port, username=Setting.get("email.smtp_user"),
        password=Setting.get("email.smtp_password"), use_tls=port == 587, use_ssl=port == 465, timeout=15,
    )


def from_address() -> str:
    addr = Setting.get("email.from_address") or Setting.get("email.smtp_user") or Setting.get("email.gmail_address")
    name = Setting.get("email.from_name") or Setting.get("company.name") or Setting.get("brand.app_name", "Weststar ONE")
    return formataddr((name, addr))


CTA = {  # button on the branded HTML version
    "email/ticket_reply": "View or reply in the portal", "email/ticket_received": "Follow your ticket", "email/ticket_closed": "See the ticket",
    "email/payment_receipt": "See your invoices", "email/autopay_failed": "View & pay invoice", "email/autopay_setup_link": "Set up AutoPay",
    "email/portal_magic": "Sign in", "email/portal_reset": "Choose a new password", "email/portal_invite": "Set up your account",
    "email/portal_secure_notice": "Read the message", "email/portal_staff_notice": "Open in Weststar One", "email/invoice": "View & pay invoice", "email/late_fee": "Pay now",
    "email/quote": "Review & approve quote", "email/contract": "Review & sign",
    "email/payment_reminder": "View & pay invoice", "email/statement": "Pay the oldest invoice",
    "email/morning_summary": "Open Weststar ONE", "email/staff_new_ticket": "Open the ticket", "email/staff_client_reply": "Open the ticket", "email/renewals": "See renewals",
}


def brand() -> dict:
    from django.conf import settings

    from .branding import logo_is_light, logo_url
    logo = logo_url()
    site = Setting.get("company.website", "")
    return {"brand_color": Setting.get("brand.color", "") or "#0A4B85",
            "logo_light": logo_is_light(),
            "logo_abs": (settings.APP_URL + logo) if logo and not Setting.get("brand.logo", "").endswith(".svg") else "",
            "company_tagline": Setting.get("company.tagline", ""), "company_address": " ".join(Setting.get("company.address", "").split()),
            "company_phone": Setting.get("company.phone", ""), "company_website": site,
            "company_website_short": site.replace("https://", "").replace("http://", "").rstrip("/")}


def render_html(template: str, ctx: dict, text: str, subject: str) -> str:
    """The branded HTML version of every email: logo, brand colour, a button, company footer."""
    from django.utils.html import linebreaks, urlize
    from django.utils.safestring import mark_safe
    try:
        return render_to_string(f"{template}.html", {**brand(), **ctx, "subject": subject})
    except Exception:  # noqa: BLE001 — no special design: use the shared layout
        pass
    link = ctx.get("link", "")
    t = ctx.get("t")
    is_ticket = t is not None and hasattr(t, "number")
    drop = ("You can also just reply", f"Ticket {getattr(t, 'number', '§')}:")  # shown by the layout already
    lines = [ln for ln in text.splitlines() if not (link and link in ln) and not ln.strip().startswith(drop)]  # the button replaces the bare link
    while lines and not lines[-1].strip():
        lines.pop()
    lines, sig_name = _split_signature(lines)
    body = "\n".join(lines)
    b = brand()
    company = ctx.get("company") or Setting.get("company.name", "") or "Weststar MSP"
    if sig_name.lower() == company.lower():
        sig_name = ""  # signed by the company itself: the footer already says who we are
    client_email = not template.rsplit("/", 1)[-1].startswith(("staff_", "morning_", "renewals", "portal_staff"))
    support = Setting.get("email.support_address", "") or Setting.get("company.email", "")
    ways = [x for x in (f"call {b['company_phone']}" if b["company_phone"] else "", f"email {support}" if support else "", "open a ticket in your portal") if x]
    strip = []
    if is_ticket and client_email:
        status = getattr(t, "status", "") or "Open"
        tone = "done" if status in ("Resolved", "Closed") else "wait" if status.startswith("Waiting") or status == "Scheduled" else "new" if status == "New" else "good"
        tech = getattr(getattr(t, "assigned_to", None), "name", "") or "Help desk"
        strip = [("Ticket", t.number, ""), ("Status", status, tone), ("Your technician", tech, "")]
    meta = f"{t.number} · {t.subject}"[:120] if is_ticket else ctx.get("meta", "")
    return render_to_string("email/_layout.html", {
        **b, **ctx, "company": company, "subject": subject, "meta": meta, "heading": HEADINGS.get(template, ""), "strip": strip,
        "body_html": mark_safe(linebreaks(urlize(body, nofollow=True, autoescape=True))),  # noqa: S308 — escaped by urlize
        "cta_url": link, "cta_label": ctx.get("cta_label") or CTA.get(template, "Open"),
        "preheader": " ".join(body.split())[:140],
        "reply_note": "Or just reply to this email." if template.startswith("email/ticket") else "",
        "sig_name": sig_name, "sig_initials": "".join(w[0] for w in sig_name.split()[:2]).upper(), "sig_email": support if client_email else "",
        "sig_line": " · ".join(x for x in (f"{company} Help Desk" if is_ticket else company, b["company_phone"]) if x),
        "help_line": ("Need help? " + ", ".join(ways[:-1]) + (", or " if len(ways) > 1 else "") + ways[-1] + ".").replace("Need help? call", "Need help? Call").replace("Need help? email", "Need help? Email").replace("Need help? open", "Need help? Open") if client_email else "",
        "care_line": "Please don't send passwords or patient information by email." if client_email else "",
    })


HEADINGS = {  # the title under the band on each email
    "email/ticket_reply": "An update on your ticket", "email/ticket_received": "We got your request", "email/ticket_closed": "Your ticket is resolved",
    "email/invoice": "Your invoice", "email/quote": "Your quote", "email/contract": "An agreement for you to sign", "email/payment_receipt": "Payment received — thank you",
    "email/payment_reminder": "A reminder about your invoice", "email/late_fee": "A late fee was added", "email/statement": "Your account statement",
    "email/account_statement": "Your account statement", "email/autopay_failed": "We couldn't charge your payment method", "email/autopay_setup_link": "Set up AutoPay",
    "email/portal_invite": "Your client portal", "email/portal_magic": "Your sign-in link", "email/portal_reset": "Reset your password", "email/signoff_copy": "Your signed service record",
}


def _split_signature(lines: list) -> tuple[list, str]:
    """Take the sign-off off the end of an email's text ("—" then the name, or "— Name" and the company line) so the layout can
    show it as a signature block. Returns (the lines without it, the name) — the name is "" when there is no sign-off."""
    for i in range(len(lines) - 1, max(-1, len(lines) - 6), -1):
        ln = lines[i].strip()
        if ln == "—" and not any(x.strip() for x in lines[i + 1:]):  # a bare dash with nothing after it
            head = lines[:i]
            while head and not head[-1].strip():
                head.pop()
            return head, ""
        if ln == "—" and i + 1 < len(lines) and lines[i + 1].strip():
            name, rest = lines[i + 1].strip(), lines[i + 2:]
        elif ln.startswith("— ") and len(ln) > 2:
            name, rest = ln[2:].strip(), lines[i + 1:]
        else:
            continue
        if len([r for r in rest if r.strip()]) > 1 or len(name) > 60:
            return lines, ""   # more than a company line follows: not a plain sign-off, leave the text alone
        head = lines[:i]
        while head and not head[-1].strip():
            head.pop()
        return head, name
    return lines, ""


def own_addresses() -> set[str]:
    """Our own mailbox addresses (mail from these is never turned into a ticket)."""
    keys = ("email.from_address", "email.smtp_user", "email.support_address", "email.imap_user", "email.gmail_address")
    return {Setting.get(k, "").strip().lower() for k in keys if Setting.get(k, "").strip()}


def new_message_id(ticket_pk: int | None = None) -> str:
    """Our Message-ID. Replies to it carry it back in In-Reply-To/References, which finds the ticket."""
    domain = (Setting.get("email.from_address") or Setting.get("email.smtp_user") or "weststar.local").rsplit("@", 1)[-1]
    tag = f"ws1.t{ticket_pk}." if ticket_pk else "ws1."
    return f"<{tag}{secrets.token_hex(8)}@{domain}>"


def _build(to, subject, template, context, cc=None, reply_to=None, message_id=None, references=None, attachments=None, headers=None):
    to = list(dict.fromkeys(a for a in (clean_address(x) for x in ([to] if isinstance(to, str) else list(to or []))) if a))
    cc = list(dict.fromkeys(a for a in (clean_address(x) for x in (cc or [])) if a and a not in to))
    if not to:
        return None
    ctx = {"company": Setting.get("company.name") or "Weststar MSP", **context}
    text = render_to_string(f"{template}.txt", ctx)
    html = render_html(template, ctx, text, subject)
    support = Setting.get("email.support_address")
    msg = EmailMultiAlternatives(subject=subject.replace("\n", " ")[:200], body=text, from_email=from_address(), to=to, cc=cc,
                                 reply_to=[reply_to or support] if (reply_to or support) else None)
    if message_id:
        msg.extra_headers["Message-ID"] = (clean_ids([message_id]) or [message_id])[0]
    for k, v in (headers or {}).items():
        msg.extra_headers[k] = _header_value(v)
    refs = clean_ids(references)
    if refs:
        msg.extra_headers["In-Reply-To"] = refs[-1]
        msg.extra_headers["References"] = " ".join(refs[-10:])
    if html:
        msg.attach_alternative(html, "text/html")
    for name, data, mime in attachments or []:
        msg.attach(name, data, mime)
    return msg


def send(to, subject: str, template: str, context: dict, cc=None, reply_to=None, message_id=None, references=None, attachments=None,
         background=False, after=None, headers=None) -> bool:
    """Renders templates/<template>.txt (and .html if present) and sends it. Returns True if sent.
    background=True: queue it and send a moment later, so the person clicking doesn't wait on the mail server
    (returns True if queued). `after` is recorded on the ticket once it has really gone (see _after_sent)."""
    if not configured():
        log.warning("Email not set up (Settings › Email); not sending %r to %s", subject, to)
        return False
    msg = _build(to, subject, template, context, cc, reply_to, message_id, references, attachments, headers)
    if msg is None:
        return False
    if background and getattr(settings, "MAIL_BACKGROUND", True):
        _queue(msg, after)
        return True
    try:
        _deliver(msg)
        return True
    except Exception as e:  # noqa: BLE001
        log.error("Email to %s failed: %s", msg.to, e)
        return False


# ── Outbox: emails sent in the background ──
RETRY_MINUTES = [1, 5, 15, 60, 240]  # then it's marked failed and noted on the ticket


def _queue(msg, after=None):
    import base64

    from django.db import transaction

    from .models import OutboxEmail
    html = next((c for c, mime in getattr(msg, "alternatives", []) if mime == "text/html"), None)
    files = [[a[0], base64.b64encode(a[1] if isinstance(a[1], bytes) else a[1].encode()).decode(), a[2]] for a in msg.attachments if isinstance(a, tuple)]
    row = OutboxEmail.objects.create(to=", ".join(msg.to), cc=", ".join(msg.cc or []), subject=msg.subject[:255], after=after, payload={
        "body": msg.body, "html": html, "from": msg.from_email, "reply_to": msg.reply_to or [], "headers": dict(msg.extra_headers), "files": files})
    transaction.on_commit(lambda: _kick(row.pk))
    return row


def _kick(pk):
    """Send it on a short-lived thread right after the change is saved."""
    import threading

    def run():
        from django.db import connection
        try:
            deliver_outbox([pk])
        finally:
            connection.close()
    threading.Thread(target=run, name=f"outbox-{pk}", daemon=True).start()


def _rebuild(row):
    import base64
    p = row.payload
    msg = EmailMultiAlternatives(subject=row.subject, body=p.get("body", ""), from_email=p.get("from"), to=[a.strip() for a in row.to.split(",") if a.strip()],
                                 cc=[a.strip() for a in row.cc.split(",") if a.strip()], reply_to=p.get("reply_to") or None)
    msg.extra_headers.update(p.get("headers") or {})
    if p.get("html"):
        msg.attach_alternative(p["html"], "text/html")
    for name, data, mime in p.get("files") or []:
        msg.attach(name, base64.b64decode(data), mime)
    return msg


def deliver_outbox(ids=None) -> dict:
    """Send waiting emails (all that are due, or just `ids`). Safe to run from several places at once."""
    from datetime import timedelta

    from django.db.models import Q
    from django.utils import timezone

    from .models import OutboxEmail
    now = timezone.now()
    # Anything stuck in "sending" for 10 minutes (the server restarted mid-send) goes back in the queue.
    OutboxEmail.objects.filter(status="sending", next_try_at__lt=now - timedelta(minutes=10)).update(status="pending")
    qs = OutboxEmail.objects.filter(status="pending")
    qs = qs.filter(pk__in=ids) if ids else qs.filter(Q(next_try_at__isnull=True) | Q(next_try_at__lte=now))
    sent = failed = 0
    for pk in list(qs.order_by("created_at").values_list("pk", flat=True)[:200]):
        if not OutboxEmail.objects.filter(pk=pk, status="pending").update(status="sending", next_try_at=timezone.now()):
            continue  # someone else picked it up
        row = OutboxEmail.objects.get(pk=pk)
        try:
            _deliver(_rebuild(row))
        except Exception as e:  # noqa: BLE001
            row.tries += 1
            row.last_error = str(e)[:1000]
            log.error("Email to %s failed (try %s): %s", row.to, row.tries, e)
            if row.tries >= len(RETRY_MINUTES):
                row.status = "failed"
                _after_failed(row)
            else:
                row.status, row.next_try_at = "pending", timezone.now() + timedelta(minutes=RETRY_MINUTES[row.tries - 1])
            row.save(update_fields=["tries", "last_error", "status", "next_try_at"])
            failed += 1
            continue
        row.status, row.sent_at = "sent", timezone.now()
        row.save(update_fields=["status", "sent_at"])
        _after_sent(row)
        sent += 1
    return {"sent": sent, "failed": failed}


def retry_failed(days=7) -> int:
    """Settings › Email sending › Try failed emails again: put recent failed emails back in the queue."""
    from datetime import timedelta

    from django.utils import timezone

    from .models import OutboxEmail
    return OutboxEmail.objects.filter(status="failed", created_at__gte=timezone.now() - timedelta(days=days)).update(status="pending", tries=0, next_try_at=None)


def _after_sent(row):
    a = row.after or {}
    if not a.get("ticket"):
        return
    from apps.helpdesk.models import TicketMessage
    if a.get("message"):
        TicketMessage.objects.filter(pk=a["message"]).update(via="email", email_message_id=a.get("message_id", ""))
    else:
        TicketMessage.objects.create(ticket_id=a["ticket"], kind="event", via="system", email_message_id=a.get("message_id", ""),
                                     body=f"Emailed {', '.join(x for x in [row.to, row.cc] if x)}")


def _after_failed(row):
    a = row.after or {}
    if a.get("ticket"):
        from apps.helpdesk.models import TicketMessage
        TicketMessage.objects.create(ticket_id=a["ticket"], kind="event", via="system",
                                     body=f"Email to {row.to} couldn't be sent after {row.tries} tries: {row.last_error[:300]}")
