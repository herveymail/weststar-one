"""Billing home and its tools: the monthly billing check, the month-end run, price increases and renewals, profit per client,
credits on account, and collection notes. The sums are in insights.py; this file is the screens."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.audit import audit
from apps.core.models import Setting
from apps.core.permissions import can
from apps.crm.models import Client

from . import insights
from .models import ClientCredit, CollectionNote, Contract, Invoice


def _need(request, level="view"):
    if not can(request.user, "billing", level):
        raise PermissionDenied


def _money(text):
    try:
        v = Decimal(str(text or "").replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        return None
    return v if v > 0 else None


@login_required
def home(request):
    """Billing home: the handful of numbers that say whether billing is in order, each leading to its screen."""
    from .ar_views import aging
    _need(request)
    check, run = insights.billing_check(), insights.billing_run()
    _rows, totals = aging()
    late = totals["total"] - totals.get("current", Decimal(0))
    return render(request, "billing/hub.html", {
        "check": check, "run": run, "owed": totals["total"], "late": late,
        "increases": insights.price_increases(), "renewals": insights.renewals(),
        "over_hours": [r for r in check["rows"] if r["usage"] and r["usage"]["over"] > 0],
        "credits": sum((c.left for c in ClientCredit.objects.filter(voided_at__isnull=True)), Decimal(0)),
    })


@login_required
def check(request):
    """Is every client billed what their contract says? Contract vs what they have vs what goes out each month."""
    _need(request)
    if request.method == "POST":
        _need(request, "edit")
        cl = get_object_or_404(Client, pk=request.POST.get("client") or 0)
        Client.objects.filter(pk=cl.pk).update(billing_checked_on=timezone.localdate(), billing_check_note=request.POST.get("note", "").strip()[:300])
        audit(request, "billing_check", "client", cl.pk, f"Marked {cl.name}'s billing as checked", area="billing")
        messages.success(request, f"{cl.name} marked as checked today.")
        return redirect("/billing/check/" + ("?show=all" if request.POST.get("show") == "all" else ""))
    data = insights.billing_check()
    show = request.GET.get("show", "")
    rows = data["rows"] if show == "all" else [r for r in data["rows"] if not r["ok"]]
    return render(request, "billing/check.html", {**data, "shown": rows, "show": show, "can_edit": can(request.user, "billing", "edit"), "today": timezone.localdate()})


@login_required
def run(request):
    """The month-end run: make the recurring invoices that are due, then send the drafts — all from one screen."""
    from .payments import _billing_people
    from .views import send_doc
    _need(request)
    if request.method == "POST":
        _need(request, "edit")
        action = request.POST.get("action")
        if action == "generate":
            from apps.core.jobs import recurring_invoices
            out = recurring_invoices()
            messages.success(request, f"{out['created']} recurring invoice{'s' if out['created'] != 1 else ''} made as drafts." if out["created"]
                             else "No recurring invoices are due yet — they are made on their own date.")
        elif action == "send":
            from . import documents
            sent, skipped = 0, []
            for inv in Invoice.objects.filter(pk__in=request.POST.getlist("invoice"), status="Draft", archived_at__isnull=True).select_related("client"):
                to = _billing_people(inv.client)
                if not to or not inv.total:
                    skipped.append(f"{inv.number} ({'no email address' if not to else 'nothing on it'})")
                    continue
                if send_doc(request, inv, "invoice", to, [], documents.default_subject(inv, "invoice"), documents.default_message(inv, "invoice")):
                    sent += 1
                else:
                    skipped.append(f"{inv.number} (email failed)")
            if sent:
                messages.success(request, f"Sent {sent} invoice{'s' if sent != 1 else ''}.")
            if skipped:
                messages.error(request, "Not sent: " + ", ".join(skipped) + ".")
            if not sent and not skipped:
                messages.error(request, "Tick the invoices to send first.")
        return redirect("/billing/run/")
    from apps.core import mail
    return render(request, "billing/run.html", {**insights.billing_run(), "can_edit": can(request.user, "billing", "edit"), "mail_ok": mail.configured(), "today": timezone.localdate()})


@login_required
def increases(request):
    """Yearly price increases that are due, and contracts ending or renewing soon."""
    _need(request)
    if request.method == "POST":
        _need(request, "edit")
        c = get_object_or_404(Contract.objects.select_related("client", "recurring"), pk=request.POST.get("contract") or 0, status="Active", archived_at__isnull=True)
        if not c.increase_pct:
            messages.error(request, "That contract has no yearly increase.")
        else:
            out = insights.apply_increase(c)
            audit(request, "price_increase", "contracts", c.pk, f"Applied the {c.increase_pct:g}% yearly increase to {c}: {out['old']} → {out['new']} a month", area="billing")
            messages.success(request, f"{c.client.name}: now ${out['new']:,.2f} a month (was ${out['old']:,.2f})." + (" The recurring invoice was raised too." if c.recurring_id else " There is no linked recurring invoice — change it by hand."))
        return redirect("/billing/increases/")
    return render(request, "billing/increases.html", {"increases": insights.price_increases(), "renewals": insights.renewals(), "can_edit": can(request.user, "billing", "edit"), "today": timezone.localdate()})


@login_required
def profit(request):
    """What each client earned us in a period against the hours we spent on them."""
    _need(request)
    today = timezone.localdate()
    presets = {"3m": ("Last 3 months", today - timedelta(days=91)), "12m": ("Last 12 months", today - timedelta(days=365)), "ytd": ("This year", date(today.year, 1, 1))}
    key = request.GET.get("range") if request.GET.get("range") in presets else "12m"
    if request.method == "POST":
        if not can(request.user, "admin", "manage"):
            raise PermissionDenied
        v = _money(request.POST.get("cost"))
        Setting.put("billing.cost_per_hour", str(v or 0), user=request.user)
        messages.success(request, "Saved.")
        return redirect(f"/billing/profit/?range={key}")
    data = insights.profit(presets[key][1], today)
    return render(request, "billing/profit.html", {**data, "presets": [(k, v[0]) for k, v in presets.items()], "preset": key, "can_manage": can(request.user, "admin", "manage")})


@login_required
@require_POST
def credit_add(request, client_id):
    _need(request, "edit")
    cl = get_object_or_404(Client, pk=client_id)
    amount, reason = _money(request.POST.get("amount")), request.POST.get("reason", "").strip()[:255]
    if request.POST.get("void"):
        cr = get_object_or_404(ClientCredit, pk=request.POST.get("void"), client=cl, voided_at__isnull=True)
        if cr.used:
            messages.error(request, "Part of that credit has been used, so it can't be removed. Whatever is left can still be applied.")
        else:
            ClientCredit.objects.filter(pk=cr.pk).update(voided_at=timezone.now())
            audit(request, "credit_void", "client", cl.pk, f"Removed unused {cr.kind.lower()} of {cr.amount} for {cl.name}", area="billing")
            messages.success(request, "Removed.")
    elif not amount or not reason:
        messages.error(request, "Enter an amount and what it is for.")
    else:
        kind = request.POST.get("kind") if request.POST.get("kind") in dict(ClientCredit.KINDS) else "Credit"
        ClientCredit.objects.create(client=cl, kind=kind, amount=amount, reason=reason, date=timezone.localdate(), created_by=request.user)
        audit(request, "credit_add", "client", cl.pk, f"Added a {kind.lower()} of {amount} for {cl.name}: {reason}", area="billing")
        messages.success(request, f"{kind} of ${amount:,.2f} added to {cl.name}'s account.")
    return redirect(f"/clients/{cl.pk}/?tab=Invoices")


@login_required
@require_POST
def credit_apply(request, pk):
    _need(request, "edit")
    inv = get_object_or_404(Invoice.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    used = insights.apply_credit(inv, request.user)
    if used:
        audit(request, "credit_apply", "invoice", inv.pk, f"Applied {used} of {inv.client.name}'s credit to {inv.number}", area="billing")
        messages.success(request, f"Applied ${used:,.2f} of credit to {inv.number}.")
    else:
        messages.error(request, "There is no credit to apply, or this invoice isn't open.")
    return redirect(f"/billing/invoice/{inv.pk}/")


@login_required
@require_POST
def collection_note(request, client_id):
    _need(request, "edit")
    cl = get_object_or_404(Client, pk=client_id)
    note = request.POST.get("note", "").strip()[:500]
    if not note:
        messages.error(request, "Type what was said.")
    else:
        try:
            when = date.fromisoformat(request.POST.get("promise_date", "")) if request.POST.get("promise_date") else None
        except ValueError:
            when = None
        CollectionNote.objects.create(client=cl, note=note, promise_date=when, promise_amount=_money(request.POST.get("promise_amount")), user=request.user)
        messages.success(request, f"Note saved for {cl.name}.")
    return redirect("/billing/ar/")
