"""Billing home: the billing check, month-end run, included hours, price increases, renewals, profit, credits and collection notes."""
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from apps.billing import contract_builder as builder
from apps.billing import insights
from apps.billing.models import ClientCredit, CollectionNote, Contract, Invoice, InvoiceLine, Payment, RecurringInvoice, RecurringLine
from apps.core.models import Setting
from apps.crm.models import Asset, Client, Contact

from .helpers import make_user, signed_in


@pytest.fixture
def admin(client, db):
    Setting.put("security.require_mfa", "nobody")
    u = make_user("bill@example.com", role="admin")
    signed_in(client, u)
    return u


def managed(cl, users=10, rate="100", **kw):
    c = Contract(client=cl, name=f"Managed — {cl.name}", number=f"CT-{cl.pk}", type="Managed", status="Active", users=users, user_rate=D(rate),
                 start_date=date.today() - timedelta(days=400), term_months=12, renewal_months=12, notice_days=30, services=["help_desk"], **kw)
    builder.build(c)
    Contract.objects.filter(pk=c.pk).update(status="Active")
    c.refresh_from_db()
    return c


def schedule(cl, amount, qty=1, **kw):
    s = RecurringInvoice.objects.create(client=cl, name=f"Monthly — {cl.name}", next_run=date.today() + timedelta(days=10), **kw)
    RecurringLine.objects.create(schedule=s, description="Managed IT", qty=D(qty), rate=D(amount), taxable=False)
    s.recalc()
    return s


@pytest.mark.django_db
def test_billing_check_finds_what_is_not_billed(client, admin):
    good = Client.objects.create(name="Good Co", plan="Managed")
    managed(good, users=2)
    schedule(good, "200")
    for n in ("A", "B"):
        Contact.objects.create(client=good, name=n)
    short = Client.objects.create(name="Short Co", plan="Managed")   # bills 800, contract says 1000, and has 12 users not 10
    managed(short, users=10)
    schedule(short, "800")
    for i in range(12):
        Contact.objects.create(client=short, name=f"P{i}")
    Contact.objects.create(client=short, name="Outside accountant", billable_user=False)
    nothing = Client.objects.create(name="Forgot Co", plan="Managed")  # contract, no recurring invoice at all
    managed(nothing, users=5, servers=1, server_rate=D("150"))
    Asset.objects.create(client=nothing, name="SRV1", type="Server")
    Asset.objects.create(client=nothing, name="SRV2", type="Server")
    Client.objects.create(name="Walk-in", plan="Break/fix")             # nothing monthly: not listed
    noplan = Client.objects.create(name="No Contract Co", plan="Managed")
    data = insights.billing_check()
    rows = {r["client"].name: r for r in data["rows"]}
    assert set(rows) == {"Good Co", "Short Co", "Forgot Co", "No Contract Co"}
    assert rows["Good Co"]["ok"] and rows["Good Co"]["expected"] == rows["Good Co"]["billed"] == D("200.00")
    s = rows["Short Co"]
    assert s["have"]["users"] == 12 and s["lost"] == D("400.00")      # 200 short on the invoice + 2 extra users × 100
    f = rows["Forgot Co"]
    assert f["lost"] == D("800.00") and any("nothing is going out" in i["text"] for i in f["issues"])  # 650 not invoiced + 1 extra server
    assert any("no active managed contract" in i["text"] for i in rows["No Contract Co"]["issues"])
    assert data["under"] == D("1200.00") and data["problems"] == 3
    page = client.get("/billing/check/").content.decode()
    assert "Short Co" in page and "Forgot Co" in page and "Good Co" not in page and "$1,200.00" in page
    assert "Good Co" in client.get("/billing/check/?show=all").content.decode()
    client.post("/billing/check/", {"client": noplan.pk, "note": "Moving to break/fix in January"})
    noplan.refresh_from_db()
    assert noplan.billing_checked_on == date.today() and "January" in noplan.billing_check_note
    home = client.get("/billing/").content.decode()
    assert "3 clients to look at" in home and "Month-end run" in home
    assert make_user("t@example.com", role="tech") and True


@pytest.mark.django_db
def test_included_hours_usage(client, admin):
    from apps.helpdesk.models import Ticket, TimeEntry
    cl = Client.objects.create(name="Hours Co", plan="Managed")
    managed(cl, users=1, included_hours=D("10"), overage_rate=D("150"))
    schedule(cl, "100")
    t = Ticket.objects.create(number="T-1", subject="x", client=cl)
    TimeEntry.objects.create(ticket=t, minutes=13 * 60 + 30, work_date=date.today())
    TimeEntry.objects.create(ticket=t, minutes=600, work_date=date.today(), billable=False)   # non-billable time doesn't use the plan
    u = insights.hours_usage(cl)
    assert u["used"] == D("13.50") and u["over"] == D("3.50") and u["over_amount"] == D("525.00")
    assert "3.50 hours over" in client.get(f"/clients/{cl.pk}/").content.decode()
    assert "3.50 over" in client.get("/billing/check/").content.decode()


@pytest.mark.django_db
def test_month_end_run_sends_drafts(client, admin, mailoutbox, settings):
    Setting.put("email.provider", "SMTP")
    cl = Client.objects.create(name="Run Co", email="ap@run.test")
    s = schedule(cl, "500")
    RecurringInvoice.objects.filter(pk=s.pk).update(next_run=date.today())
    noemail = Client.objects.create(name="No Email Co")
    d2 = Invoice.objects.create(client=noemail, number="INV-77", status="Draft", invoice_date=date.today(), due_date=date.today())
    InvoiceLine.objects.create(invoice=d2, description="x", qty=1, rate=D("50"))
    d2.recalc()
    page = client.get("/billing/run/").content.decode()
    assert "Run Co" in page and "No billing email" in page
    client.post("/billing/run/", {"action": "generate"})
    inv = Invoice.objects.get(client=cl)
    assert inv.status == "Draft" and inv.total == D("500.00")
    from apps.core import mail
    if mail.configured():
        client.post("/billing/run/", {"action": "send", "invoice": [inv.pk, d2.pk]})
        inv.refresh_from_db()
        d2.refresh_from_db()
        assert inv.status == "Sent" and d2.status == "Draft"   # the one with no address is left alone and reported


@pytest.mark.django_db
def test_price_increase_and_renewals(client, admin):
    cl = Client.objects.create(name="Raise Co", plan="Managed")
    c = managed(cl, users=10, increase_pct=D("5"))
    s = schedule(cl, "100", qty=10)
    Contract.objects.filter(pk=c.pk).update(recurring=s, start_date=date.today() - timedelta(days=365 - 20), end_date=None)
    rows = insights.price_increases()
    assert len(rows) == 1 and rows[0]["now"] == D("1000.00") and rows[0]["new"] == D("1050.00") and 0 < rows[0]["days"] <= 21
    page = client.get("/billing/increases/").content.decode()
    assert "Raise Co" in page and "$1,050.00" in page
    client.post("/billing/increases/", {"contract": c.pk})
    c.refresh_from_db()
    s.refresh_from_db()
    assert c.user_rate == D("105.00") and c.monthly_rate == D("1050.00") and s.subtotal == D("1050.00") and c.increase_applied_on == date.today()
    assert insights.price_increases() == []                      # not offered twice
    ren = insights.renewals()
    assert len(ren) == 1 and ren[0]["contract"].pk == c.pk and 0 < ren[0]["days"] <= 21 and ren[0]["auto"]


@pytest.mark.django_db
def test_credits_and_collection_notes(client, admin):
    cl = Client.objects.create(name="Credit Co")
    inv = Invoice.objects.create(client=cl, number="INV-5", status="Sent", invoice_date=date.today() - timedelta(days=60), due_date=date.today() - timedelta(days=30))
    InvoiceLine.objects.create(invoice=inv, description="x", qty=1, rate=D("300"), taxable=False)
    inv.recalc()
    client.post(f"/billing/credit/{cl.pk}/", {"kind": "Credit", "amount": "100", "reason": "Outage on Dec 3"})
    client.post(f"/billing/credit/{cl.pk}/", {"kind": "Prepayment", "amount": "$50.00", "reason": "Paid ahead"})
    assert insights.credits_left(cl) == D("150")
    assert "Apply credit" in client.get(f"/billing/invoice/{inv.pk}/").content.decode()
    client.post(f"/billing/invoice/{inv.pk}/apply-credit/")
    inv.refresh_from_db()
    assert inv.amount_paid == D("150.00") and inv.status in ("Partial", "Overdue") and insights.credits_left(cl) == 0
    assert Payment.objects.filter(invoice=inv, method="Credit on account").count() == 2
    client.post(f"/billing/invoice/{inv.pk}/apply-credit/")       # nothing left: no extra payment
    assert Payment.objects.filter(invoice=inv).count() == 2
    used = ClientCredit.objects.filter(client=cl).first()
    client.post(f"/billing/credit/{cl.pk}/", {"void": used.pk})   # a used credit can't be removed
    used.refresh_from_db()
    assert used.voided_at is None
    tab = client.get(f"/clients/{cl.pk}/?tab=Invoices").content.decode()
    assert "Credits and prepayments" in tab and "Outage on Dec 3" in tab
    client.post(f"/billing/ar/note/{cl.pk}/", {"note": "Called Dana, will pay Friday", "promise_date": str(date.today() + timedelta(days=3)), "promise_amount": "150"})
    assert CollectionNote.objects.get(client=cl).promise_amount == D("150")
    ar = client.get("/billing/ar/").content.decode()
    assert "will pay Friday" in ar and "Promised $150.00" in ar


@pytest.mark.django_db
def test_profit_report_and_permissions(client, admin):
    from apps.helpdesk.models import Ticket, TimeEntry
    cl = Client.objects.create(name="Thin Co")
    inv = Invoice.objects.create(client=cl, number="INV-8", status="Sent", invoice_date=date.today(), due_date=date.today())
    InvoiceLine.objects.create(invoice=inv, description="x", qty=1, rate=D("500"), taxable=False)
    inv.recalc()
    t = Ticket.objects.create(number="T-9", subject="x", client=cl)
    TimeEntry.objects.create(ticket=t, minutes=600, work_date=date.today())
    client.post("/billing/profit/", {"cost": "60"})
    p = insights.profit(date.today() - timedelta(days=30), date.today())
    r = p["rows"][0]
    assert r["hours"] == D("10.00") and r["per_hour"] == D("50.00") and r["cost"] == D("600.00") and r["margin"] == D("-100.00")
    page = client.get("/billing/profit/").content.decode()
    assert "Thin Co" in page and "$50.00" in page
    client.logout()
    signed_in(client, make_user("tech2@example.com", role="tech"))
    for url in ("/billing/", "/billing/check/", "/billing/run/", "/billing/increases/", "/billing/profit/"):
        assert client.get(url).status_code == 403, url
