"""StaffShield: connecting with the code, adding/removing clients, pushing changes, totals, seat billing, and the
StaffShield button's sign-in links (roles and client limits)."""
import base64
import hashlib
import hmac
import json
from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.billing.models import Invoice, RecurringInvoice, RecurringLine
from apps.core import jobs
from apps.core.models import Setting
from apps.crm.models import Client, Contact
from apps.integrations import staffshield as ss
from apps.integrations.models import StaffShieldLink

from .helpers import make_user, signed_in

pytestmark = pytest.mark.django_db

CONN = {"v": 1, "url": "https://staffshield.test", "key_id": "wtk_abc", "secret": "s3cret", "sso_secret": "a" * 64}


def code(d=CONN):
    return "ssc1." + base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")


class FakeStaffShield:
    """Stands in for StaffShield's API: checks every signature, keeps clients by external_ref."""

    def __init__(self):
        self.clients, self.calls, self.seats = {}, [], {}

    def _rekey(self):
        self.clients = {(c.get("external_ref") or f"_{c['id']}"): c for c in self.clients.values()}

    def __call__(self, method, url, body, headers):
        path = url.split("staffshield.test", 1)[1]
        sign_path = path.split("?", 1)[0]
        canon = f"{method}\n{sign_path}\n{headers['X-Timestamp']}\n{hashlib.sha256(body).hexdigest()}"
        assert headers["X-Key-Id"] == "wtk_abc"
        assert not headers.get("User-Agent", "").startswith("Python-urllib")   # Cloudflare blocks that one
        assert hmac.compare_digest(headers["X-Signature"], hmac.new(b"s3cret", canon.encode(), hashlib.sha256).hexdigest())
        b = json.loads(body) if body else None
        self.calls.append((method, sign_path, b))
        self._rekey()
        if sign_path == "/api/v1/ping":
            return 200, {"data": {"partner": "Weststar MSP"}}
        if method == "GET" and sign_path == "/api/v1/clients":
            return 200, {"data": list(self.clients.values()), "meta": {"page": 1, "total_pages": 1}}
        if method == "POST" and sign_path == "/api/v1/clients":
            c = self.clients.setdefault(b["external_ref"], {"id": max([x["id"] for x in self.clients.values()] + [99]) + 1, "status": "active"})
            c.update({k: v for k, v in b.items() if k != "status"})
            return 201, {"data": c}
        if method == "PATCH" and sign_path.startswith("/api/v1/clients/"):
            cid = int(sign_path.rsplit("/", 1)[1])
            c = next(x for x in self.clients.values() if x["id"] == cid)
            c.update(b)
            self._rekey()
            return 200, {"data": c}
        if method == "GET" and sign_path.endswith("/enrollments") and "/clients/" in sign_path:
            return 200, {"data": list(getattr(self, "rosters", []))}
        if method == "GET" and sign_path == "/api/v1/courses":
            return 200, {"data": [{"key": "security_essentials", "name": "Security Essentials", "minutes": 30}]}
        if method == "POST" and sign_path.endswith("/learners"):
            return 201, {"data": {"learners": [{"id": i, "email": p["email"], "created": p["email"] != "old@acme.test"} for i, p in enumerate(b["learners"])], "invalid": []}}
        if method == "POST" and sign_path.endswith("/enrollments"):
            return 201, {"data": {"id": 55, "learners": [{"id": i, **p} for i, p in enumerate(b["learners"])]}}
        if sign_path == "/api/v1/clients/summary":
            return 200, {"data": [{"id": c["id"], "external_ref": ref, "status": c["status"], "seats": self.seats.get(ref, 0), "learners": 4,
                                   "completed": 3, "not_finished": 1, "next_due": "2027-01-09", "certificates_12mo": 3}
                                  for ref, c in self.clients.items() if ref.startswith("wone:")]}
        return 404, {"error": {"message": "nope"}}


@pytest.fixture
def fake(monkeypatch):
    f = FakeStaffShield()
    monkeypatch.setattr(ss, "_http", f)
    return f


@pytest.fixture
def connected(fake):
    ss.save_connection(ss.parse_code(code()))
    Setting.put("staffshield.seat_price", "3.00")
    return fake


@pytest.fixture
def admin(db):
    return make_user("boss@weststar.test", role="admin", mfa=True)


def test_connect_with_code(client, fake, admin):
    signed_in(client, admin)
    r = client.post("/settings/staffshield/", {"action": "connect", "code": "nonsense"})
    assert not ss.configured()
    r = client.post("/settings/staffshield/", {"action": "connect", "code": code()}, follow=True)
    assert ss.configured() and "Weststar MSP" in r.content.decode()
    assert Setting.objects.get(key="staffshield.connection").is_secret       # stored encrypted
    assert "s3cret" not in client.get("/settings/staffshield/").content.decode()


def test_add_push_changes_totals_and_remove(client, connected, admin):
    c = Client.objects.create(name="Alpha Dental", industry="Dental")
    Contact.objects.create(client=c, name="Olive Office", email="olive@alpha.test", is_primary=True)
    signed_in(client, admin)
    client.post(f"/clients/{c.pk}/staffshield/", {"action": "add"})
    sent = connected.clients[f"wone:{c.pk}"]
    assert sent["name"] == "Alpha Dental" and sent["contact_email"] == "olive@alpha.test" and sent["industry"] == "Dental"
    link = StaffShieldLink.objects.get(client=c)
    assert link.ss_client_id == sent["id"] and link.completed == 3 and link.next_due == date(2027, 1, 9)
    page = client.get(f"/clients/{c.pk}/?tab=Training").content.decode()
    assert "3 of 4" in page and "Open in StaffShield" in page
    # a change in Weststar ONE goes over on the next sync
    c.name = "Alpha Dental PLLC"
    c.save()
    assert StaffShieldLink.objects.get(client=c).dirty
    jobs.staffshield_sync()
    assert connected.clients[f"wone:{c.pk}"]["name"] == "Alpha Dental PLLC"
    # making the client inactive archives it there
    c.status = "Former"
    c.save()
    jobs.staffshield_sync()
    assert connected.clients[f"wone:{c.pk}"]["status"] == "archived"
    c.status = "Active"
    c.save()
    jobs.staffshield_sync()
    client.post(f"/clients/{c.pk}/staffshield/", {"action": "remove"})
    assert connected.clients[f"wone:{c.pk}"]["status"] == "archived" and not StaffShieldLink.objects.get(client=c).enabled


def test_only_billing_people_can_add(client, connected):
    c = Client.objects.create(name="Beta Law")
    tech = make_user("tia@weststar.test", role="tech")
    signed_in(client, tech)
    assert client.post(f"/clients/{c.pk}/staffshield/", {"action": "add"}).status_code == 403
    assert not StaffShieldLink.objects.exists()


def test_seats_go_on_the_recurring_invoice_once(connected):
    c = Client.objects.create(name="Alpha Dental")
    ss.add(c)
    connected.seats[f"wone:{c.pk}"] = 7
    ss.pull_totals()
    today = timezone.localdate()
    s = RecurringInvoice.objects.create(name="Monthly", client=c, next_run=today, tax_rate=Decimal("0"))
    RecurringLine.objects.create(schedule=s, description="Managed services", qty=1, rate=Decimal("500"))
    jobs.recurring_invoices()
    inv = Invoice.objects.get(client=c)
    lines = list(inv.lines.values_list("description", "qty", "rate"))
    assert ("Managed services", 1, Decimal("500.00")) in [(d, int(q), r) for d, q, r in lines]
    ss_line = [x for x in lines if "StaffShield" in x[0]][0]
    assert int(ss_line[1]) == 7 and ss_line[2] == Decimal("3.00")
    # no separate invoice for a client whose recurring invoice carried the seats
    assert ss.monthly_invoices()["created"] == 0
    assert Invoice.objects.filter(client=c).count() == 1


def test_client_without_recurring_gets_its_own_draft(connected, monkeypatch):
    c = Client.objects.create(name="Gamma Clinic")
    ss.add(c)
    connected.seats[f"wone:{c.pk}"] = 2
    ss.pull_totals()
    monkeypatch.setattr(timezone, "localdate", lambda: date(2027, 2, 1))
    assert ss.monthly_invoices()["created"] == 1
    inv = Invoice.objects.get(client=c)
    assert inv.status == "Draft" and inv.total == Decimal("6.00")
    assert ss.monthly_invoices()["created"] == 0          # once a month


def _claims(url):
    t = url.split("?t=", 1)[1]
    payload, sig = t.split(".")
    assert hmac.compare_digest(sig, hmac.new(CONN["sso_secret"].encode(), payload.encode(), hashlib.sha256).hexdigest())
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def test_sign_in_links(client, connected):
    a = Client.objects.create(name="Alpha Dental")
    b = Client.objects.create(name="Beta Law")
    admin = make_user("boss@weststar.test", role="admin")
    c = _claims(ss.sign_in_url(admin))
    assert c["role"] == "admin" and c["clients"] is None and c["exp"] - c["iat"] <= 120
    tech = make_user("tia@weststar.test", role="tech")
    assert _claims(ss.sign_in_url(tech, a))["role"] == "helpdesk"
    contractor = make_user("carl@contract.test", role="tech")
    contractor.scoped_clients.set([b])
    c = _claims(ss.sign_in_url(contractor, b))
    assert c["role"] == "helpdesk" and c["clients"] == [f"wone:{b.pk}"] and c["go"] == f"wone:{b.pk}"
    sales = make_user("sam@weststar.test", role="sales")
    with pytest.raises(ss.StaffShieldError):
        ss.sign_in_url(sales)
    # the button itself
    signed_in(client, tech)
    r = client.get(f"/staffshield/?client={a.pk}")
    assert r.status_code == 302 and r["Location"].startswith("https://staffshield.test/sso/weststar-one/?t=")
    assert "StaffShield" in client.get("/").content.decode()


def test_contractor_can_use_the_button(client, connected):
    b = Client.objects.create(name="Beta Law")
    contractor = make_user("carl@contract.test", role="tech")
    contractor.scoped_clients.set([b])
    signed_in(client, contractor)
    r = client.get("/staffshield/")
    assert r.status_code == 302 and r["Location"].startswith("https://staffshield.test/")


def test_nothing_personal_is_stored(connected):
    c = Client.objects.create(name="Alpha Dental")
    ss.add(c)
    fields = {f.name for f in StaffShieldLink._meta.get_fields()}
    assert not fields & {"names", "emails", "learner_names", "scores"}


def test_clients_already_in_staffshield_are_matched_and_linked(client, connected, admin):
    old = Client.objects.create(name="Sunrise Dental Group, PLLC")
    Client.objects.filter(pk=old.pk).update(legacy_id=1042)
    same_name = Client.objects.create(name="Mesa Law")
    connected.clients["MF-1042"] = {"id": 7, "name": "Sunrise Dental", "status": "active", "external_ref": "MF-1042"}
    connected.clients["_8"] = {"id": 8, "name": "Mesa Law LLC", "status": "archived", "external_ref": None}
    connected.clients["_9"] = {"id": 9, "name": "Someone Else", "status": "active", "external_ref": None}
    rows = {r["ss"]["id"]: r for r in ss.suggest()}
    assert rows[7]["match"].pk == old.pk and rows[7]["why"] == "linked in the old app"
    assert rows[8]["match"].pk == same_name.pk and rows[9]["match"] is None
    signed_in(client, admin)
    page = client.get("/settings/staffshield/?match=1").content.decode()
    assert "Someone Else" in page and "Link the ticked clients" in page
    client.post("/settings/staffshield/", {"action": "link", "pick_7": "on", "client_7": old.pk, "pick_8": "on", "client_8": same_name.pk})
    assert ("PATCH", "/api/v1/clients/7", {"external_ref": f"wone:{old.pk}"}) in connected.calls
    assert StaffShieldLink.objects.get(client=old).ss_client_id == 7
    assert StaffShieldLink.objects.get(client=same_name).enabled
    # "Add to StaffShield" on a client that's already there links it instead of making a second one
    dup = Client.objects.create(name="Someone Else Inc")
    n = len(connected.clients)
    ss.add(dup)
    assert len(connected.clients) == n and StaffShieldLink.objects.get(client=dup).ss_client_id == 9


def test_sure_matches_link_themselves_and_close_names_wait(connected):
    a = Client.objects.create(name="Sunrise Dental Group")
    b = Client.objects.create(name="Desert Valley Law Firm")
    connected.clients["_20"] = {"id": 20, "name": "Sunrise Dental Group LLC", "status": "active", "external_ref": None}
    connected.clients["_21"] = {"id": 21, "name": "Desert Valley Law", "status": "active", "external_ref": None}
    rows = {r["ss"]["id"]: r for r in ss.suggest()}
    assert rows[20]["sure"] and rows[20]["match"].pk == a.pk
    assert not rows[21]["sure"] and rows[21]["match"].pk == b.pk and "similar" in rows[21]["why"]
    out = jobs.staffshield_sync()
    assert out["linked"] == 1
    assert connected.clients[f"wone:{a.pk}"]["name"] == "Sunrise Dental Group"     # Weststar ONE's name sent over
    assert not StaffShieldLink.objects.filter(client=b).exists()                     # close name waits for a person


def test_contacts_are_sent_to_staffshield_as_trainees(connected, fake, client, admin):
    signed_in(client, admin)
    from apps.crm.models import Client, Contact
    acme = Client.objects.create(name="Acme Dental", status="Active")
    for n, e in (("Dana Lee", "dana@acme.test"), ("Old Timer", "old@acme.test"), ("No Email", "")):
        Contact.objects.create(client=acme, name=n, email=e)
    client.post(f"/clients/{acme.pk}/staffshield/", {"action": "add"})
    ids = {c.name: c.pk for c in Contact.objects.filter(client=acme)}
    # nothing running yet → pick a course and it starts one
    page = client.get(f"/clients/{acme.pk}/staffshield/people/").content.decode()
    assert "Dana Lee" in page and "No Email" not in page and "Security Essentials" in page and "has no training running yet" in page
    r = client.post(f"/clients/{acme.pk}/staffshield/people/", {"contact": [ids["Dana Lee"]], "course": ["security_essentials"], "send_emails": "1"}, follow=True)
    made = next(b for m, p, b in fake.calls if m == "POST" and p.endswith("/enrollments"))
    assert made == {"courses": ["security_essentials"], "learners": [{"name": "Dana Lee", "email": "dana@acme.test"}], "send_learner_emails": True, "send_manager_email": False}
    assert "1 added to StaffShield training" in r.content.decode()
    # a training is running → added to it; someone already there isn't counted twice
    fake.rosters = [{"id": 55, "course_names": "Security Essentials", "due_date": "2027-03-01", "stats": {"learners": 1}}]
    assert "due 2027-03-01" in client.get(f"/clients/{acme.pk}/staffshield/people/").content.decode()
    r = client.post(f"/clients/{acme.pk}/staffshield/people/", {"contact": [ids["Dana Lee"], ids["Old Timer"]], "roster": "55"}, follow=True)
    sent = next(b for m, p, b in reversed(fake.calls) if m == "POST" and p == "/api/v1/enrollments/55/learners")
    assert [x["email"] for x in sent["learners"]] == ["dana@acme.test", "old@acme.test"] and sent["send_emails"] is False
    assert "1 added to StaffShield training, 1 already on it" in r.content.decode()


def test_training_on_a_contract_and_a_training_only_contract(connected, fake, client, admin):
    signed_in(client, admin)
    from decimal import Decimal as D

    from apps.billing import contract_builder as builder
    from apps.billing.models import Contract
    from apps.crm.models import Client
    from apps.integrations.models import StaffShieldLink
    Setting.put("staffshield.seat_price", "4.00")
    acme = Client.objects.create(name="Acme Dental", status="Active")
    base = {"kind": "Managed", "client": acme.pk, "term_months": "12", "notice_days": "60", "include_msa": "on", "services": ["help_desk"],
            "users": "5", "user_rate": "100", "our_signer": "Casey", "our_title": "Owner"}
    client.post("/billing/contract/build/", {**base, "training": "on", "training_rate": "6.50"})
    c = Contract.objects.get(type="Managed")
    assert "StaffShield security awareness training: $6.50 per trainee, per month, on top of the monthly fee" in c.scope and c.monthly_rate == D("500")
    Contract.objects.filter(pk=c.pk).update(status="Active")
    assert "Put the client on StaffShield training at $6.50 per trainee a month" in client.get(f"/billing/contract/{c.pk}/").content.decode()
    r = client.post(f"/billing/contract/{c.pk}/billing/", follow=True)
    link = StaffShieldLink.objects.get(client=acme)
    assert link.enabled and link.seat_price == D("6.50") and f"wone:{acme.pk}" in fake.clients and "client put on StaffShield training" in r.content.decode()
    link.seats = 10
    link.save()
    assert ss.invoice_line(link)["rate"] == D("6.50")   # this client's price, not the standard $4
    assert "Put the client on StaffShield" not in client.get(f"/billing/contract/{c.pk}/").content.decode()

    # training by itself, at the standard price
    solo = Client.objects.create(name="Solo Law", status="Active")
    client.post("/billing/contract/build/", {"kind": "Training", "client": solo.pk, "term_months": "12", "auto_renew": "on", "notice_days": "30"})
    t = Contract.objects.get(type="Training")
    assert t.name == "Security Awareness Training Agreement — Solo Law" and t.training and builder.training_rate(t) == D("4.00")
    for bit in ("## Security Awareness Training Agreement", "$4 per trainee, per month.", "Initial term: 1 year (12 months).",
                "$4 for each trainee on your roster on the cancellation date, for every month left in the term", "limited to the fees you paid us under it"):
        assert bit in t.scope, bit
    assert "{" not in t.scope
    page = client.get(f"/billing/contract/{t.pk}/").content.decode()
    assert "per trainee a month" in page and "People on the training roster" in page
    Contract.objects.filter(pk=t.pk).update(status="Active")
    client.post(f"/billing/contract/{t.pk}/billing/")
    assert StaffShieldLink.objects.get(client=solo).seat_price == D("4.00")
    # no price anywhere → the form asks for one
    Setting.put("staffshield.seat_price", "0")
    r = client.post("/billing/contract/build/", {"kind": "Training", "client": solo.pk, "notice_days": "30"})
    assert r.status_code == 422 and "Type the price per trainee" in r.content.decode()
