"""A client's account as a ledger: every invoice (a charge) and every payment (a credit) in date order with a running balance.
This is the full statement on the client's Invoices tab. Drafts and voided invoices don't count; only payments that went through do."""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from .models import Invoice, Payment

ZERO = Decimal("0")
OPEN = ["Sent", "Viewed", "Partial", "Overdue"]


def _invoices(client):
    return Invoice.objects.filter(client=client, archived_at__isnull=True).exclude(status__in=["Draft", "Void"])


def _payments(client):
    return Payment.objects.filter(client=client, archived_at__isnull=True, status="Succeeded", invoice__archived_at__isnull=True).exclude(invoice__status__in=["Draft", "Void"])


def summary(client) -> dict:
    """The account in four numbers (all time)."""
    today = timezone.localdate()
    invoiced = _invoices(client).aggregate(s=Sum("total"))["s"] or ZERO
    paid = _payments(client).aggregate(s=Sum("amount"))["s"] or ZERO
    late = _invoices(client).filter(status__in=OPEN, due_date__lt=today).aggregate(t=Sum("total"), p=Sum("amount_paid"))
    return {"invoiced": invoiced, "paid": paid, "balance": invoiced - paid, "overdue": (late["t"] or ZERO) - (late["p"] or ZERO),
            "invoice_count": _invoices(client).count(), "payment_count": _payments(client).count()}


PRESETS = [("12m", "Last 12 months"), ("ytd", "This year"), ("last", "Last year"), ("all", "All time")]


def period(get) -> tuple:
    """(start, end, preset) from the page's ?range= or ?from=&to=. start None means from the very beginning."""
    today = timezone.localdate()

    def day(v):
        try:
            return date.fromisoformat((v or "").strip())
        except ValueError:
            return None
    start, end = day(get.get("from")), day(get.get("to"))
    if start or end:
        return start, end or today, ""
    preset = get.get("range") if get.get("range") in dict(PRESETS) else "12m"
    if preset == "ytd":
        return date(today.year, 1, 1), today, preset
    if preset == "last":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31), preset
    if preset == "all":
        return None, today, preset
    return today - timedelta(days=365), today, preset


def ledger(client, start=None, end=None) -> dict:
    end = end or timezone.localdate()
    opening = ZERO
    if start:
        opening = ((_invoices(client).filter(invoice_date__lt=start).aggregate(s=Sum("total"))["s"] or ZERO)
                   - (_payments(client).filter(paid_on__lt=start).aggregate(s=Sum("amount"))["s"] or ZERO))
    invs = _invoices(client).filter(invoice_date__lte=end)
    pays = _payments(client).filter(paid_on__lte=end).select_related("invoice")
    if start:
        invs, pays = invs.filter(invoice_date__gte=start), pays.filter(paid_on__gte=start)
    rows = [{"date": i.invoice_date, "kind": "Invoice", "ref": i.number or "(no number)", "url": f"/billing/invoice/{i.pk}/",
             "detail": "Paid in full" if i.status == "Paid" else " · ".join(x for x in ("Due " + i.due_date.strftime("%b %-d, %Y") if i.due_date else "", i.status) if x),
             "charge": i.total or ZERO, "credit": None, "order": (i.invoice_date, 0, i.pk)} for i in invs]
    rows += [{"date": p.paid_on, "kind": "Payment", "ref": p.invoice.number or "", "url": f"/billing/invoice/{p.invoice_id}/",
              "detail": " · ".join(x for x in (p.method, p.reference[:40] if p.reference else "", "AutoPay" if p.source == "autopay" else "paid online" if p.source == "online" else "") if x),
              "charge": None, "credit": p.amount or ZERO, "order": (p.paid_on, 1, p.pk)} for p in pays]
    rows.sort(key=lambda r: r["order"])
    bal = opening
    for r in rows:
        bal += (r["charge"] or ZERO) - (r["credit"] or ZERO)
        r["balance"] = bal
    charges, credits = sum((r["charge"] or ZERO for r in rows), ZERO), sum((r["credit"] or ZERO for r in rows), ZERO)
    return {"rows": rows, "opening": opening, "charges": charges, "credits": credits, "closing": bal, "start": start, "end": end}
