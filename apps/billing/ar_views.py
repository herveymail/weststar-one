"""Billing › Receivables: who owes what and how late (aging), statements, and the reminder log."""
from collections import OrderedDict
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.core import mail
from apps.core.audit import audit
from apps.core.models import Setting
from apps.core.permissions import can
from apps.crm.models import Client

from .models import Invoice, InvoiceReminder, invoice_link
from .reminders import OPEN

BUCKETS = [("current", "Not due yet"), ("d30", "1–30 days"), ("d60", "31–60"), ("d90", "61–90"), ("d90p", "Over 90")]


def _bucket(days_late):
    return "current" if days_late <= 0 else "d30" if days_late <= 30 else "d60" if days_late <= 60 else "d90" if days_late <= 90 else "d90p"


def open_invoices(client=None):
    qs = Invoice.objects.filter(status__in=OPEN, archived_at__isnull=True).select_related("client").order_by("due_date", "id")
    if client is not None:
        qs = qs.filter(client=client)
    today = timezone.localdate()
    out = []
    for inv in qs:
        if inv.balance <= 0:
            continue
        inv.days_late = (today - inv.due_date).days
        inv.bucket = _bucket(inv.days_late)
        out.append(inv)
    return out


def aging():
    rows: "OrderedDict[int, dict]" = OrderedDict()
    totals = {k: Decimal(0) for k, _ in BUCKETS} | {"total": Decimal(0)}
    for inv in open_invoices():
        r = rows.setdefault(inv.client_id, {"client": inv.client, "invoices": [], "total": Decimal(0), "oldest": 0, **{k: Decimal(0) for k, _ in BUCKETS}})
        r["invoices"].append(inv)
        r[inv.bucket] += inv.balance
        r["total"] += inv.balance
        r["oldest"] = max(r["oldest"], inv.days_late)
        totals[inv.bucket] += inv.balance
        totals["total"] += inv.balance
    return sorted(rows.values(), key=lambda r: (-r["oldest"], -r["total"])), totals


@login_required
def ar_page(request):
    from . import reminders
    if not can(request.user, "billing", "view"):
        raise PermissionDenied
    rows, totals = aging()
    from .models import CollectionNote
    notes = {}
    for n in CollectionNote.objects.filter(client_id__in=[r["client"].pk for r in rows]).select_related("user"):
        notes.setdefault(n.client_id, []).append(n)
    for r in rows:
        r["notes"] = notes.get(r["client"].pk, [])[:4]
        r["promise"] = next((n for n in r["notes"] if n.promise_date), None)
    return render(request, "billing/ar.html", {
        "rows": rows, "totals": totals, "buckets": BUCKETS, "today": timezone.localdate(),
        "reminders_on": reminders.enabled(), "plan": reminders.plan(),
        "log": InvoiceReminder.objects.select_related("invoice", "invoice__client").exclude(sent_to__startswith="(skipped")[:25],
        "can_edit": can(request.user, "billing", "edit"),
    })


def _statement_ctx(client):
    invs = open_invoices(client)
    for i in invs:
        i.link = invoice_link(i)
    return {"client": client, "invoices": invs, "total": sum((i.balance for i in invs), Decimal(0)), "today": timezone.localdate(),
            "company": Setting.get("company.name", "") or "Weststar MSP", "buckets": BUCKETS,
            "by_bucket": [(label, sum((i.balance for i in invs if i.bucket == k), Decimal(0))) for k, label in BUCKETS]}


@login_required
def statement(request, client_id):
    """A printable statement of everything a client owes; Email statement sends it with a pay link per invoice."""
    from .payments import _billing_people
    if not can(request.user, "billing", "view"):
        raise PermissionDenied
    client = get_object_or_404(Client, pk=client_id)
    ctx = _statement_ctx(client)
    if request.method == "POST":
        if not can(request.user, "billing", "edit"):
            raise PermissionDenied
        to = [a.strip() for a in request.POST.get("to", "").replace(";", ",").split(",") if "@" in a]
        if not to:
            messages.error(request, "Add an email address.")
        elif not ctx["invoices"]:
            messages.error(request, "Nothing is owed — no statement to send.")
        else:
            msg = request.POST.get("message", "").strip()[:5000] or "Here is your account statement. Each invoice has its own link to view and pay online."
            ok = mail.send(to, f"Account statement — {ctx['company']}", "email/statement",
                           {**ctx, "message": msg, "link": ctx["invoices"][0].link, "sender": request.user.name, "meta": f"Statement · {client.name}"})
            if ok:
                audit(request, "send", "client", client.pk, f"Emailed statement ({ctx['total']}) to {', '.join(to)}", area="billing")
                messages.success(request, f"Statement sent to {', '.join(to)}.")
                return redirect(f"/billing/ar/statement/{client.pk}/")
            messages.error(request, "The email couldn't be sent. Check Settings › Email sending.")
    return render(request, "billing/statement.html", {**ctx, "to": ", ".join(_billing_people(client)), "can_edit": can(request.user, "billing", "edit"),
                                                      "app_url": settings.APP_URL, "mail_ok": mail.configured()})


def _account_ctx(request, client, for_pdf=False) -> dict:
    from . import ledger
    from .documents import _logo_light, _logo_src
    start, end, preset = ledger.period(request.GET)
    name = Setting.get("company.name", "") or "Weststar MSP"
    co = {"name": name, "address": [x.strip() for x in (Setting.get("company.address", "") or "").splitlines() if x.strip()],
          "phone": Setting.get("company.phone", ""), "email": Setting.get("company.email", "") or Setting.get("email.support_address", "")}
    town = ", ".join(x for x in (client.city, " ".join(x for x in (client.state, client.zip) if x)) if x)
    return {**ledger.ledger(client, start, end), "summary": ledger.summary(client), "client": client, "preset": preset, "presets": ledger.PRESETS,
            "company": name, "co": co, "client_lines": [x for x in (client.address, town) if x], "today": timezone.localdate(), "for_pdf": for_pdf,
            "logo_src": _logo_src(for_pdf), "logo_light": _logo_light(), "accent": Setting.get("brand.color", "") or "#0A4B85",
            "qs": request.GET.urlencode()}


def _account_pdf(ctx) -> bytes:
    import logging

    from django.template.loader import render_to_string
    for name in ("fontTools", "weasyprint"):
        logging.getLogger(name).setLevel(logging.WARNING)
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher
    fetcher = URLFetcher(allowed_protocols={"data"}, allow_redirects=False)  # everything is inline; never touch the network or disk
    return HTML(string=render_to_string("billing/account_statement_pdf.html", ctx), base_url=None, url_fetcher=fetcher).write_pdf()


@login_required
def account_statement(request, client_id):
    """The client's full account: every invoice and payment for a period with a running balance. View, PDF, or email it (PDF attached)."""
    from django.http import HttpResponse

    from .payments import _billing_people
    if not can(request.user, "billing", "view"):
        raise PermissionDenied
    client = get_object_or_404(Client, pk=client_id)
    if request.GET.get("pdf"):
        ctx = _account_ctx(request, client, for_pdf=True)
        r = HttpResponse(_account_pdf(ctx), content_type="application/pdf")
        r["Content-Disposition"] = f'attachment; filename="Statement - {"".join(ch for ch in client.name if ch.isalnum() or ch in " -&")[:60]} - {ctx["end"]:%Y-%m-%d}.pdf"'
        return r
    ctx = _account_ctx(request, client)
    if request.method == "POST":
        if not can(request.user, "billing", "edit"):
            raise PermissionDenied
        to = [a.strip() for a in request.POST.get("to", "").replace(";", ",").split(",") if "@" in a]
        if not to:
            messages.error(request, "Add an email address.")
        else:
            msg = request.POST.get("message", "").strip()[:5000] or "Attached is a statement of your account showing your invoices, payments and balance."
            pdf = _account_pdf(_account_ctx(request, client, for_pdf=True))
            ok = mail.send(to, f"Account statement — {ctx['company']}", "email/account_statement",
                           {**ctx, "message": msg, "sender": request.user.name, "meta": f"Statement · {client.name}"},
                           attachments=[(f"Statement {ctx['end']:%Y-%m-%d}.pdf", pdf, "application/pdf")])
            if ok:
                audit(request, "send", "client", client.pk, f"Emailed full account statement (balance {ctx['closing']}) to {', '.join(to)}", area="billing")
                messages.success(request, f"Statement sent to {', '.join(to)}.")
                return redirect(request.get_full_path())
            messages.error(request, "The email couldn't be sent. Check Settings › Email sending.")
    return render(request, "billing/account_statement.html", {**ctx, "to": ", ".join(_billing_people(client)), "can_edit": can(request.user, "billing", "edit"), "mail_ok": mail.configured()})
