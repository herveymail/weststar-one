"""The numbers behind Billing home: is every client billed what their contract says, what goes out this month,
who is over their included hours, which prices are due to go up, which contracts renew soon, and what each client earns us.
Read-only except apply_increase(). Everything here works from data already in the system."""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.models import Setting
from apps.crm.models import Asset, Client, Contact

from . import contract_builder as builder
from .models import Contract, Invoice, RecurringInvoice

ZERO, CENT = Decimal("0"), Decimal("0.01")
PER_MONTH = {"Month": Decimal(1), "Quarter": Decimal(3), "Year": Decimal(12)}


def _q(v) -> Decimal:
    return (v or ZERO).quantize(CENT, ROUND_HALF_UP)


def month_start(d=None) -> date:
    d = d or timezone.localdate()
    return d.replace(day=1)


def next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def contract_monthly(c) -> Decimal:
    """What the agreement says the client pays each month."""
    return _q(builder.monthly_total(c) if c.built else (c.monthly_rate or ZERO))


def recurring_monthly(schedules) -> Decimal:
    """What the recurring invoices actually bill, as a monthly figure (a quarterly one counts a third each month). Before tax."""
    return _q(sum(((s.subtotal or ZERO) / PER_MONTH.get(s.frequency, Decimal(1)) for s in schedules), ZERO))


# ── Included hours ──
def hours_usage(client, contract=None, month=None) -> dict | None:
    """For a client whose managed contract includes a set number of hours: used this month, left, and over."""
    from apps.helpdesk.models import TimeEntry
    contract = contract or Contract.objects.filter(client=client, type="Managed", status="Active", archived_at__isnull=True).order_by("-start_date", "-id").first()
    if not contract or not contract.included_hours:
        return None
    start = month_start(month)
    mins = TimeEntry.objects.filter(ticket__client=client, billable=True, work_date__gte=start, work_date__lt=next_month(start)).aggregate(s=Sum("minutes"))["s"] or 0
    used = (Decimal(mins) / 60).quantize(CENT, ROUND_HALF_UP)
    over = max(ZERO, used - contract.included_hours)
    return {"included": contract.included_hours, "used": used, "left": max(ZERO, contract.included_hours - used), "over": over,
            "over_amount": _q(over * (contract.overage_rate or client.hourly_rate or ZERO)), "month": start, "contract": contract,
            "pct": int(min(100, used / contract.included_hours * 100)) if contract.included_hours else 0}


# ── The billing check ──
def billing_check() -> dict:
    """One row per active client: contract vs what they have vs what goes out. Each problem is plain words plus a monthly dollar figure where there is one."""
    from apps.tools.models import BackupJob
    clients = list(Client.objects.filter(status="Active", archived_at__isnull=True).exclude(type="Contractor").order_by("name"))  # a contractor we have an agreement with is not billed
    contracts, schedules = {}, {}
    for c in Contract.objects.filter(status="Active", archived_at__isnull=True, type__in=["Managed", "Break/fix"]).order_by("start_date", "id"):
        contracts.setdefault(c.client_id, []).append(c)
    for s in RecurringInvoice.objects.filter(archived_at__isnull=True).prefetch_related("lines"):
        schedules.setdefault(s.client_id, []).append(s)
    users = dict(Contact.objects.filter(archived_at__isnull=True, billable_user=True).values_list("client_id").annotate(n=Count("id")))
    comps = dict(Asset.objects.filter(archived_at__isnull=True, status="Active", type__in=["Workstation", "Laptop"]).values_list("client_id").annotate(n=Count("id")))
    servers = dict(Asset.objects.filter(archived_at__isnull=True, status="Active", type="Server").values_list("client_id").annotate(n=Count("id")))
    backups = dict(BackupJob.objects.filter(archived_at__isnull=True, client__isnull=False).values_list("client_id").annotate(n=Count("device", distinct=True)))
    last = {}
    for i in Invoice.objects.filter(archived_at__isnull=True).exclude(status__in=["Draft", "Void"]).order_by("invoice_date", "id").values("client_id", "invoice_date", "total", "number", "pk"):
        last[i["client_id"]] = i
    today, rows, under, over = timezone.localdate(), [], ZERO, ZERO
    for cl in clients:
        managed = [c for c in contracts.get(cl.pk, []) if c.type == "Managed"]
        con = managed[-1] if managed else None
        active = [s for s in schedules.get(cl.pk, []) if s.status == "Active"]
        paused = [s for s in schedules.get(cl.pk, []) if s.status != "Active"]
        expected, billed = (contract_monthly(con) if con else ZERO), recurring_monthly(active)
        have = {"users": users.get(cl.pk, 0), "computers": comps.get(cl.pk, 0), "servers": servers.get(cl.pk, 0), "backups": backups.get(cl.pk, 0)}
        issues = []

        def add(text, amount=ZERO, kind="warn"):
            issues.append({"text": text, "amount": _q(amount), "kind": kind})
        is_managed = (cl.plan or "").startswith("Managed")
        if is_managed and not con:
            add("The client's plan is Managed but there is no active managed contract.", kind="bad")
        if con and not active:
            add(f"Active contract {con.number or con.name} but no recurring invoice, so nothing is going out each month.", expected, "bad")
        elif con and expected and abs(expected - billed) >= Decimal("1"):
            if billed < expected:
                add(f"Billed {_money(billed)} a month but the contract says {_money(expected)}.", expected - billed, "bad")
            else:
                add(f"Billed {_money(billed)} a month, more than the contract's {_money(expected)}.", billed - expected, "over")
        if not con and active and is_managed:
            pass  # already said above
        elif not con and active:
            add(f"Recurring invoice of {_money(billed)} a month with no active contract behind it.", kind="info")
        for s in paused:
            add(f"Recurring invoice “{s.name}” is paused.", kind="info")
        for s in active:
            if s.next_run and s.next_run < today - timedelta(days=2):
                add(f"Recurring invoice “{s.name}” was due {s.next_run:%b %-d} and hasn't run.", kind="bad")
        if con:
            for label, one, contracted, rate, actual in (("users", "user", con.users, con.user_rate, have["users"]), ("computers", "computer", con.workstations, con.workstation_rate, have["computers"]),
                                                         ("servers", "server", con.servers, con.server_rate, have["servers"])):
                if not contracted:
                    continue
                if actual > contracted:
                    add(f"{actual} {label} on file but the contract bills for {contracted}.", Decimal(actual - contracted) * (rate or ZERO), "bad")
                elif actual and actual < contracted:
                    add(f"The contract bills for {contracted} {label} but only {actual} {'is' if actual == 1 else 'are'} on file.", Decimal(contracted - actual) * (rate or ZERO), "over")
                elif not actual:
                    add(f"The contract bills for {contracted} {label} but none are on file — add them so this can be checked.", kind="info")
            if have["backups"] and not any("backup" in k for k in (con.services or [])) and "backup" not in (con.extra_charges or "").lower():
                add(f"{have['backups']} device{'s' if have['backups'] != 1 else ''} on MSP360 backup, but backup isn't in the contract.", kind="warn")
        usage = hours_usage(cl, con) if con else None
        if usage and usage["over"] > 0:
            add(f"{usage['used']:g} of {usage['included']:g} included hours used this month — {usage['over']:g} over.", usage["over_amount"], "warn")
        lost = sum((i["amount"] for i in issues if i["kind"] == "bad"), ZERO)
        extra = sum((i["amount"] for i in issues if i["kind"] == "over"), ZERO)
        under, over = under + lost, over + extra
        if not (con or active or is_managed):
            continue  # break/fix and project clients with nothing monthly have nothing to check here
        rows.append({"client": cl, "contract": con, "expected": expected, "billed": billed, "have": have, "issues": issues, "lost": lost, "extra": extra,
                     "usage": usage, "last": last.get(cl.pk), "ok": not [i for i in issues if i["kind"] in ("bad", "warn", "over")],
                     "checked": cl.billing_checked_on, "stale": not cl.billing_checked_on or (today - cl.billing_checked_on).days > 90})
    rows.sort(key=lambda r: (r["ok"], -r["lost"], r["client"].name.lower()))
    return {"rows": rows, "under": _q(under), "over": _q(over), "problems": sum(1 for r in rows if not r["ok"]), "clean": sum(1 for r in rows if r["ok"]),
            "expected": _q(sum((r["expected"] for r in rows), ZERO)), "billed": _q(sum((r["billed"] for r in rows), ZERO))}


def _money(v) -> str:
    return f"${v:,.2f}"


# ── Month-end run ──
def billing_run(month=None) -> dict:
    """What goes out this month: recurring invoices still to be made, drafts waiting to be sent, and work not invoiced yet."""
    from . import ready
    start = month_start(month)
    end = next_month(start)
    due = list(RecurringInvoice.objects.filter(status="Active", archived_at__isnull=True, next_run__lt=end).select_related("client").order_by("next_run", "client__name"))
    drafts = list(Invoice.objects.filter(status="Draft", archived_at__isnull=True).select_related("client").order_by("client__name", "invoice_date"))
    from .payments import _billing_people
    for d in drafts:
        d.to = _billing_people(d.client)
    unbilled = ready.collect()
    sent = Invoice.objects.filter(archived_at__isnull=True, invoice_date__gte=start, invoice_date__lt=end).exclude(status__in=["Draft", "Void"])
    return {"month": start, "due": due, "due_total": _q(sum((s.total or ZERO for s in due), ZERO)), "drafts": drafts, "drafts_total": _q(sum((d.total or ZERO for d in drafts), ZERO)),
            "unbilled": unbilled, "unbilled_total": _q(sum((g["total"] for g in unbilled if not g["managed"]), ZERO)), "unbilled_clients": sum(1 for g in unbilled if not g["managed"] and g["total"] > 0),
            "sent_count": sent.count(), "sent_total": _q(sent.aggregate(s=Sum("total"))["s"])}


# ── Price increases and renewals ──
def _anniversary(start: date, today: date) -> date:
    """The next yearly anniversary of `start` on or after 45 days ago (so one that just passed still shows)."""
    def on(year):
        try:
            return start.replace(year=year)
        except ValueError:  # Feb 29
            return start.replace(year=year, day=28)
    a = on(today.year)
    if a < today - timedelta(days=45):
        a = on(today.year + 1)
    return a


def price_increases(days=60) -> list:
    """Active contracts with a yearly increase whose anniversary is within `days` (or passed in the last 45 and not applied)."""
    today, out = timezone.localdate(), []
    for c in Contract.objects.filter(status="Active", archived_at__isnull=True, increase_pct__gt=0, start_date__isnull=False).select_related("client", "recurring"):
        if c.start_date > today - timedelta(days=300):
            continue  # not a year old yet
        a = _anniversary(c.start_date, today)
        if a > today + timedelta(days=days) or (c.increase_applied_on and c.increase_applied_on >= a - timedelta(days=60)):
            continue
        now = contract_monthly(c)
        out.append({"contract": c, "on": a, "days": (a - today).days, "now": now, "new": _q(now * (1 + c.increase_pct / 100)), "pct": c.increase_pct})
    return sorted(out, key=lambda r: r["on"])


def apply_increase(c) -> dict:
    """Raise this contract's rates by its yearly percentage, and the linked recurring invoice with it. Returns {'old', 'new'}."""
    from django.db import transaction
    f = 1 + (c.increase_pct or ZERO) / 100
    old = contract_monthly(c)
    with transaction.atomic():
        for name in ("user_rate", "workstation_rate", "server_rate", "flat_fee", "monthly_rate", "overage_rate", "after_hours_rate"):
            v = getattr(c, name, None)
            if v:
                setattr(c, name, _q(v * f))
        if c.extra_charges:
            c.extra_charges = "\n".join(f"{label}: {_q(amt * f)}" for label, amt in builder.extra_charges(c)) or c.extra_charges
        if c.built:
            c.monthly_rate = builder.monthly_total(c)
        c.increase_applied_on = timezone.localdate()
        Contract.objects.filter(pk=c.pk).update(**{n: getattr(c, n) for n in ("user_rate", "workstation_rate", "server_rate", "flat_fee", "monthly_rate", "overage_rate",
                                                                               "after_hours_rate", "extra_charges", "increase_applied_on")}, updated_at=timezone.now())
        if c.recurring_id:
            for ln in c.recurring.lines.all():
                if ln.rate < 0 and c.discount_kind == "amount":
                    continue  # a dollars-off discount stays the same; a percent-off line grows with the fee
                ln.rate = _q(ln.rate * f)
                ln.save()
            c.recurring.recalc()
    return {"old": old, "new": contract_monthly(c)}


def renewals(days=90) -> list:
    """Contracts that end, or come up for renewal, in the next `days`."""
    today, out = timezone.localdate(), []
    for c in Contract.objects.filter(status="Active", archived_at__isnull=True, type__in=["Managed", "Break/fix", "Project", "Other"]).select_related("client"):
        def add_months(d, n):
            m = d.month - 1 + n
            try:
                return d.replace(year=d.year + m // 12, month=m % 12 + 1)
            except ValueError:
                return d.replace(year=d.year + m // 12, month=m % 12 + 1, day=28)
        end = c.end_date or (add_months(c.start_date, c.term_months) if c.start_date and c.term_months else None)
        step = c.renewal_months or c.term_months
        while end and end < today and c.auto_renew and step:  # an auto-renewing contract has already rolled over: show its next date
            end = add_months(end, step)
        if not end or end < today - timedelta(days=30) or end > today + timedelta(days=days):
            continue
        notice = end - timedelta(days=c.notice_days or 0)
        out.append({"contract": c, "end": end, "days": (end - today).days, "auto": c.auto_renew, "notice_by": notice, "notice_passed": notice < today,
                    "monthly": contract_monthly(c)})
    return sorted(out, key=lambda r: r["end"])


# ── Profit per client ──
def profit(start: date, end: date) -> dict:
    """Per client for the period: what we invoiced and were paid, the hours spent, what those hours cost us, and what is left."""
    from apps.helpdesk.models import TimeEntry

    from .models import Payment
    try:
        cost = Decimal(Setting.get("billing.cost_per_hour", "") or "0")
    except Exception:  # noqa: BLE001
        cost = ZERO
    inv = dict(Invoice.objects.filter(archived_at__isnull=True, invoice_date__gte=start, invoice_date__lte=end).exclude(status__in=["Draft", "Void"])
               .values_list("client_id").annotate(s=Sum("subtotal")))
    paid = dict(Payment.objects.filter(archived_at__isnull=True, status="Succeeded", paid_on__gte=start, paid_on__lte=end).values_list("client_id").annotate(s=Sum("amount")))
    mins = dict(TimeEntry.objects.filter(work_date__gte=start, work_date__lte=end, ticket__client__isnull=False).values_list("ticket__client_id").annotate(s=Sum("minutes")))
    names = dict(Client.objects.filter(pk__in=set(inv) | set(paid) | set(mins)).values_list("pk", "name"))
    rows = []
    for cid, name in names.items():
        hours = (Decimal(mins.get(cid, 0)) / 60).quantize(CENT, ROUND_HALF_UP)
        invoiced = _q(inv.get(cid))
        labour = _q(hours * cost)
        rows.append({"id": cid, "name": name, "invoiced": invoiced, "paid": _q(paid.get(cid)), "hours": hours, "cost": labour, "margin": invoiced - labour,
                     "per_hour": _q(invoiced / hours) if hours else None, "pct": int((invoiced - labour) / invoiced * 100) if invoiced else None})
    rows.sort(key=lambda r: r["margin"])
    tot = {k: sum((r[k] for r in rows), ZERO) for k in ("invoiced", "paid", "hours", "cost", "margin")}
    tot["per_hour"] = _q(tot["invoiced"] / tot["hours"]) if tot["hours"] else None
    return {"rows": rows, "total": tot, "cost_rate": cost, "start": start, "end": end}


# ── Credits ──
def credits_left(client):
    return sum((c.left for c in client.credits.filter(voided_at__isnull=True)), ZERO)


def apply_credit(invoice, user=None) -> Decimal:
    """Use the client's credits (oldest first) against this invoice's balance. Returns how much was applied."""
    from django.db import transaction

    from .models import Payment
    applied = ZERO
    with transaction.atomic():
        inv = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if inv.status in ("Draft", "Void"):
            return ZERO
        for cr in inv.client.credits.select_for_update().filter(voided_at__isnull=True).order_by("date", "id"):
            need = inv.balance - applied
            if need <= 0:
                break
            use = min(cr.left, need)
            if use <= 0:
                continue
            Payment.objects.create(client=inv.client, invoice=inv, amount=use, method="Credit on account", paid_on=timezone.localdate(), reference=f"{cr.kind}: {cr.reason}"[:255],
                                   credit=cr, note="Applied from the client's credit on account")
            applied += use
    return applied
