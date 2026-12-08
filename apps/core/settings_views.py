import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render

from apps.accounts.views import my_security_view, security_log_view, users_view

from .audit import audit
from .models import AuditLog, JobRun, Setting
from .permissions import AREAS, can
from .settings_catalog import DEFAULTS, GROUP_ICONS, SETTINGS, TILE_LOOK, field_specs, find
from .settings_widgets import decorate


# Short descriptions under radio-card choices
OPTION_HELP = {
    "Google Workspace (Gmail API)": "Sign in once as support@. No passwords; works on any server.",
    "Gmail / SMTP": "smtp.gmail.com with an app password.",
    "SMTP2GO (HTTPS)": "Relay service with an API key.",
    "immediate": "Charge as soon as the invoice is sent.",
    "due_date": "Charge on the invoice's due date.",
    "always": "Every new email or portal ticket.",
    "after_hours": "Only when the office is closed.",
    "everyone": "Anyone can still use a password.",
    "admins": "Only admins keep a password, as a backup.",
}


@login_required
def settings_home(request):
    q = request.GET.get("q", "").strip().lower()
    admin = can(request.user, "admin")
    from .support import tile_visible
    support_visible = tile_visible(request.user)
    groups = []
    for gid, title, desc, items in SETTINGS:
        visible = []
        for item in items:
            if item[0] != "my_security" and not admin:
                continue
            if item[0] == "support" and not support_visible:
                continue
            labels = " ".join(f[1] for f in item[3]) if isinstance(item[3], list) else ""
            if q and q not in f"{title} {item[1]} {item[2]} {labels}".lower():
                continue
            icon, color = TILE_LOOK.get(item[0], ("bi-gear", "#64748b"))
            visible.append({"id": item[0], "title": item[1], "desc": item[2], "icon": icon, "color": color,
                            "words": f"{item[1]} {item[2]} {labels} {title}".lower()})
        if visible:
            groups.append({"id": gid, "title": title, "desc": desc, "icon": GROUP_ICONS.get(gid, "bi-gear"), "items": visible})
    status = _status() if admin else {}
    attention = [(k, v[2]) for k, v in status.items() if len(v) > 2]
    from django.conf import settings as dj
    return render(request, "core/settings_home.html", {"groups": groups, "q": q, "status": status, "attention": attention, "app_version": dj.APP_VERSION})


def _status() -> dict:
    """One-word health per settings page, shown on the Settings home list. (text, tone)"""
    from apps.accounts import google
    from apps.billing import stripe_api

    from . import mail
    st = {}
    st["email"] = ("Set up", "good") if mail.configured() else ("Not set up", "bad")
    st["email_in"] = ("On", "good") if Setting.get("email.fetch_enabled", "") == "true" else ("Off", "")
    st["payments"] = (("Live" if stripe_api.live() else "Test mode"), "good") if stripe_api.configured() else ("Not connected", "")
    st["signin"] = ("Google on", "good") if google.enabled() else ("Passwords only", "")
    gm = google.missing()
    if 0 < len(gm) < 3:   # started but not finished: that's why the Google button isn't on the sign-in page
        st["signin"] = ("Google off", "warn", "Google sign-in is off — still missing " + " and ".join(gm))
    st["portal"] = ("On", "good") if Setting.get("portal.enabled", "true") != "false" else ("Off", "")
    st["google_chat"] = ("On", "good") if Setting.get("chat.webhook_url", "") else ("Off", "")
    st["branding"] = ("Logo set", "good") if Setting.get("brand.logo", "") else ("No logo yet", "")
    st["msp360"] = (("Error", "bad") if Setting.get("msp360.last_error", "") else ("On", "good") if Setting.get("msp360.enabled", "") == "true" else ("Off", "")) if Setting.get("msp360.login", "") else ("Not set up", "")
    if st["email"][1] == "bad":
        st["email"] = ("Not set up", "bad", "Connect email")
    if not stripe_api.configured():
        st["payments"] = ("Not set up", "warn", "Turn on online payments")
    if not Setting.get("company.review_link", ""):
        st["company_extras"] = ("No review link", "warn")
    from django.utils import timezone

    from apps.accounts.models import LoginAttempt, User
    from apps.helpdesk.models import Queue
    st["users"] = (f"{User.objects.filter(is_active=True).count()} staff", "")
    st["queues"] = (f"{Queue.objects.count()} queues", "")
    st["company"] = (Setting.get("company.name", "") or "Not set", "")
    st["appearance"] = ("Light · Dark", "")
    failed = LoginAttempt.objects.filter(success=False, created_at__date=timezone.localdate()).count()
    st["security_log"] = (f"{failed} failed today", "warn", f"{failed} failed sign-ins today") if failed >= 10 else \
        ((f"{failed} failed today", "warn") if failed else ("Clean today", "good"))
    locked = User.objects.filter(locked_until__gt=timezone.now()).count()
    if locked:
        st["security_log"] = (f"{locked} locked out", "bad", f"{locked} staff account{'s are' if locked != 1 else ' is'} locked — open to unlock")
    return st


@login_required
def settings_page(request, page):
    group, item = find(page)
    if not item:
        raise Http404
    target = item[3]
    if target == "my_security":
        return my_security_view(request)
    if target == "support":
        from .support import support_page
        return support_page(request)
    if not can(request.user, "admin"):
        raise PermissionDenied
    if target == "users":
        return users_view(request)
    if target == "security_log":
        return security_log_view(request)
    if target == "audit":
        return audit_view(request)
    if target == "jobs":
        return render(request, "core/jobs.html", {"jobs": _jobs()})
    if target == "backups":
        from .backup_views import backups_page
        return backups_page(request)
    if target == "health":
        from .health import health_page
        return health_page(request)
    if target == "email_designs":
        return render(request, "core/email_designs.html", {"samples": [(k, v[0]) for k, v in _samples().items()], "pick": request.GET.get("e", "ticket_reply")})
    if target == "queues":
        from apps.helpdesk.admin_views import queues_page
        return queues_page(request)
    if target == "portal_groups":
        from apps.portal.staff_views import groups_page
        return groups_page(request)
    if target == "integrations":
        from apps.integrations.views import hub
        return hub(request)
    if target == "old_settings":
        from apps.legacy.views import old_settings
        return old_settings(request)
    if target == "import":
        from apps.legacy.views import import_page
        return import_page(request)
    fields = field_specs(item)
    if request.method == "POST":
        if not can(request.user, "admin", "manage"):
            raise PermissionDenied
        errors, changed = [], []
        for f in fields:
            if f["type"] == "section":
                continue
            if f["type"] == "image":
                from .branding import remove_logo, save_logo
                if request.POST.get(f["key"] + "__remove"):
                    remove_logo()
                    changed.append(f["key"])
                elif request.FILES.get(f["key"]):
                    problem = save_logo(request.FILES[f["key"]])
                    if problem:
                        errors.append(problem)
                    else:
                        changed.append(f["key"])
                continue
            from .settings_widgets import read as widget_read
            raw, problem = widget_read(f, request.POST)
            if problem:
                errors.append(problem)
                continue
            if raw is None:
                raw = request.POST.get(f["key"], "")
            if f["type"] == "bool":
                raw = "true" if request.POST.get(f["key"]) == "on" else "false"
            if f["type"] == "secret" and raw == "":
                continue  # blank secret = keep the saved one
            elif f["type"] == "int" and raw and not raw.lstrip("-").isdigit():
                errors.append(f"{f['label']} must be a whole number.")
                continue
            if f["type"] == "select" and raw and raw not in f["options"]:
                errors.append(f"{f['label']}: pick one of the options.")
                continue
            if Setting.get(f["key"], None) != raw:
                legal_doc = f["key"][6:] if f["key"].startswith("legal.") else ""
                from . import legal as legal_mod
                before = legal_mod.text(legal_doc) if legal_doc in legal_mod.DOCS else None
                Setting.put(f["key"], raw[:20000], secret=f["type"] == "secret", user=request.user)
                if before is not None and legal_mod.text(legal_doc) != before:
                    from django.utils import timezone as tz
                    Setting.put(f"legal.{legal_doc}.updated", tz.localdate().isoformat())  # shown as "Last updated"
                changed.append(f["key"])
        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            if changed:
                audit(request, "settings", "settings", page, f"Changed {', '.join(changed)}", area="admin",
                      changes={k: ("[secret changed]" if next(x for x in fields if x["key"] == k)["type"] == "secret" else Setting.get(k, "")) for k in changed})
            messages.success(request, "Settings saved.")
            return redirect(request.path)
    values = []
    stored = {s.key: s for s in Setting.objects.filter(key__in=[f["key"] for f in fields if f["key"]])}
    for f in fields:
        row = stored.get(f["key"])
        f = dict(f)
        if f["type"] == "section":
            values.append(f)
            continue
        if f["type"] == "image":
            from .branding import logo_url
            f["value"] = logo_url() if f["key"] == "brand.logo" else ""
            values.append(f)
            continue
        if f["type"] == "secret":
            f["is_set"] = bool(row and row.value)
            f["value"] = ""
        else:
            f["value"] = row.value if row else DEFAULTS.get(f["key"], "")
        values.append(decorate(f))
    sections, cur = [], {"title": "", "help": "", "fields": []}
    for f in values:
        if f["type"] == "section":
            if cur["fields"] or cur["title"]:
                sections.append(cur)
            cur = {"title": f["label"], "help": f["help"], "fields": []}
        else:
            cur["fields"].append(f)
    sections.append(cur)
    ctx = {"group": group, "item": item, "fields": values, "sections": [x for x in sections if x["fields"]], "can_manage": can(request.user, "admin", "manage"),
           "option_help": OPTION_HELP}
    if item[0] in ("email", "email_in"):
        from . import gmail
        ctx.update(gmail_connected=gmail.connected(), gmail_address=gmail.address(), gmail_redirect=gmail.redirect_uri(),
                   diag=request.session.pop("mail_diag", None))
        from .models import OutboxEmail
        ctx["outbox"] = OutboxEmail.objects.only("status", "to", "subject", "tries", "last_error", "created_at", "sent_at").order_by("-created_at")[:30]
        ctx["smtp2go_refused"] = Setting.get("email.smtp2go_refused", "")
        ctx["outbox_failed"] = OutboxEmail.objects.filter(status="failed").count()
    if item[0] == "gdrive":
        from apps.billing import drive_backup

        from . import gdrive
        ctx.update(drive_connected=gdrive.connected(), drive_address=gdrive.address(), drive_redirect=gdrive.redirect_uri(), drive_waiting=drive_backup.waiting().count(),
                   drive_saved=drive_backup.Contract.objects.filter(drive_saved_at__isnull=False).count(), drive_last=Setting.get("drive.last_saved", ""),
                   drive_error=Setting.get("drive.last_error", ""))
    if item[0] == "payments":
        ctx.update(_stripe_guide(request))
    if item[0] == "signin":
        from apps.accounts import google as g
        from apps.accounts.models import LoginAttempt, User
        domains = g.config()["domains"]
        staff = list(User.objects.filter(is_active=True).order_by("name"))
        ctx["google_redirect"] = g.redirect_uri()
        ctx["sso"] = {
            "checks": [
                ("Client ID filled in", bool(Setting.get("google.client_id", "").strip())),
                ("Client secret saved", bool(Setting.get("google.client_secret", ""))),
                ("Allowed domains filled in", bool(domains)),
                ("Google sign-in counts as two-factor", Setting.get("google.counts_as_2fa", "yes") != "no"),
            ],
            "outside": [u for u in staff if not any(a and a.rsplit("@", 1)[-1].lower() in domains for a in (u.email, u.google_email))],
            "staff_n": len(staff),
            "failures": LoginAttempt.objects.filter(success=False, reason__startswith="google").order_by("-created_at")[:15],

        }
    if item[0] == "msp360":
        import json as _json

        from apps.integrations import msp360
        ctx["msp"] = {"summary": msp360.summary(), "last": _json.loads(Setting.get("msp360.last_summary", "") or "{}")}
    if item[0] == "email_in":
        from apps.helpdesk.models import InboundEmail
        ctx["inbound"] = InboundEmail.objects.select_related("ticket")[:25]
        ctx["last_fetch"] = Setting.get("email.last_fetch", "")
    return render(request, "core/settings_page.html", ctx)


def _stripe_guide(request) -> dict:
    """Everything the Stripe setup guide on Settings › Payments shows, with a tick or cross per step."""
    from django.conf import settings as dj
    from django.utils.dateparse import parse_datetime

    from apps.billing import stripe_api
    from apps.billing.models import Payment, StripeEvent
    pk, sk, wh = Setting.get("stripe.publishable_key", ""), Setting.get("stripe.secret_key", ""), Setting.get("stripe.webhook_secret", "")
    last_event = StripeEvent.objects.order_by("-created_at").first()
    err = Setting.get("stripe.last_webhook_error", "")
    err_at, _, err_text = err.partition("|")
    keys_ok = pk.startswith("pk_") and sk.startswith(("sk_", "rk_")) and stripe_api.key_mode(pk) == stripe_api.key_mode(sk)
    return {
        "webhook_url": f"{dj.APP_URL}/stripe/webhook/",
        "stripe": {
            "mode": stripe_api.key_mode(sk), "keys_ok": keys_ok, "has_pk": bool(pk), "has_sk": bool(sk), "has_wh": wh.startswith("whsec_"),
            "events": stripe_api.WEBHOOK_EVENTS, "last_event": last_event,
            "webhook_error": err_text if err else "", "webhook_error_at": parse_datetime(err_at) if err else None,
            "paid_online": Payment.objects.exclude(stripe_payment_intent="").exclude(stripe_payment_intent__isnull=True).exists(),
            "autopay_on": Setting.get("autopay.enabled", "") == "true",
            "check": request.session.pop("stripe_check", None),
            "https": dj.APP_URL.startswith("https://"),
        },
    }


@login_required
def stripe_tools(request):
    """Settings › Payments buttons: check the Stripe keys, or create the webhook in Stripe and save its secret."""
    if request.method != "POST" or not can(request.user, "admin", "manage"):
        raise PermissionDenied
    from django.conf import settings as dj

    from apps.billing import stripe_api
    if request.POST.get("what") == "webhook":
        try:
            secret = stripe_api.setup_webhook(f"{dj.APP_URL}/stripe/webhook/")
        except stripe_api.StripeError as e:
            messages.error(request, f"Couldn't set up the webhook in Stripe: {e}. Follow step 4 by hand instead.")
            return redirect("/settings/payments/#stripe-guide")
        if not secret:
            messages.error(request, "Stripe made the webhook but didn't send back its signing secret. Copy it from Stripe (step 4).")
            return redirect("/settings/payments/#stripe-guide")
        Setting.put("stripe.webhook_secret", secret, secret=True, user=request.user)
        Setting.put("stripe.last_webhook_error", "")
        audit(request, "settings", "settings", "payments", f"Created the Stripe webhook ({stripe_api.key_mode(Setting.get('stripe.secret_key', ''))} mode) and saved its signing secret", area="admin")
        messages.success(request, "Webhook created in Stripe with the right events, and its signing secret is saved.")
        return redirect("/settings/payments/#stripe-guide")
    res = stripe_api.check()
    res.pop("checked_at", None)
    request.session["stripe_check"] = res
    return redirect("/settings/payments/#stripe-guide")


@login_required
def email_test(request):
    """Settings › Email buttons: send a test email / check the support mailbox."""
    if request.method != "POST" or not can(request.user, "admin", "manage"):
        raise PermissionDenied
    if request.POST.get("what") == "diagnose":
        from . import mail
        request.session["mail_diag"] = mail.diagnose()
        return redirect("/settings/email/#diag")
    if request.POST.get("what") == "retry":
        from . import mail
        n = mail.retry_failed()
        if n:
            mail.deliver_outbox()
        messages.success(request, f"Tried {n} failed email{'s' if n != 1 else ''} again. The list below shows how each one went." if n else "No failed emails from the last 7 days.")
        return redirect("/settings/email/")
    if request.POST.get("what") == "inbox":
        from apps.helpdesk.inbound import test_connection
        problem = test_connection()
        ok_text = "Signed in to the mailbox. Email to ticket can be turned on."
        back = "/settings/email_in/"
    else:
        from . import mail
        to = request.POST.get("to", "").strip() or request.user.email
        problem = mail.test(to)
        ok_text = f"Test email sent to {to}."
        back = "/settings/email/"
    (messages.error if problem else messages.success)(request, problem or ok_text)
    return redirect(back)


def audit_view(request):
    # Only entries for areas this person can see — e.g. managers without H/R access never see H/R changes.
    areas = [a for a in AREAS if can(request.user, a)]
    qs = AuditLog.objects.select_related("user").filter(Q(area__in=areas) | Q(area=""))
    q = request.GET.get("q", "").strip()[:200]
    if q:
        qs = qs.filter(summary__icontains=q)
    page = Paginator(qs, 100).get_page(request.GET.get("page"))
    for row in page.object_list:
        row.changes_text = json.dumps(row.changes, default=str)[:400] if row.changes else ""
    return render(request, "core/audit.html", {"page": page, "q": q})


def _jobs():
    from .jobs import JOBS
    runs = {r.name: r for r in JobRun.objects.all()}
    return [{"name": name, "label": j["label"], "every": j["every_minutes"], "run": runs.get(name)} for name, j in JOBS.items()]


@login_required
def gdrive_connect(request):
    """Settings › Google Drive backup: connect, disconnect, back up now."""
    from apps.billing import drive_backup

    from . import gdrive
    if not can(request.user, "admin", "manage") or request.method != "POST":
        raise PermissionDenied
    action = request.POST.get("action", "connect")
    if action == "disconnect":
        gdrive.disconnect()
        audit(request, "settings", "settings", "gdrive", "Disconnected Google Drive", area="admin")
        messages.success(request, "Google Drive disconnected. Copies already in Drive stay there.")
    elif action == "run":
        if request.POST.get("all"):
            drive_backup.Contract.objects.filter(drive_saved_at__isnull=False).update(drive_saved_at=None)
        out = drive_backup.run(limit=200)
        (messages.error if "stopped" in out or out == "off" else messages.success)(request, "Google Drive isn't connected, or the copy is switched off." if out == "off" else f"Google Drive: {out}.")
    else:
        try:
            return redirect(gdrive.start(request.session, hint=request.user.email))
        except gdrive.DriveError as e:
            messages.error(request, str(e))
    return redirect("/settings/gdrive/")


@login_required
def gmail_connect(request):
    """Settings › Email sending › Connect Google mailbox (and the return from Google)."""
    from . import gmail
    if not can(request.user, "admin", "manage"):
        raise PermissionDenied
    if request.method == "POST":
        if request.POST.get("action") == "disconnect":
            gmail.disconnect()
            audit(request, "settings", "settings", "email", "Disconnected the Google mailbox", area="admin")
            messages.success(request, "Google mailbox disconnected.")
            return redirect("/settings/email/")
        try:
            return redirect(gmail.start(request.session, hint=Setting.get("email.support_address", "") or Setting.get("email.imap_user", "")))
        except gmail.GmailError as e:
            messages.error(request, str(e))
            return redirect("/settings/email/")
    from . import gdrive
    if gdrive.is_ours(request.GET):  # the return from Google for the Drive connection uses the same address
        try:
            addr = gdrive.finish(request.session, request.GET)
        except Exception as e:  # noqa: BLE001 — shown to the admin in plain words
            messages.error(request, str(e))
            return redirect("/settings/gdrive/")
        audit(request, "settings", "settings", "gdrive", f"Connected Google Drive ({addr}) for contract backups", area="admin")
        messages.success(request, f"Connected the Google Drive of {addr}. Signed contracts will be copied there within a few minutes of signing.")
        return redirect("/settings/gdrive/")
    try:
        addr = gmail.finish(request.session, request.GET)
    except Exception as e:  # noqa: BLE001 — shown to the admin in plain words
        messages.error(request, str(e))
        return redirect("/settings/email/")
    Setting.put("email.provider", "Google Workspace (Gmail API)", user=request.user)
    if not Setting.get("email.from_address", ""):
        Setting.put("email.from_address", addr, user=request.user)
    audit(request, "settings", "settings", "email", f"Connected the Google mailbox {addr}", area="admin")
    messages.success(request, f"Connected {addr}. Email now goes out through Google, and email to ticket can read this inbox without an app password. Send a test email to check.")
    return redirect("/settings/email/")


def _samples() -> dict:
    """Example data for previewing each email (nothing is sent)."""
    from types import SimpleNamespace as N

    from django.conf import settings as dj
    from django.utils import timezone

    portal = dj.PORTAL_BASE
    from datetime import timedelta
    t = N(number="ITDS-00921", subject="Printer won't print", contact_name="Maria Lopez", status="Resolved", resolution="Replaced the stuck print job and updated the driver.",
          response_due_at=timezone.now() + timedelta(hours=4))
    m = N(body="Hi Maria,\n\nThanks for the details. Please turn the printer off for 30 seconds, then on again, and try printing a test page.\n\nIf it still says offline, reply here and I'll connect remotely.", author_name="Casey Hervey")
    inv = N(number="INV-0451", balance="263.26", total="263.26", due_date=timezone.localdate() + timedelta(days=15))
    c = N(name="Franklin Title Co.", autopay_label="Visa ending 4242")
    p = N(amount="263.26", paid_on=timezone.localdate(), source="autopay", receipt_url="", invoice=inv)
    u = N(first_name="Maria", name="Maria Lopez", email="maria@example.com")
    return {
        "ticket_reply": ("Reply on a ticket", "email/ticket_reply", "Re: [ITDS-00921] Printer won't print", {"t": t, "m": m, "link": portal + "/tickets/1/"}),
        "ticket_received": ("We got your request", "email/ticket_received", "[ITDS-00921] Printer won't print", {"t": t, "link": portal + "/tickets/1/"}),
        "ticket_closed": ("Ticket resolved", "email/ticket_closed", "[ITDS-00921] Resolved: Printer won't print", {"t": t, "link": portal + "/tickets/1/", "footer": "If this isn't fully fixed, just reply to this email."}),
        "payment_receipt": ("Payment receipt", "email/payment_receipt", "Payment received — INV-0451", {"p": p, "inv": N(number="INV-0451", balance=0), "link": portal + "/invoices/1/", "message": "Thank you for your payment!"}),
        "autopay_failed": ("AutoPay declined", "email/autopay_failed", "We couldn't charge your Visa ending 4242 — INV-0451", {"inv": inv, "c": c, "message": "Your card was declined.", "give_up": False, "retry_days": 3, "link": portal + "/autopay/"}),
        "autopay_setup_link": ("AutoPay setup link", "email/autopay_setup_link", "Set up AutoPay", {"c": c, "link": portal + "/autopay/link/x/", "expires": timezone.now() + timedelta(days=7)}),
        "portal_invite": ("Portal invitation", "email/portal_invite", "You're invited to our client portal", {"u": u, "link": portal + "/link/x/", "invited_by": "Casey Hervey", "minutes": 10080}),
        "portal_magic": ("Portal sign-in link", "email/portal_magic", "Your sign-in link", {"u": u, "link": portal + "/link/x/", "minutes": 15}),
        "portal_reset": ("Portal password reset", "email/portal_reset", "Reset your portal password", {"u": u, "link": portal + "/link/x/", "minutes": 60}),
        "portal_secure_notice": ("New secure message", "email/portal_secure_notice", "You have a new secure message", {"u": u, "link": portal + "/messages/1/"}),
    }


@login_required
def email_preview(request, name):
    """One email rendered with example data, shown inside Settings › Email designs."""
    from django.http import Http404, HttpResponse
    from django.template.loader import render_to_string

    from . import mail
    if not can(request.user, "admin"):
        raise PermissionDenied
    smp = _samples().get(name)
    if not smp:
        raise Http404
    _label, tpl, subject, ctx = smp
    ctx = {"company": Setting.get("company.name") or "Weststar MSP", **ctx}
    html = mail.render_html(tpl, ctx, render_to_string(f"{tpl}.txt", ctx), subject)
    r = HttpResponse(html)
    r["Content-Security-Policy"] = "default-src 'none'; img-src 'self' https: data:; style-src 'unsafe-inline'; frame-ancestors 'self'; sandbox"
    r["X-Frame-Options"] = "SAMEORIGIN"
    return r
