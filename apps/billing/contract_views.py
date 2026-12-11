"""Billing › Contracts: the agreement builder, the agreement page, and its PDF.

/billing/contract/build/           new agreement (MSA or Managed Services) — pick, fill in, the wording is written for you
/billing/contract/<pk>/build/      change the details of a draft and rebuild the wording
/billing/contract/<pk>/            the agreement as the client sees it, with Send for e-signature and the signed record
/billing/contract/<pk>/pdf/        PDF (with the signature page once signed)
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string

from apps.core import legal
from apps.core.audit import audit
from django.utils.safestring import SafeString

from apps.core.models import Setting
from apps.core.permissions import can
from apps.crm.models import Client

from . import contract_builder as builder
from . import contract_texts as T
from .models import Contract, contract_link


KIND_NAMES = {"MSA": "Master Services Agreement", "Managed": "Managed Services Agreement", "Break/fix": "Break/Fix Services Agreement",
              "One-time": "One-Time Support Agreement", "BAA": "Business Associate Agreement", "WISP": "Information Security Agreement (WISP)", "Training": "Security Awareness Training Agreement", "NDA": "Mutual Non-Disclosure Agreement",
              "Contractor": "Independent Contractor Agreement"}


class BuildForm(forms.ModelForm):
    kind = forms.ChoiceField(choices=[("Managed", "Managed services (MSP) contract"), ("Break/fix", "Break/fix contract (hourly, on request)"),
                                      ("One-time", "One-time support (a single job)"), ("MSA", "Master Services Agreement (MSA) only"),
                                      ("BAA", "Business Associate Agreement (BAA, for HIPAA clients)"),
                                      ("WISP", "Information security agreement (WISP, for CPAs and tax preparers)"),
                                      ("Training", "Security training only (StaffShield, per trainee)"), ("NDA", "Non-disclosure agreement (NDA)"),
                                      ("Contractor", "Contractor agreement (protects our clients)")])
    services = forms.MultipleChoiceField(choices=[], required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Contract
        fields = ["client", "name", "start_date", "term_months", "renewal_months", "auto_renew", "notice_days", "increase_pct", "include_msa", "msa",
                  "users", "user_rate", "workstations", "workstation_rate", "servers", "server_rate", "flat_fee", "setup_fee", "included_hours",
                  "overage_rate", "after_hours_rate", "trip_fee", "service_notes", "extra_charges", "exclusions", "exhibit", "training", "training_rate", "discount_kind", "discount_value", "discount_note", "our_signer", "our_title"]
        widgets = {"start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "service_notes": forms.Textarea(attrs={"rows": 3}),
                   "exclusions": forms.Textarea(attrs={"rows": 3}), "exhibit": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        self.fields["client"].queryset = Client.objects.filter(archived_at__isnull=True).order_by("name")
        self.fields["name"].required = False
        self.fields["discount_kind"].required = False
        self.fields["services"].choices = [(k, n) for k, n, _d in T.all_services()]
        self.fields["extra_charges"].widget = forms.Textarea(attrs={"rows": 3, "placeholder": "VoIP phones (8): 240\nAlarm monitoring: 45"})
        cid = (self.data.get("client") or self.initial.get("client") or (self.instance.client_id if self.instance.pk else None)) or 0
        self.fields["msa"].queryset = Contract.objects.filter(client_id=cid, type="MSA", archived_at__isnull=True).exclude(status__in=["Cancelled", "Expired"]).exclude(pk=self.instance.pk or 0)
        self.fields["msa"].empty_label = "— none —"
        for name, f in self.fields.items():
            w = f.widget
            if isinstance(w, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
                continue
            w.attrs.setdefault("class", "select" if isinstance(w, forms.Select) else "textarea" if isinstance(w, forms.Textarea) else "input")
            if isinstance(f, forms.DecimalField):
                w.attrs.setdefault("inputmode", "decimal")

    def clean(self):
        d = super().clean()
        if d.get("kind") == "Managed":
            if not (d.get("services") or (d.get("service_notes") or "").strip()):
                self.add_error("services", "Pick at least one service that is covered.")
            bad = builder.bad_charge_lines(d.get("extra_charges"))
            if bad:
                self.add_error("extra_charges", f"Couldn't read the amount on: “{bad[0][:60]}”. Write what it is, a colon, then the monthly amount — e.g. VoIP phones (8): 240")
            priced = bool(builder._CHARGE and [1 for ln in (d.get("extra_charges") or "").splitlines() if builder._CHARGE.match(ln.strip())]) or any((d.get(q) and d.get(r)) for q, r in (("users", "user_rate"), ("workstations", "workstation_rate"), ("servers", "server_rate"))) or d.get("flat_fee")
            if not priced:
                self.add_error("flat_fee", "Add a price: a count and a rate (users, computers or servers), or a base monthly fee.")
        if d.get("kind") == "Break/fix" and not d.get("overage_rate"):
            self.add_error("overage_rate", "Add the hourly rate.")
        kind = d.get("kind")
        if kind == "One-time":
            if not (d.get("service_notes") or "").strip():
                self.add_error("service_notes", "Describe the work, one item per line.")
            if not (d.get("flat_fee") or d.get("overage_rate")):
                self.add_error("flat_fee", "Add a fixed price or an hourly rate.")
            bad = builder.bad_charge_lines(d.get("extra_charges"))
            if bad:
                self.add_error("extra_charges", f"Couldn't read the amount on: “{bad[0][:60]}”. Write what it is, a colon, then the amount — e.g. Network switch: 240")
        if kind in ("NDA", "Contractor"):
            m = d.get("term_months")
            if kind == "Contractor" and m and m > 24:
                self.add_error("term_months", "The longest this can be is 24 months (2 years).")
            d["term_months"] = m or (24 if kind == "Contractor" else 36)
            d["auto_renew"] = False
        if kind == "Training" or (kind == "Managed" and d.get("training")):
            from apps.integrations import staffshield
            rate = d.get("training_rate")
            if rate is not None and rate <= 0:
                self.add_error("training_rate", "Type a price above zero, or leave it blank to use the standard price.")
            elif rate is None and staffshield.seat_price() <= 0:
                self.add_error("training_rate", "Type the price per trainee (no standard price is set in Settings › StaffShield training).")
        if kind not in ("Managed", "Training"):
            d["training"], d["training_rate"] = False, None
        if kind == "Training":
            d["training"] = True
        d["discount_kind"] = d.get("discount_kind") or "percent"
        dv = d.get("discount_value")
        if dv is not None and (dv < 0 or (d.get("discount_kind") == "percent" and dv > 100)):
            self.add_error("discount_value", "A percent discount is between 0 and 100." if dv >= 0 else "A discount can't be negative.")
        if kind not in ("Managed", "One-time"):
            d["discount_value"], d["discount_note"] = None, ""
        if d.get("msa") and d.get("include_msa"):
            d["include_msa"] = False   # already under a signed MSA: don't attach the terms a second time
        if d.get("kind") in ("MSA", "BAA", "WISP", "NDA", "Contractor"):
            d["include_msa"], d["msa"] = False, None
        return d


def _defaults(request, client=None) -> dict:
    def dec(key):
        v = (Setting.get(key, "") or "").strip()
        return v or None
    msa = Contract.objects.filter(client=client, type="MSA", status="Active", archived_at__isnull=True).first() if client else None
    kind = request.GET.get("kind")
    if kind == "WISP":
        return {"kind": kind, "client": client.pk if client else None, "notice_days": 30, "our_signer": request.user.name,
                "our_title": getattr(request.user, "title", "") or "", "include_msa": False}
    if kind in ("NDA", "Contractor"):
        return {"kind": kind, "client": client.pk if client else None, "term_months": 24 if kind == "Contractor" else 36, "notice_days": 14 if kind == "Contractor" else 30,
                "our_signer": request.user.name, "our_title": getattr(request.user, "title", "") or "", "include_msa": False}
    return {"kind": "Managed", "client": client.pk if client else None, "term_months": int(Setting.get("billing.contract_months", "") or 12), "auto_renew": Setting.get("billing.contract_auto_renew", "true") != "false",
            "notice_days": 30, "services": T.SERVICE_DEFAULTS, "overage_rate": (client.hourly_rate if client and client.hourly_rate else dec("billing.hourly_rate")),
            "after_hours_rate": dec("billing.afterhours_rate"), "our_signer": request.user.name, "our_title": getattr(request.user, "title", "") or "",
            "include_msa": msa is None and kind != "One-time", "msa": msa.pk if msa else None}


def _from_quote(q) -> dict:
    """Start the agreement from what the client accepted: its lines become the charges, its scope the notes. Staff check it before building."""
    every = list(q.lines.all())
    src = [ln for ln in every if ln.monthly] or every  # once lines are marked Monthly, only those become the contract's monthly charges
    lines = [f"{' '.join(ln.description.split())[:180]}{f' (x{float(ln.qty):g})' if ln.qty != 1 else ''}: {ln.line_total:.2f}" for ln in src if ln.line_total]
    notes = f"As quoted in {q.number or 'our quote'}, accepted by the client." + (f"\n{q.scope.strip()}" if (q.scope or "").strip() else "")
    return {"extra_charges": "\n".join(lines), "service_notes": notes[:4000]}


@login_required
def build(request, pk=None):
    if not can(request.user, "billing", "edit"):
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client"), pk=pk, archived_at__isnull=True) if pk else None
    if c and (c.signed or c.status in ("Active", "Expired", "Cancelled")):
        messages.error(request, "This agreement is signed or closed, so its details can't be changed. Make a new agreement instead.")
        return redirect(f"/billing/contract/{c.pk}/")
    client = Client.objects.filter(pk=request.GET.get("client_id") or 0).first()
    quote = None
    if not c and (request.GET.get("quote") or request.POST.get("quote") or "").isdigit():  # making the agreement for an accepted quote
        from .models import Quote
        quote = Quote.objects.select_related("client").filter(pk=int(request.GET.get("quote") or request.POST.get("quote")), archived_at__isnull=True).first()
        client = quote.client if quote else client
    if request.method == "POST":
        form = BuildForm(request.POST, instance=c, user=request.user)
        if form.is_valid():
            obj = form.save(commit=False)
            d = form.cleaned_data
            obj.type, obj.services = d["kind"], d["services"]
            obj.include_msa = d.get("include_msa", False)
            obj.msa = d.get("msa")
            if not obj.name:
                obj.name = KIND_NAMES[obj.type] + f" — {obj.client.name}"
            if not obj.pk:
                from apps.core.numbering import next_number
                obj.number, obj.status, obj.created_by = next_number("contract"), "Draft", request.user
                if quote and obj.client_id == quote.client_id:
                    obj.quote = quote
            builder.build(obj)
            audit(request, "update" if c else "create", "contracts", obj.pk, f"{'Rebuilt' if c else 'Built'} agreement {obj.name}", area="billing")
            messages.success(request, "Agreement built. Read it through, then send it for e-signature.")
            return redirect(f"/billing/contract/{obj.pk}/")
    else:
        init = {"kind": c.type if c.type in KIND_NAMES else "Managed", "services": c.services} if c else _defaults(request, client)
        if not c and request.GET.get("kind") in KIND_NAMES:
            init["kind"] = request.GET["kind"]
        if quote:
            init.update(_from_quote(quote))
        form = BuildForm(instance=c, initial=init, user=request.user)
    return render(request, "billing/contract_build.html", {"form": form, "c": c, "quote": quote, "ss_price": __import__("apps.integrations.staffshield", fromlist=["seat_price"]).seat_price() or "",                                                            "services": [(k, n, d.replace("{unlimited}", "Unlimited r")) for k, n, d in T.all_services()], "exclusions": [x.replace("{project_hours}", Setting.get("legal.project_hours", "") or "4") for x in T.EXCLUSIONS]},
                  status=422 if request.method == "POST" else 200)


DOC_TITLES = dict(KIND_NAMES)
EXHIBIT_KINDS = ("MSA", "Managed", "Break/fix", "One-time", "WISP", "Training")


class _Part(SafeString):
    """One part of the document (schedule, MSA, exhibit) as safe HTML, flagged when it is an exhibit."""
    exhibit = False


def _doc_parts(c, title: str) -> list:
    """The wording as document sections: a part title, then numbered clause headings."""
    import re

    from django.utils.safestring import mark_safe
    parts = []
    pieces = [p for raw in (c.scope, c.terms) for p in re.split(r"\n+(?=## Exhibit [A-Z]:)", raw or "")]  # an exhibit is its own part
    for raw in pieces:
        if not (raw or "").strip():
            continue
        h = str(legal.to_html(raw))  # already escaped
        m = re.match(r"<h3>(.*?)</h3>", h)
        if m:  # the part's own title; not repeated when it is the document's title
            same = not parts and m.group(1).strip().lower() == title.lower()
            h = ("" if same else f"<h2>{m.group(1)}</h2>") + h[m.end():]
        h = re.sub(r"<h3>(\d+)\.\s+", r'<h3><span class="n">\1.</span> ', h)
        part = _Part(mark_safe(h))  # noqa: S308 — to_html escaped every piece; only tags are added here
        part.exhibit = raw.lstrip().startswith("## Exhibit ")  # an exhibit starts on its own page
        parts.append(part)
    return parts


def _summary(c) -> list:
    """The handful of facts someone looks for first, shown in the Key terms box."""
    def money(v):
        return f"${v:,.2f}"

    def hours(v):
        return f"{float(v):g}"
    if c.type == "Training" and c.built:
        out = [("Price", f"{money(builder.training_rate(c))} per trainee a month"), ("Billed for", "People on the training roster"),
               ("Starts", f"{c.start_date:%B %-d, %Y}" if c.start_date else "On signing")]
        if c.term_months:
            out += [("Initial term", f"{c.term_months} months"), ("If cancelled early", "Rest of the term is due")]
        return out + [("Notice to cancel", f"{c.notice_days} days")]
    if c.type == "WISP" and c.built:
        return [("Covers", "Your clients' tax and financial information"), ("We report a security event within", f"{Setting.get('legal.wisp_notice_hours', '') or '72'} hours"),
                ("Lasts", "As long as we provide services"), ("Protection of the information", "No end date")]
    if c.type in ("NDA", "Contractor") and c.built:
        m = min(c.term_months or 24, 24) if c.type == "Contractor" else (c.term_months or 36)
        span = f"{m // 12} year{'s' if m != 12 else ''}" if m % 12 == 0 else f"{m} months"
        out = [("Starts", f"{c.start_date:%B %-d, %Y}" if c.start_date else "On signing")]
        if c.type == "NDA":
            return out + [("Protects", "Both parties"), ("Lasts", span)]
        if c.overage_rate:
            out.append(("Pay rate", money(c.overage_rate) + " an hour"))
        return out + [("No taking our clients", f"{span} after it ends"), ("Notice to end", f"{c.notice_days} days")]
    if c.type == "One-time" and c.built:
        off = builder.discount_amount(c, c.flat_fee or 0)
        out = [("Fixed price", money(c.flat_fee - off))] + ([("Discount", f"{money(off)} off")] if off else []) if c.flat_fee else []
        if c.overage_rate:
            out.append(("Extra work" if c.flat_fee else "Hourly rate", money(c.overage_rate) + " an hour"))
        if c.included_hours and not c.flat_fee:
            out.append(("Estimate", f"{hours(c.included_hours)} hours"))
        if c.trip_fee:
            out.append(("Trip charge", money(c.trip_fee)))
        return out + [("Starts", f"{c.start_date:%B %-d, %Y}" if c.start_date else "On signing"), ("Ongoing service", "None")]
    if c.type not in ("Managed", "Break/fix"):
        return []
    out = []
    if c.type == "Managed":
        if c.monthly_rate:
            out.append(("Monthly fee", money(c.monthly_rate)))
        if c.built and c.training:
            out.append(("Security training", f"{money(builder.training_rate(c))} per trainee a month"))
        if c.built and builder.discount_amount(c, builder.list_total(c)):
            out.append(("Discount", f"{money(builder.discount_amount(c, builder.list_total(c)))} off each month"))
        if c.built and c.term_months:
            out.append(("If cancelled early", "Rest of the term is due"))
        out.append(("Remote help desk", f"{hours(c.included_hours)} hours a month" if c.included_hours else "Unlimited") if c.built else
                   ("Included hours", f"{hours(c.included_hours)} a month" if c.included_hours else "—"))
        if c.overage_rate:
            out.append(("Extra hours" if c.included_hours else "Work outside the plan", money(c.overage_rate) + " an hour"))
    elif c.overage_rate:
        out.append(("Hourly rate", money(c.overage_rate) + " an hour"))
    if c.after_hours_rate:
        out.append(("After-hours rate", money(c.after_hours_rate) + " an hour"))
    if c.trip_fee:
        out.append(("Trip charge", money(c.trip_fee)))
    if c.setup_fee:
        out.append(("Onboarding fee", money(c.setup_fee) + " once"))
    out.append(("Starts", f"{c.start_date:%B %-d, %Y}" if c.start_date else "On signing"))
    if c.type == "Managed":
        if c.term_months:
            out.append(("Initial term", f"{c.term_months} months"))
        elif c.end_date:
            out.append(("Ends", f"{c.end_date:%B %-d, %Y}"))
        if c.auto_renew:
            out.append(("Renewal", f"Automatic, {c.renewal_months} months at a time" if c.renewal_months else "Automatic"))
        if c.notice_days:
            out.append(("Notice to cancel", f"{c.notice_days} days"))
    return out


def doc_context(c, for_pdf=False) -> dict:
    """What the agreement page, the client's page and the PDF all show."""
    from django.utils import timezone

    from apps.core.branding import login_brand, logo_url

    from .documents import _logo_light, _logo_src
    state, county = legal.jurisdiction(c.client)
    sig = c.signatures.order_by("-created_at").first()
    lines = builder.price_lines(c) if c.built and c.type == "Managed" else []
    name = Setting.get("company.name", "") or "Weststar MSP"
    co = {"name": name, "address": [x.strip() for x in (Setting.get("company.address", "") or "").splitlines() if x.strip()],
          "phone": Setting.get("company.phone", ""), "email": Setting.get("company.email", "") or Setting.get("email.support_address", ""),
          "website": (Setting.get("company.website", "") or "").replace("https://", "").replace("http://", "").strip("/")}
    cl = c.client
    town = ", ".join(x for x in (cl.city, " ".join(x for x in (cl.state, cl.zip) if x)) if x)
    from apps.crm import people
    person = people.main_contact(cl)
    title = DOC_TITLES.get(c.type) or c.name
    baa = c.type == "BAA"
    if sig:
        status = "Signed"
    elif c.status == "Draft":
        status = "Draft — not sent"
    elif c.status == "Sent":
        status = "Awaiting signature"
    else:
        status = c.status
    return {**login_brand(), "c": c, "client": cl, "company": name, "logo_url": logo_url(), "logo_src": _logo_src(for_pdf), "logo_light": _logo_light(), "co": co,
            "accent": Setting.get("brand.color", "") or "#0A4B85", "doc_title": title, "doc_eyebrow": "Agreement",
            "doc_date": sig.created_at if sig else (c.our_signed_at or timezone.now()), "doc_status": status,
            "provider_role": "Business Associate" if baa else "Company" if c.type == "Contractor" else "Service provider",
            "client_role": "Covered Entity" if baa else "Contractor" if c.type == "Contractor" else "Firm" if c.type == "WISP" else "Client",
            "client_lines": [x for x in (cl.address, town) if x], "client_contact": person.name if person else "",
            "parts": _doc_parts(c, title), "summary": _summary(c),
            "scope_html": legal.to_html(c.scope), "terms_html": legal.to_html(c.terms), "signature": sig, "price_lines": lines,
            "law": "" if c.built else f"This agreement is governed by the laws of the State of {state}" + (f"; any dispute will be heard in {county} County, {state}." if county else "."),
            "for_pdf": for_pdf}


def doc_css() -> str:
    """The document's stylesheet as text, for the PDF (which can't fetch files)."""
    from django.contrib.staticfiles import finders
    path = finders.find("billing/contract.css")
    if not path:
        return ""
    with open(path, encoding="utf-8") as f:
        return f.read().split("/* screen only */")[0]  # the PDF has no use for the phone layout


@login_required
def page(request, pk):
    if not can(request.user, "billing"):
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client", "msa"), pk=pk)
    from . import drive_backup
    return render(request, "billing/contract_page.html", {**doc_context(c), "drive_on": drive_backup.enabled(), "link": contract_link(c) if c.status != "Cancelled" else "",
                                                          "kind_name": KIND_NAMES.get(c.type, c.type),
                                                          "can_bill": c.type in ("Managed", "Break/fix", "One-time", "Training") and c.built and c.status == "Active" and can(request.user, "billing", "edit"),
                                                          "setup_steps": builder.setup_steps(c), "first_part": builder.first_month_part(c) if c.type == "Managed" and not c.recurring_id and not c.setup_invoice_id else None,
                                                          "can_exhibit": c.built and c.type in EXHIBIT_KINDS, "can_edit": can(request.user, "billing", "edit"), "editable": not c.signed and c.status in ("Draft", "Sent"),
                                                          "schedules": c.schedules.filter(archived_at__isnull=True) if c.type == "MSA" else []})


@login_required
def exhibit(request, pk):
    """Type Exhibit A straight on the contract's page: saved, and the wording rebuilt with it on its own page."""
    if request.method != "POST" or not can(request.user, "billing", "edit"):
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    if c.signed or c.status not in ("Draft", "Sent") or not c.built or c.type not in EXHIBIT_KINDS:
        messages.error(request, "A signed agreement can't be changed. Make a new agreement to change the exhibit.")
        return redirect(f"/billing/contract/{c.pk}/")
    c.exhibit = (request.POST.get("exhibit") or "").strip()[:20000]
    builder.build(c)
    audit(request, "update", "contracts", c.pk, f"{'Updated' if c.exhibit else 'Removed'} Exhibit A on {c.name}", area="billing")
    messages.success(request, "Exhibit A saved. It is the last page of the agreement." if c.exhibit else "Exhibit A removed.")
    return redirect(f"/billing/contract/{c.pk}/#exhibit")


@login_required
def billing(request, pk):
    """Signed contract → recurring invoice, first invoice, and the client's plan and hourly rate, in one click."""
    if request.method != "POST" or not can(request.user, "billing", "edit"):
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    if c.type not in ("Managed", "Break/fix", "One-time", "Training") or not c.built or c.status != "Active":
        messages.error(request, "Billing is set up once the contract is signed and active.")
        return redirect(f"/billing/contract/{c.pk}/")
    done = builder.setup_account(c, request.user, prorate=bool(request.POST.get("prorate")))
    if done:
        audit(request, "create", "contracts", c.pk, f"Set up billing and account from {c.name}: " + "; ".join(done), area="billing")
        messages.success(request, "Done: " + "; ".join(done) + ".")
    else:
        messages.info(request, "Billing for this contract is already set up.")
    return redirect(f"/billing/contract/{c.pk}/")


def pdf_bytes(c) -> bytes:
    import logging
    for name in ("fontTools", "weasyprint"):
        logging.getLogger(name).setLevel(logging.WARNING)
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher
    from apps.portal.views import _contract_hash
    ctx = doc_context(c, for_pdf=True)
    ctx["fingerprint"] = _contract_hash(c)
    ctx["intact"] = bool(ctx["signature"]) and ctx["signature"].content_hash == ctx["fingerprint"]
    ctx["doc_css"] = doc_css()
    html = render_to_string("billing/contract_pdf.html", ctx)
    return HTML(string=html, base_url=None, url_fetcher=URLFetcher(allowed_protocols={"data"}, allow_redirects=False)).write_pdf()


def pdf_response(c) -> HttpResponse:
    r = HttpResponse(pdf_bytes(c), content_type="application/pdf")
    safe = "".join(ch if ch.isalnum() else "-" for ch in (c.number or c.name))[:60].strip("-")
    r["Content-Disposition"] = f'attachment; filename="Agreement-{safe}.pdf"'
    r["Cache-Control"] = "private, no-store"
    return r


@login_required
def pdf(request, pk):
    if not can(request.user, "billing"):
        raise PermissionDenied
    return pdf_response(get_object_or_404(Contract.objects.select_related("client"), pk=pk))


@login_required
def drive(request, pk):
    """Save this signed agreement to Google Drive now (it would be copied within a few minutes anyway)."""
    from apps.core import gdrive

    from . import drive_backup
    if not can(request.user, "billing", "edit") or request.method != "POST":
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    if not c.signed:
        messages.error(request, "Only signed agreements are copied to Google Drive.")
    elif not drive_backup.enabled():
        messages.error(request, "Google Drive isn't connected yet (Settings › Google Drive backup).")
    else:
        try:
            drive_backup.save(c)
            messages.success(request, "Saved to Google Drive.")
        except gdrive.DriveError as e:
            messages.error(request, f"Couldn't save to Google Drive: {e}")
    return redirect(f"/billing/contract/{pk}/")
