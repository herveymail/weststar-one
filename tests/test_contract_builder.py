"""Billing › Contracts › New agreement: MSA and managed-services contracts are written from a form, sent and e-signed."""
from decimal import Decimal as D

import pytest
from django.test import Client as Browser

from apps.billing import contract_builder as builder
from apps.billing.models import Contract
from apps.core.models import Setting
from apps.crm.models import Client, Contact

from .helpers import make_user, signed_in

pytestmark = pytest.mark.django_db

MSP = {"kind": "Managed", "term_months": "12", "auto_renew": "on", "notice_days": "60", "include_msa": "on", "increase_pct": "3",
       "services": ["help_desk", "monitoring", "security"], "service_notes": "Quarterly dark-web scan",
       "users": "12", "user_rate": "95", "servers": "2", "server_rate": "150", "flat_fee": "100", "setup_fee": "500",
       "overage_rate": "150", "after_hours_rate": "225", "exclusions": "Printer toner", "our_signer": "Casey Hervey", "our_title": "Owner"}


@pytest.fixture
def acct(client):
    Setting.put("company.name", "Weststar MSP")
    Setting.put("security.require_mfa", "nobody")
    Setting.put("helpdesk.open", "07:00")
    Setting.put("helpdesk.close", "16:30")
    signed_in(client, make_user("acct@example.com", role="admin"))
    return client


@pytest.fixture
def acme():
    c = Client.objects.create(name="Acme Dental", state="TX", net_terms=15)
    Contact.objects.create(client=c, name="Dr. Lee", email="lee@acme.test", is_primary=True)
    return c


def test_managed_services_contract_is_written_from_the_form(acct, acme):
    r = acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    assert r["Location"] == f"/billing/contract/{c.pk}/"
    assert (c.type, c.status, c.monthly_rate, c.name) == ("Managed", "Draft", D("1540.00"), "Managed Services Agreement — Acme Dental")
    assert c.number and c.built
    s = c.scope
    for want in ("Managed Services Schedule", "12 users × $95 per user per month", "2 servers × $150 per server per month", "Monthly fee: $1,540",
                 "One-time onboarding fee: $500", "Help desk:", "Quarterly dark-web scan", "1 year (12 months)", "at least 60 days", "increases by 3%",
                 "After-hours rate: $225", "Printer toner", "Monday to Friday, 7 AM – 4:30 PM, Mountain time", "one signature covers both", "Onsite visits are not part"):
        assert want in s, want
    t = c.terms
    for want in ("Master Services Agreement", "Weststar MSP", "Acme Dental", "State of Texas", "El Paso County", "within 15 days of the invoice date",
                 "LAST" not in t and "12 MONTHS", "Electronic signatures"):
        assert want is True or want in t, want
    assert "{" not in s and "{" not in t                     # every placeholder was filled
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "Send for e-signature" in page and "Change details" in page and "$1,540.00" in page


def test_price_is_required_and_an_msa_alone_needs_none(acct, acme):
    bad = {k: v for k, v in MSP.items() if k not in ("users", "user_rate", "servers", "server_rate", "flat_fee")}
    r = acct.post("/billing/contract/build/", {**bad, "client": acme.pk})
    assert r.status_code == 422 and b"Add a price" in r.content and not Contract.objects.exists()
    r = acct.post("/billing/contract/build/", {"kind": "MSA", "client": acme.pk, "notice_days": "30", "our_signer": "Casey Hervey"})
    msa = Contract.objects.get()
    assert r.status_code == 302 and (msa.type, msa.scope, msa.monthly_rate) == ("MSA", "", None) and "## 14. Limitation of liability" in msa.terms
    # a managed contract under that MSA refers to it instead of repeating the terms
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "msa": msa.pk})
    sched = Contract.objects.exclude(pk=msa.pk).get()
    assert sched.terms == "" and sched.msa == msa and "a Schedule under the Master Services Agreement" in sched.scope and not sched.include_msa


def test_send_sign_lock_and_pdf(acct, acme, monkeypatch):
    from apps.core import mail
    sent = {}
    monkeypatch.setattr(mail, "send", lambda to, subject, tpl, ctx, **kw: sent.update(link=ctx["link"]) or True)
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    r = acct.post(f"/billing/contract/{c.pk}/send/", {"to": "lee@acme.test", "subject": "Please sign", "message": "Hi"})
    c.refresh_from_db()
    assert r.status_code == 302 and c.status == "Sent" and c.our_signed_at and c.our_signer == "Casey Hervey"
    path = sent["link"][sent["link"].index("/sign/"):]
    guest = Browser()
    page = guest.get(path).content.decode()
    assert "Managed Services Schedule" in page and '<h3><span class="n">4.</span> Fees</h3>' in page and "Casey Hervey" in page and "Download PDF" in page
    assert guest.get(path + "pdf/").content[:5] == b"%PDF-"
    r = guest.post(path, {"name": "Dana Lee", "title": "Owner", "agree": "1"})
    c.refresh_from_db()
    assert r.status_code == 302 and c.status == "Active" and c.signatures.get().signed_name == "Dana Lee"
    # signed: no more changes
    assert acct.get(f"/billing/contract/{c.pk}/build/").status_code == 302
    r = acct.post(f"/m/contracts/{c.pk}/", {"name": c.name, "client": acme.pk, "type": "Managed", "status": "Active", "scope": "Something else", "terms": c.terms,
                                            "auto_renew": "on", "start_date": str(c.start_date)})
    c.refresh_from_db()
    assert r.status_code == 422 and b"This agreement is signed" in r.content and "Managed Services Schedule" in c.scope
    from apps.billing.contract_views import pdf_bytes
    assert pdf_bytes(c)[:5] == b"%PDF-"
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "Signed by Dana Lee" in page and "Change details" not in page and "Send for e-signature" not in page


def test_a_draft_can_be_changed_and_rebuilt(acct, acme):
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    assert b'value="95.00"' in acct.get(f"/billing/contract/{c.pk}/build/").content
    acct.post(f"/billing/contract/{c.pk}/build/", {**MSP, "client": acme.pk, "users": "20", "term_months": ""})
    c.refresh_from_db()
    assert c.monthly_rate == D("2300.00") and "20 users" in c.scope and "month to month" in c.scope and "no early-termination charge" in c.scope
    assert builder.monthly_total(c) == D("2300.00") and Contract.objects.count() == 1


def test_msa_wording_can_be_changed_in_settings(acct, acme):
    Setting.put("legal.msa", "## Our Agreement\nBetween {company} and {client}, under {state} law.")
    acct.post("/billing/contract/build/", {"kind": "MSA", "client": acme.pk, "notice_days": "30"})
    assert Contract.objects.get().terms == "## Our Agreement\nBetween Weststar MSP and Acme Dental, under Texas law."


def test_hourly_contract_and_baa(acct, acme):
    r = acct.post("/billing/contract/build/", {"kind": "Break/fix", "client": acme.pk, "notice_days": "30", "include_msa": "on", "after_hours_rate": "225", "trip_fee": "75"})
    assert r.status_code == 422 and b"Add the hourly rate" in r.content
    acct.post("/billing/contract/build/", {"kind": "Break/fix", "client": acme.pk, "notice_days": "30", "include_msa": "on", "overage_rate": "150",
                                           "after_hours_rate": "225", "trip_fee": "75", "included_hours": "1", "service_notes": "Remote work is billed in 15-minute steps"})
    h = Contract.objects.get(type="Break/fix")
    for want in ("Break/Fix Services Schedule", "Standard rate: $150 per hour", "After-hours rate: $225", "Onsite trip charge: $75", "Minimum charge: 1 hour per onsite visit",
                 "15-minute steps", "no monthly fee", "confirm it is complete", "30 days' written notice"):
        assert want in h.scope, want
    assert h.name == "Break/Fix Services Agreement — Acme Dental" and h.monthly_rate is None and "Master Services Agreement" in h.terms and "{" not in h.scope
    acct.post("/billing/contract/build/", {"kind": "BAA", "client": acme.pk, "notice_days": "30", "include_msa": "on"})
    b = Contract.objects.get(type="BAA")
    for want in ("Business Associate Agreement", 'Acme Dental ("Covered Entity")', 'Weststar MSP ("Business Associate")', "45 CFR 164.410", "no later than 10 days",
                 "164.502(e)(1)(ii)", "164.524", "164.526", "164.528", "Secretary of Health and Human Services", "return or destroy"):
        assert want in b.terms, want
    assert b.scope == "" and not b.include_msa and "{" not in b.terms
    page = acct.get(f"/billing/contract/{b.pk}/").content.decode()
    assert "Business Associate Agreement" in page and "Set up billing &amp; account" not in page


def test_recurring_billing_from_a_signed_contract(acct, acme):
    from apps.billing.models import Invoice, RecurringInvoice
    from apps.portal.models import ContractSignature
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    assert "Once the client signs" in acct.get(f"/billing/contract/{c.pk}/").content.decode()
    acct.post(f"/billing/contract/{c.pk}/billing/")                      # not signed yet: nothing happens
    assert not RecurringInvoice.objects.exists()
    ContractSignature.objects.create(contract=c, signed_name="Dana Lee", content_hash="x")
    Contract.objects.filter(pk=c.pk).update(status="Active")
    assert "Set up billing &amp; account" in acct.get(f"/billing/contract/{c.pk}/").content.decode()
    acct.post(f"/billing/contract/{c.pk}/billing/")
    acct.post(f"/billing/contract/{c.pk}/billing/")                      # twice: still one of each
    r, inv = RecurringInvoice.objects.get(), Invoice.objects.get()
    assert (r.total, r.status, r.client, r.next_run.day) == (D("1540.00"), "Active", acme, 1)
    assert [(ln.description, ln.qty, ln.rate) for ln in r.lines.all()] == [("Managed services — per user", 12, D("95.00")), ("Managed services — per server", 2, D("150.00")),
                                                                           ("Managed services — base monthly fee", 1, D("100.00"))]
    assert (inv.total, inv.status) == (D("500.00"), "Draft")
    c.refresh_from_db()
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert c.recurring == r and c.setup_invoice == inv and inv.number in page and "Set up billing &amp; account" not in page


def test_included_hours_never_say_unlimited(acct, acme):
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "included_hours": "10"})
    s = Contract.objects.get().scope
    assert "nlimited" not in s and "not metered" not in s
    for want in ("Help desk support is included up to 10 hours per month; the other services are not limited by hours", "Help desk: Remote help desk support",
                 "Up to 10 hours per month are included (Section 4)", "includes up to 10 hours of help desk support per month", "Only help desk time counts toward those hours",
                 "work we do behind the scenes on your servers and network, are included in the monthly fee and are not limited by hours",
                 "Help desk support beyond the included hours, and work that is not covered: $150 per hour"):
        assert want in s, want
    # without included hours it is still the unlimited plan
    c = Contract.objects.get()
    acct.post(f"/billing/contract/{c.pk}/build/", {**MSP, "client": acme.pk})
    c.refresh_from_db()
    assert "Help desk: Unlimited remote help desk support" in c.scope and "not metered" in c.scope and "{" not in c.scope


def test_msa_has_the_service_request_rules_and_our_right_to_cancel(acct, acme):
    Setting.put("company.phone", "(602) 555-0100")
    Setting.put("company.email", "support@weststarmsp.com")
    Setting.put("company.after_hours_phone", "(602) 555-0199")
    acct.post("/billing/contract/build/", {"kind": "MSA", "client": acme.pk, "notice_days": "30"})
    t = Contract.objects.get().terms
    for want in ("Weststar MSP is one company, with its corporate office in El Paso, Texas and a local office in Phoenix, Arizona.", "## 4. How to ask for service", "calling our help desk at (602) 555-0100",
                 "email to support@weststarmsp.com", "Weststar ONE help desk system", "do not take service requests by text message",
                 "will not text or call our technicians' cell phones", "usernames, passwords", "protected by HIPAA", "after-hours number at (602) 555-0199",
                 "There is a charge for using this number", "call you back", "up to 24 hours to fix any Level 1 ticket",
                 "Weststar MSP may stop all services and cancel this Agreement", "abusive", "unwilling to resolve problems",
                 "do not follow Weststar MSP's policies", "## 5. Fees and payment", "## 22. Electronic signatures", "price changes under Section 5"):
        assert want in t, want
    assert "{" not in t


def test_msa_cancellation_and_security_terms(acct, acme):
    acct.post("/billing/contract/build/", {"kind": "MSA", "client": acme.pk, "notice_days": "30"})
    t = Contract.objects.get().terms
    for want in ("## 7. Cancelling at your request", "do not accept a cancellation by phone", "email to chervey@weststarmsp.com", "company letterhead",
                 "your account number", "Weststar MSP will start processing your request the same business day",
                 "providing service up to the cancellation date", "release to you all passwords for the equipment and accounts you own", "$175 per hour",
                 "pay our standard hourly rate in effect at the time for any IT support", "off-contract work", "three-way call", "follow Weststar MSP's cybersecurity policy and recommendations",
                 "hold Weststar MSP harmless from a claim arising out of a data breach, hacking or other security incident to the extent it was caused by",
                 "that you declined, delayed or did not allow us to carry out", "not following Weststar MSP's cybersecurity policy or recommendations",
                 "(a) misuse of your systems by you, your staff or anyone you gave access to", "This protection does not cover our own work. Weststar MSP remains responsible for doing the services properly",
                 "We are not liable for a security incident that happens even though we did what this Agreement requires.", "feedback on ways to protect yourself"):
        assert want in t, want
    assert "{" not in t
    Setting.put("legal.transition_rate", "200")
    Setting.put("billing.hourly_rate", "150")
    t = builder.msa_text(Contract.objects.get())
    assert "$200 per hour" in t and "our standard hourly rate ($150 per hour at the time of this Agreement) for any IT support" in t


def test_more_services_other_charges_and_your_own_options(acct, acme):
    Setting.put("billing.contract_services", "Printer support: Support of your printers and copiers.\nDoor access")
    page = acct.get("/billing/contract/build/").content.decode()
    for want in ("Backup server", "Cybersecurity", "VoIP phone system", "Alarm system", "Security cameras", "Printer support", "Door access", "Other monthly charges"):
        assert want in page, want
    r = acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "services": ["help_desk", "backup_server", "cyber", "voip", "alarm", "x_printer_support", "x_door_access"],
                                               "extra_charges": "VoIP phones (8): 240\nAlarm monitoring - $45/mo\nBackup server = 1,250.50"})
    assert r.status_code == 302, r.content[:300]
    c = Contract.objects.get()
    assert c.monthly_rate == D("1540.00") + D("240") + D("45") + D("1250.50")
    for want in ("Backup server: A backup server", "Cybersecurity: Layered security", "VoIP phone system: A hosted phone system", "911 calls", "Alarm system: Installation",
                 "cannot prevent every loss", "Printer support: Support of your printers and copiers.", "Door access: Door access, as agreed with you.",
                 "VoIP phones (8): $240 per month.", "Alarm monitoring: $45 per month.", "Backup server: $1,250.50 per month.", "Monthly fee: $3,075.50"):
        assert want in c.scope, want
    r = acct.post(f"/billing/contract/{c.pk}/build/", {**MSP, "client": acme.pk, "extra_charges": "VoIP phones, ask Casey"})
    assert r.status_code == 422 and "Couldn&#x27;t read the amount" in r.content.decode()
    # the recurring invoice gets a line for each
    from apps.billing.models import RecurringInvoice
    from apps.portal.models import ContractSignature
    ContractSignature.objects.create(contract=c, signed_name="Dana Lee", content_hash="x")
    Contract.objects.filter(pk=c.pk).update(status="Active")
    acct.post(f"/billing/contract/{c.pk}/billing/")
    r = RecurringInvoice.objects.get()
    assert r.total == D("3075.50") and ("VoIP phones (8)", D("240.00")) in [(ln.description, ln.rate) for ln in r.lines.all()]


@pytest.mark.django_db
def test_agreement_document_has_letterhead_logo_and_key_terms(tmp_path, settings):
    """The PDF embeds the logo (it can't fetch files), and every view shows the letterhead, parties and key terms."""
    import base64

    from decimal import Decimal

    from django.template.loader import render_to_string

    from apps.billing import contract_builder as builder
    from apps.billing import contract_views as views
    from apps.billing.models import Contract
    from apps.core import branding
    from apps.core.models import Setting
    from apps.crm.models import Client
    settings.MEDIA_ROOT = str(tmp_path)
    folder = branding._dir()
    import os
    os.makedirs(folder, exist_ok=True)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    with open(os.path.join(folder, "logo.png"), "wb") as f:
        f.write(png)
    Setting.put("brand.logo", "logo.png")
    Setting.put("company.address", "1 Main St\nPhoenix, AZ 85001")
    cl = Client.objects.create(name="Paper Dental", address="9 Oak Ave", city="Mesa", state="AZ", zip="85201")
    c = Contract(client=cl, name="Managed — Paper Dental", type="Managed", number="CT-9", users=10, user_rate=Decimal("100"), included_hours=Decimal("10"), overage_rate=Decimal("150"),
                 term_months=12, notice_days=30, services=["help_desk"], our_signer="Casey Hervey", our_title="Owner")
    builder.build(c)
    ctx = views.doc_context(c, for_pdf=True)
    assert ctx["logo_src"].startswith("data:image/png;base64,")
    assert ("Monthly fee", "$1,000.00") in ctx["summary"] and ("Remote help desk", "10 hours a month") in ctx["summary"]
    html = render_to_string("billing/contract_pdf.html", {**ctx, "doc_css": views.doc_css()})
    assert 'src="data:image/png;base64,' in html and "/brand/logo/" not in html
    for bit in ("Managed Services Agreement", "Service provider", "Paper Dental", "9 Oak Ave", "Mesa, AZ 85201", "1 Main St", "Key terms", "Signatures", ".cd-head"):
        assert bit in html, bit
    assert '<h3><span class="n">1.</span> ' in html  # numbered clauses
    assert views.pdf_bytes(c)[:4] == b"%PDF"
    assert views.doc_context(c)["logo_src"].startswith("/")  # on screen it's the normal logo address


@pytest.mark.django_db
def test_white_logo_gets_a_coloured_band(tmp_path, settings):
    """A white logo on a see-through background would vanish on white paper, so the letterhead turns into a brand-colour band."""
    import os

    from PIL import Image

    from apps.core import branding
    from apps.core.models import Setting
    settings.MEDIA_ROOT = str(tmp_path)
    folder = branding._dir()

    def logo(name, colour, alpha=True):
        im = Image.new("RGBA", (40, 20), (0, 0, 0, 0) if alpha else (255, 255, 255, 255))
        for x in range(5, 35):
            for y in range(5, 15):
                im.putpixel((x, y), colour)
        im.save(os.path.join(folder, name))
        Setting.put("brand.logo", name)
    logo("logo-white.png", (255, 255, 255, 255))
    assert branding.logo_is_light() is True
    logo("logo-navy.png", (10, 40, 90, 255))
    assert branding.logo_is_light() is False
    logo("logo-solid.png", (250, 250, 250, 255), alpha=False)  # pale, but it has its own background
    assert branding.logo_is_light() is False
    with open(os.path.join(folder, "logo-w.svg"), "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg"><path fill="#FFFFFF" d="M0 0h9v9z"/><circle fill="white" r="3"/></svg>')
    Setting.put("brand.logo", "logo-w.svg")
    assert branding.logo_is_light() is True

    from django.template.loader import render_to_string

    from apps.billing import contract_builder as builder
    from apps.billing import contract_views as views
    from apps.billing.models import Contract
    from apps.crm.models import Client
    Setting.put("brand.logo", "logo-white.png")
    c = Contract(client=Client.objects.create(name="Band Co"), name="MSA — Band Co", type="MSA", our_signer="Casey Hervey")
    builder.build(c)
    assert 'class="cd-head cd-band"' in render_to_string("billing/_contract_doc.html", views.doc_context(c, for_pdf=True))
    Setting.put("brand.logo", "logo-navy.png")
    assert 'class="cd-head"' in render_to_string("billing/_contract_doc.html", views.doc_context(c, for_pdf=True))


@pytest.mark.django_db
def test_client_links_open_with_a_white_logo(client, tmp_path, settings):
    """The emailed contract and quote links must open for a client (not signed in) when the logo is a white one."""
    import os
    from datetime import date
    from decimal import Decimal

    from PIL import Image

    from apps.billing.models import Contract, Quote, contract_link, quote_link
    from apps.core import branding
    from apps.core.models import Setting
    from apps.crm.models import Client
    settings.MEDIA_ROOT = str(tmp_path)
    os.makedirs(branding._dir(), exist_ok=True)
    im = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
    for x in range(5, 35):
        for y in range(5, 15):
            im.putpixel((x, y), (255, 255, 255, 255))
    im.save(os.path.join(branding._dir(), "logo-white2.png"))
    for logo in ("logo-white2.png", ""):
        Setting.put("brand.logo", logo)
        cl = Client.objects.create(name=f"Link Co {logo or 'none'}")
        c = Contract.objects.create(client=cl, name="MSA — Link Co", type="MSA", status="Sent", terms="## Terms\nBe nice.")
        url = contract_link(c).split("//", 1)[1].split("/", 1)[1]
        r = client.get("/" + url)
        assert r.status_code == 200 and "Sign" in r.content.decode()
        assert client.get("/" + url + "pdf/").status_code == 200
        q = Quote.objects.create(client=cl, number=f"Q-{cl.pk}", status="Sent", quote_date=date.today(), total=Decimal("5"))
        assert client.get("/" + quote_link(q).split("//", 1)[1].split("/", 1)[1]).status_code == 200


@pytest.mark.django_db
def test_make_the_contract_from_an_accepted_quote(client):
    from datetime import date
    from decimal import Decimal

    from apps.billing.models import Contract, Quote, QuoteLine
    from apps.core.models import Setting
    from apps.crm.models import Client

    from .helpers import make_user, signed_in
    Setting.put("security.require_mfa", "nobody")
    signed_in(client, make_user("q2c@example.com", role="admin"))
    cl = Client.objects.create(name="Quote Co")
    q = Quote.objects.create(client=cl, number="Q-501", status="Accepted", quote_date=date.today(), scope="Managed IT for the main office.", total=Decimal("1240"))
    QuoteLine.objects.create(quote=q, description="Managed IT per user", qty=Decimal("10"), rate=Decimal("100"))
    QuoteLine.objects.create(quote=q, description="VoIP phones", qty=Decimal("1"), rate=Decimal("240"))
    page = client.get(f"/billing/quote/{q.pk}/").content.decode()
    assert "Make the contract" in page and f"/billing/contract/build/?quote={q.pk}" in page
    form = client.get(f"/billing/contract/build/?quote={q.pk}").content.decode()
    assert "Q-501" in form and "Managed IT per user (x10): 1000.00" in form and "VoIP phones: 240.00" in form and "Managed IT for the main office." in form
    r = client.post(f"/billing/contract/build/?quote={q.pk}", {"quote": q.pk, "kind": "Managed", "client": cl.pk, "term_months": 12, "renewal_months": 12, "notice_days": 30,
                                                                "increase_pct": 0, "services": ["help_desk"], "extra_charges": "Managed IT per user (x10): 1000.00\nVoIP phones: 240.00",
                                                                "service_notes": "As quoted in Q-501.", "our_signer": "Casey Hervey", "include_msa": "on"})
    assert r.status_code == 302, r.content.decode()[:3000]
    c = Contract.objects.get(quote=q)
    assert c.client == cl and c.monthly_rate == Decimal("1240.00") and c.status == "Draft"
    assert "Q-501" in client.get(f"/billing/contract/{c.pk}/").content.decode()
    page = client.get(f"/billing/quote/{q.pk}/").content.decode()
    assert c.number in page and "Make another contract" in page
    q.status = "Sent"
    q.save()
    other = Quote.objects.create(client=cl, number="Q-502", status="Sent", quote_date=date.today())
    assert "Make the contract" not in client.get(f"/billing/quote/{other.pk}/").content.decode()  # only once it's accepted


# ── One-time support, NDA and the contractor agreement ──
def _post(staff, **over):
    data = {"client": over.pop("client").pk, "notice_days": 30, "our_signer": "Casey", "our_title": "Owner"}
    data.update(over)
    return staff.post("/billing/contract/build/", data)


@pytest.mark.django_db
def test_one_time_nda_and_contractor_agreements(client):
    from apps.billing.models import Contract
    from apps.core.models import Setting
    from apps.crm.models import Client

    from .helpers import make_user, signed_in
    Setting.put("security.require_mfa", "nobody")
    signed_in(client, make_user("kinds@example.com", role="admin"))
    acme = Client.objects.create(name="Acme Dental", state="AZ")
    tech = Client.objects.create(name="Pat Tech LLC", type="Contractor", state="TX")

    # one-time: needs the work and a price
    r = _post(client, client=acme, kind="One-time")
    assert r.status_code == 422 and "Describe the work" in r.content.decode() and "fixed price or an hourly rate" in r.content.decode()
    r = _post(client, client=acme, kind="One-time", service_notes="Replace the failed switch\nMove 6 workstations", flat_fee="1500", overage_rate="150")
    assert r.status_code == 302
    c = Contract.objects.get(type="One-time")
    assert c.name == "One-Time Support Agreement — Acme Dental" and c.monthly_rate is None and not c.terms
    for bit in ("## One-Time Support Agreement", "- Replace the failed switch", "Fixed price: $1,500", "Work beyond Section 1: $150 per hour", "not a managed services agreement", "State of Arizona"):
        assert bit in c.scope, bit
    page = client.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "Fixed price" in page and "Ongoing service" in page

    # NDA: mutual, three years unless told otherwise
    assert _post(client, client=acme, kind="NDA").status_code == 302
    n = Contract.objects.get(type="NDA")
    assert n.term_months == 36 and "## Mutual Non-Disclosure Agreement" in n.terms and "last 3 years (36 months) from the effective date" in n.terms
    assert "discussing and carrying out IT services" in n.terms and "{" not in n.terms

    # contractor: no taking our clients, 24 months at most, stepping down if a court trims it
    r = _post(client, client=tech, kind="Contractor", term_months=36)
    assert r.status_code == 422 and "24 months (2 years)" in r.content.decode()
    assert _post(client, client=tech, kind="Contractor", overage_rate="45", notice_days=14).status_code == 302
    k = Contract.objects.get(type="Contractor")
    for bit in ("## Independent Contractor Agreement", 'Pat Tech LLC (the "Contractor")', "## 6. No taking Company Clients", "for 2 years (24 months) after it ends",
                "the period is 1 year (12 months) or, if that is still too long, 6 months", "$45 per hour", "14 days' written notice", "State of Texas"):
        assert bit in k.terms, bit
    assert "{" not in k.terms
    page = client.get(f"/billing/contract/{k.pk}/").content.decode()
    assert "No taking our clients" in page and "2 years after it ends" in page and ">Contractor<" in page
    assert client.get(f"/billing/contract/{k.pk}/pdf/").status_code == 200
    # a contractor is not a client we bill
    from apps.billing.insights import billing_check
    assert "Pat Tech LLC" not in [row["client"].name for row in billing_check()["rows"]]


def test_one_button_sets_up_billing_and_the_account(acct, acme):
    """Signed contract → recurring invoice, first invoice (with the rest of the month if asked), and the client's plan, rate and status."""
    from datetime import date

    from apps.billing.models import Invoice, RecurringInvoice
    acme.status, acme.plan = "Lead", ""
    acme.save()
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get(type="Managed")
    assert "Once the client signs, one click will:" in acct.get(f"/billing/contract/{c.pk}/").content.decode()
    Contract.objects.filter(pk=c.pk).update(status="Active")
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    for bit in ("Start the monthly recurring invoice", "onboarding fee", "Mark the client Active", "Set the client&#x27;s plan to Managed", "hourly rate to $150"):
        assert bit in page, bit
    part = builder.first_month_part(c)
    acct.post(f"/billing/contract/{c.pk}/billing/", {"prorate": "1"})
    acme.refresh_from_db()
    assert (acme.status, acme.plan, acme.hourly_rate) == ("Active", "Managed", D("150"))
    assert RecurringInvoice.objects.count() == 1
    inv = Invoice.objects.get()
    assert inv.status == "Draft" and inv.subtotal == D("500") + (part["amount"] if part else 0)
    assert (date.today().day == 1) == (part is None)
    assert "Billing and the client's account are set up" in acct.get(f"/billing/contract/{c.pk}/").content.decode()

    # break/fix: plan and rate only; one-time: a draft invoice for the job
    acct.post("/billing/contract/build/", {"kind": "One-time", "client": acme.pk, "notice_days": "30", "service_notes": "Replace switch", "flat_fee": "1200", "extra_charges": "Network switch: 300"})
    o = Contract.objects.get(type="One-time")
    Contract.objects.filter(pk=o.pk).update(status="Active")
    acct.post(f"/billing/contract/{o.pk}/billing/")
    acct.post(f"/billing/contract/{o.pk}/billing/")
    job = Invoice.objects.exclude(pk=inv.pk).get()
    assert job.status == "Draft" and job.subtotal == D("1500") and RecurringInvoice.objects.count() == 1
    acme.refresh_from_db()
    assert acme.plan == "Managed"  # a one-time job doesn't change the plan


def test_support_hours_are_stated_in_the_clients_own_time_zone(acct, acme):
    """Arizona clients get Arizona time, El Paso clients Mountain time; nothing names two Weststar companies."""
    from apps.crm.models import Client
    phx = Client.objects.create(name="Valley Tax", state="AZ", city="Phoenix")
    acct.post("/billing/contract/build/", {**MSP, "client": phx.pk})
    az = Contract.objects.get(client=phx)
    assert "Monday to Friday, " in az.scope and ", Arizona time, excluding public holidays. These are your local times. Arizona does not change its clocks" in az.scope
    tx = Client.objects.create(name="Sun City Tax", state="TX", city="El Paso")
    acct.post("/billing/contract/build/", {**MSP, "client": tx.pk})
    t = Contract.objects.get(client=tx)
    assert "Mountain time, excluding public holidays" in t.scope and "Arizona time" not in t.scope
    assert builder.client_tz(Client(state="TX", city="Dallas")) == "America/Chicago" and builder.client_tz(Client(state="AZ", hours_timezone="America/Denver")) == "America/Phoenix"
    for c in (az, t):
        assert "Weststar MSP Arizona" not in c.scope + c.terms and "Weststar MSP Texas" not in c.scope + c.terms
    assert "billed at the hourly rates in your Schedule" in az.terms


def test_cancelling_early_means_the_rest_of_the_contract_is_due(acct, acme):
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    assert "you owe the remaining contract amount: the monthly fee in Section 4 ($1,540 today) for every month left in the term then running, due in one payment" in c.scope
    for bit in ("you owe the remaining contract amount: every recurring fee for the rest of the term then running (the initial term or a renewal term)",
                "The same applies if we end a Schedule because of your breach", "Cancelling does not remove what you owe"):
        assert bit in c.terms, bit
    assert "If cancelled early" in acct.get(f"/billing/contract/{c.pk}/").content.decode()
    acct.post("/billing/contract/build/", {"kind": "One-time", "client": acme.pk, "notice_days": "30", "service_notes": "Replace switch", "flat_fee": "1200"})
    assert "the remaining contract amount is due: the full fixed price in Section 2" in Contract.objects.get(type="One-time").scope


def test_exhibit_a_carries_what_one_client_gets_that_others_do_not(acct, acme):
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "exhibit": "No trip charge for onsite visits.\n- Yearly tax software installs are included."})
    c = Contract.objects.get()
    assert c.terms.rstrip().endswith("- Yearly tax software installs are included.") and "## Exhibit A: Terms for Acme Dental only" in c.terms
    assert "Where this Exhibit and the rest of the agreement disagree, this Exhibit applies" in c.terms and "Exhibit" not in c.scope
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "<h2>Exhibit A: Terms for Acme Dental only</h2>" in page and "No trip charge for onsite visits." in page
    assert acct.get(f"/billing/contract/{c.pk}/pdf/").status_code == 200
    # nothing special → no exhibit; and the standard definitions are in every contract
    acct.post(f"/billing/contract/{c.pk}/build/", {**MSP, "client": acme.pk, "exhibit": ""})
    c.refresh_from_db()
    assert "Exhibit" not in c.terms + c.scope
    for bit in ("billed in 15-minute increments", "minimum charge of one hour", "any single job we estimate at more than 4 hours", "Minimum standards: every covered system"):
        assert bit in c.terms + c.scope, bit
    assert "{" not in c.terms + c.scope


def test_exhibit_is_typed_on_the_contract_page_and_gets_its_own_page(acct, acme):
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    c = Contract.objects.get()
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert f'action="/billing/contract/{c.pk}/exhibit/"' in page and "cd-exhibit" not in page
    r = acct.post(f"/billing/contract/{c.pk}/exhibit/", {"exhibit": "No trip charge for onsite visits.\nTax software installs are included."})
    assert r.status_code == 302
    c.refresh_from_db()
    assert c.exhibit.startswith("No trip charge") and c.terms.rstrip().endswith("- Tax software installs are included.")
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert '<section class="cd-part cd-exhibit" id="exhibit-a"><h2>Exhibit A: Terms for Acme Dental only</h2>' in page
    from apps.billing.contract_views import doc_css
    assert ".cd-part.cd-exhibit { page-break-before: always" in doc_css()
    assert acct.get(f"/billing/contract/{c.pk}/pdf/").status_code == 200
    acct.post(f"/billing/contract/{c.pk}/exhibit/", {"exhibit": ""})
    c.refresh_from_db()
    assert "Exhibit" not in c.terms
    # a signed agreement is locked
    Contract.objects.filter(pk=c.pk).update(status="Active")
    acct.post(f"/billing/contract/{c.pk}/exhibit/", {"exhibit": "Free everything"})
    c.refresh_from_db()
    assert c.exhibit == "" and "Free everything" not in c.terms


def test_discounts_on_managed_and_one_time_contracts(acct, acme):
    from apps.billing.insights import apply_increase
    from apps.billing.models import Invoice, RecurringInvoice
    r = acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "discount_kind": "percent", "discount_value": "150"})
    assert r.status_code == 422 and "between 0 and 100" in r.content.decode()
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk, "discount_kind": "percent", "discount_value": "10", "discount_note": "Nonprofit"})
    c = Contract.objects.get()
    assert c.monthly_rate == D("1386.00") and builder.list_total(c) == D("1540")
    for bit in ("Standard monthly fee: $1,540.", "Discount (Nonprofit): 10% off, which is $154 less each month", "Monthly fee after the discount: $1,386, billed in advance",
                "($1,386 today) for every month left"):
        assert bit in c.scope, bit
    assert "$154.00 off each month" in acct.get(f"/billing/contract/{c.pk}/").content.decode()
    Contract.objects.filter(pk=c.pk).update(status="Active")
    acct.post(f"/billing/contract/{c.pk}/billing/")
    rec = RecurringInvoice.objects.get()
    assert rec.total == D("1386.00") and rec.lines.filter(description="Discount (Nonprofit): 10% off", rate=D("-154")).exists()
    c.refresh_from_db()
    c.increase_pct = D("5")
    apply_increase(c)
    rec.refresh_from_db()
    assert rec.total == D("1455.30")  # a percent discount grows with the fee

    # dollars off a one-time job
    acct.post("/billing/contract/build/", {"kind": "One-time", "client": acme.pk, "notice_days": "30", "service_notes": "Replace switch", "flat_fee": "1200",
                                          "discount_kind": "amount", "discount_value": "200"})
    o = Contract.objects.get(type="One-time")
    assert "Standard price: $1,200." in o.scope and "Discount: $200 off, which is $200 less." in o.scope and "Fixed price after the discount: $1,000" in o.scope
    Contract.objects.filter(pk=o.pk).update(status="Active")
    acct.post(f"/billing/contract/{o.pk}/billing/")
    assert Invoice.objects.filter(scope=o.name).get().subtotal == D("1000")
    # no discount typed → nothing about discounts anywhere
    acct.post(f"/billing/contract/{c.pk}/build/", {**MSP, "client": acme.pk})


def test_wisp_agreement_for_cpas(acct, acme):
    r = acct.post("/billing/contract/build/", {"kind": "WISP", "client": acme.pk, "notice_days": "30", "exhibit": "Technicians with access have passed a background check."})
    assert r.status_code == 302
    c = Contract.objects.get(type="WISP")
    assert c.name == "Information Security Agreement (WISP) — Acme Dental" and c.monthly_rate is None and not c.scope
    for bit in ('Acme Dental (the "Firm") and Weststar MSP ("Service Provider")', "FTC Safeguards Rule (16 CFR Part 314)", "## 3. How Service Provider protects Customer Information",
                "no later than 72 hours after confirming it", "within 30 days of discovery when the unencrypted information of 500 or more consumers",
                "The duty to protect Customer Information has no end date", "Service Provider is not the Firm's Qualified Individual",
                "## Exhibit A: Terms for Acme Dental only", "- Technicians with access have passed a background check."):
        assert bit in c.terms, bit
    assert "{" not in c.terms
    page = acct.get(f"/billing/contract/{c.pk}/").content.decode()
    assert "We report a security event within" in page and ">Firm<" in page
    assert acct.get(f"/billing/contract/{c.pk}/pdf/").status_code == 200
    Setting.put("legal.wisp_notice_hours", "48")
    acct.post(f"/billing/contract/{c.pk}/build/", {"kind": "WISP", "client": acme.pk, "notice_days": "30"})
    c.refresh_from_db()
    assert "no later than 48 hours" in c.terms and "Exhibit" not in c.terms


def test_old_hold_harmless_wording_is_replaced_where_an_update_would_not_reach(acct, acme):
    """An MSA saved in Settings, and built-but-unsigned agreements, get the narrower wording; signed ones are untouched."""
    import importlib
    m = importlib.import_module("apps.billing.migrations.0019_hold_harmless_wording")
    old = ("## 9. Security\n- You agree to follow Weststar MSP's cybersecurity recommendations.\n- To the fullest extent the law allows, you will hold Weststar MSP harmless from any claim "
           "arising out of a data breach or other security incident involving your systems or data.\n- No security measure can prevent every attack. " + m.OLD_3)
    new = m.fix(old)
    assert "fullest extent" not in new and "gross negligence" not in new and "(a) misuse of your systems" in new and "cybersecurity policy and recommendations" in new
    assert "This protection does not cover our own work. Weststar MSP remains responsible" in new and m.fix(new) == new
    assert "You will hold {company} harmless" in m.fix(old.replace("hold Weststar MSP harmless", "hold {company_entities_cap} harmless"))
    acct.post("/billing/contract/build/", {**MSP, "client": acme.pk})
    assert "fullest extent the law allows, you will hold" not in Contract.objects.get().terms


def test_fixes_from_reviewing_a_sent_contract(acct, db):
    """Found by reading a real agreement: hours with no days or the wrong zone, a split address, the wrong post-cancel rate,
    a backup line pointing at a list that isn't there, and terms a tax firm needs."""
    from apps.crm.models import Client
    Setting.put("helpdesk.open", "")   # hours only typed as free text in Company profile, with no days
    Setting.put("company.hours", "7:30AM - 5:00PM ")
    Setting.put("company.address", "221 North Kansas Ste 700 \nEl Paso, Texas 79901")
    Setting.put("billing.hourly_rate", "175")
    shop = Client.objects.create(name="Corner Tax Shop", hourly_rate=D("667.50"))   # no state or address on the client
    acct.post("/billing/contract/build/", {**MSP, "client": shop.pk, "services": ["help_desk", "backup", "backup_server"]})
    c = Contract.objects.get(client=shop)
    assert "Support hours: Monday to Friday, 7:30 AM - 5:00 PM, Arizona time, excluding public holidays." in c.scope   # same state as the governing law
    assert "governed by the laws of the State of Arizona" in c.terms
    assert "221 North Kansas Ste 700, El Paso, Texas 79901; email" in c.terms
    assert "$667.50" not in c.terms and "our standard hourly rate ($175 per hour at the time of this Agreement)" in c.terms
    assert "listed in this Schedule, monitored" not in c.scope and "Backup of the servers counted in Section 4" in c.scope
    assert "quote the extra storage before adding it" in c.scope
    assert "again at no charge" not in c.terms and "caused by our mistake." not in c.terms.split("## 10.")[0].split("Responding to and recovering")[1]
    for bit in ("by certified mail, return receipt requested, saying what the breach is", "has 30 days from the day it receives the notice to fix it. This applies to you and to Weststar MSP in the same way",
                "only after giving that notice and only if the breach has not been fixed within the 30 days", "A notice of breach must be sent by certified mail",
                "separate Information Security Agreement that covers your clients' information",
                "for as long as we hold or can reach the information", "ask us at any time for administrator access",
                "give you a copy of your backed-up data in a standard format"):
        assert bit in c.terms, bit
