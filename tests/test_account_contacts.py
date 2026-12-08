"""One main contact per client (contracts, quotes, signing) and chosen billing contacts (invoices) — set in one place, used everywhere."""
import pytest

from apps.core.models import Setting
from apps.crm import people
from apps.crm.models import Client, Contact

from .helpers import make_user, signed_in


@pytest.fixture
def admin(client, db):
    Setting.put("security.require_mfa", "nobody")
    u = make_user("boss@example.com", role="admin")
    signed_in(client, u)
    return u


@pytest.mark.django_db
def test_only_one_main_contact_and_billing_falls_back_to_them():
    c = Client.objects.create(name="Acme", email="office@acme.test")
    assert people.billing_emails(c) == ["office@acme.test"] and people.main_emails(c) == ["office@acme.test"]
    ann = Contact.objects.create(client=c, name="Ann Owner", email="ann@acme.test", is_primary=True)
    bob = Contact.objects.create(client=c, name="Bob Books", email="bob@acme.test")
    assert people.main_contact(c) == ann
    assert people.billing_emails(c) == ["ann@acme.test"]  # nobody ticked: the main contact gets invoices
    bob.is_primary = True
    bob.save()
    ann.refresh_from_db()
    assert not ann.is_primary and people.main_contact(c) == bob  # ticking a new one unticks the old one
    people.set_billing(c, [ann.pk])
    assert people.billing_emails(c) == ["ann@acme.test"] and people.main_emails(c) == ["bob@acme.test"]
    assert people.billing_person(c).name == "Ann Owner"
    ann.archived_at = bob.updated_at
    ann.save()
    assert people.billing_emails(c) == ["bob@acme.test"]  # someone who left stops getting invoices
    assert not people.problems(c)
    bob.email = ""
    bob.save()
    assert any("no email" in w for w in people.problems(c))


@pytest.mark.django_db
def test_change_it_on_the_client_page(client, admin):
    c = Client.objects.create(name="Acme")
    ann = Contact.objects.create(client=c, name="Ann Owner", email="ann@acme.test", is_primary=True)
    bob = Contact.objects.create(client=c, name="Bob Books", email="bob@acme.test")
    other = Contact.objects.create(client=Client.objects.create(name="Other"), name="Eve", email="eve@other.test")
    page = client.get(f"/clients/{c.pk}/").content.decode()
    assert "Who we deal with" in page and "Ann Owner" in page
    assert "Bob Books" in client.get(f"/clients/{c.pk}/account-contacts/").content.decode()
    r = client.post(f"/clients/{c.pk}/account-contacts/", {"main": bob.pk, "billing": [ann.pk, other.pk]})
    assert r.status_code == 302
    assert people.main_contact(c) == bob and people.billing_emails(c) == ["ann@acme.test"]
    other.refresh_from_db()
    assert not other.is_billing  # another client's person can't be picked
    # a brand-new person, made main and billed in one go
    client.post(f"/clients/{c.pk}/account-contacts/", {"main": "new", "new_name": "Cy New", "new_email": "cy@acme.test", "billing_new": "1"})
    cy = Contact.objects.get(name="Cy New")
    assert people.main_contact(c) == cy and people.billing_emails(c) == ["cy@acme.test"]
    assert Contact.objects.filter(client=c, is_primary=True).count() == 1
    r = client.post(f"/clients/{c.pk}/account-contacts/", {"main": "new", "new_name": ""})
    assert r.status_code == 200 and "Type the new person" in r.content.decode()


@pytest.mark.django_db
def test_contract_and_invoice_emails_use_them(client, admin):
    from datetime import date
    from decimal import Decimal

    from apps.billing.models import Contract, Invoice
    c = Client.objects.create(name="Acme", email="office@acme.test")
    Contact.objects.create(client=c, name="Ann Owner", email="ann@acme.test", is_primary=True)
    Contact.objects.create(client=c, name="Bob Books", email="bob@acme.test", is_billing=True)
    k = Contract.objects.create(client=c, name="MSA — Acme", type="MSA", status="Draft", terms="## Terms\nBe nice.")
    page = client.get(f"/billing/contract/{k.pk}/send/").content.decode()
    assert "ann@acme.test" in page and "bob@acme.test" not in page and "Hi Ann," in page
    inv = Invoice.objects.create(client=c, number="INV-1", status="Draft", invoice_date=date.today(), due_date=date.today(), total=Decimal("10"))
    page = client.get(f"/billing/invoice/{inv.pk}/send/").content.decode()
    assert "bob@acme.test" in page and "ann@acme.test" not in page and "Hi Bob," in page
