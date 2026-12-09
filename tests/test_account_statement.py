"""The full account statement on a client: invoices and payments in order with a running balance, totals, PDF."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.billing import ledger
from apps.billing.models import Invoice, Payment
from apps.core.models import Setting
from apps.crm.models import Client

from .helpers import make_user, signed_in

D = Decimal


@pytest.mark.django_db
def test_ledger_totals_and_page(client):
    Setting.put("security.require_mfa", "nobody")
    signed_in(client, make_user("stmt@example.com", role="admin"))
    c = Client.objects.create(name="Ledger Co")
    today = date.today()
    old = Invoice.objects.create(client=c, number="INV-1", status="Sent", invoice_date=today - timedelta(days=500), due_date=today - timedelta(days=470), total=D("300"))
    a = Invoice.objects.create(client=c, number="INV-2", status="Sent", invoice_date=today - timedelta(days=60), due_date=today - timedelta(days=30), total=D("1000"))
    Invoice.objects.create(client=c, number="INV-3", status="Sent", invoice_date=today - timedelta(days=5), due_date=today + timedelta(days=25), total=D("250"))
    Invoice.objects.create(client=c, number="INV-D", status="Draft", invoice_date=today, due_date=today, total=D("999"))
    Invoice.objects.create(client=c, number="INV-V", status="Void", invoice_date=today, due_date=today, total=D("888"))
    Payment.objects.create(client=c, invoice=old, amount=D("100"), method="Check", paid_on=today - timedelta(days=480), reference="1001")
    Payment.objects.create(client=c, invoice=a, amount=D("400"), method="Card", paid_on=today - timedelta(days=40))
    Payment.objects.create(client=c, invoice=a, amount=D("50"), method="Card", paid_on=today - timedelta(days=39), status="Failed")
    s = ledger.summary(c)
    assert s["invoiced"] == D("1550") and s["paid"] == D("500") and s["balance"] == D("1050")
    assert s["overdue"] == D("800")  # INV-1 (200 left) + INV-2 (600 left); INV-3 isn't due yet
    led = ledger.ledger(c, today - timedelta(days=365), today)
    assert led["opening"] == D("200") and led["charges"] == D("1250") and led["credits"] == D("400") and led["closing"] == D("1050")
    assert [r["ref"] for r in led["rows"]] == ["INV-2", "INV-2", "INV-3"] and [r["balance"] for r in led["rows"]] == [D("1200"), D("800"), D("1050")]
    assert ledger.ledger(c)["opening"] == 0 and ledger.ledger(c)["closing"] == D("1050")
    page = client.get(f"/billing/statement/{c.pk}/").content.decode()
    for bit in ("Balance brought forward", "$200.00", "$1,250.00", "$400.00", "$1,050.00", "INV-3", "Last 12 months"):
        assert bit in page, bit
    assert "INV-D" not in page and "INV-V" not in page and "INV-1<" not in page
    assert "INV-1" in client.get(f"/billing/statement/{c.pk}/?range=all").content.decode()
    r = client.get(f"/billing/statement/{c.pk}/?range=all&pdf=1")
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and "Statement - Ledger Co" in r["Content-Disposition"]
    tab = client.get(f"/clients/{c.pk}/?tab=Invoices").content.decode()
    assert "Full statement" in tab and "$1,550.00" in tab and "$500.00" in tab and "$1,050.00" in tab and "$800.00" in tab
    custom = client.get(f"/billing/statement/{c.pk}/?from={today - timedelta(days=10)}&to={today}").content.decode()
    assert "$800.00" in custom and "INV-3" in custom and "INV-2" not in custom  # brought forward 800, only INV-3 in the rows


@pytest.mark.django_db
def test_billing_permission_needed(client):
    Setting.put("security.require_mfa", "nobody")
    signed_in(client, make_user("tech-stmt@example.com", role="tech"))
    c = Client.objects.create(name="Private Co")
    assert client.get(f"/billing/statement/{c.pk}/").status_code == 403
