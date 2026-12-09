"""Invoices and quotes as documents: the page clients see, the PDF, and sending them by email."""
import base64
import os
from decimal import Decimal

from django.template.loader import render_to_string

from apps.core.models import Setting

from .models import Invoice, Quote, invoice_link

KINDS = {"invoice": Invoice, "quote": Quote}


def _logo_src(for_pdf: bool) -> str:
    from apps.core.branding import _dir, logo_url
    name = Setting.get("brand.logo", "")
    if not name:
        return ""
    if not for_pdf:
        return logo_url()
    path = os.path.join(_dir(), name)
    if not os.path.exists(path):
        return ""
    mime = {"svg": "image/svg+xml", "png": "image/png", "webp": "image/webp"}.get(name.rsplit(".", 1)[-1], "image/jpeg")
    with open(path, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"


def _person(doc, kind):
    """Who the document is addressed to: the billing contact on an invoice, the main contact on a quote."""
    from apps.crm import people
    return people.billing_person(doc.client) if kind == "invoice" else (people.main_contact(doc.client) or people.billing_person(doc.client))


def _logo_light() -> bool:
    from apps.core.branding import logo_is_light
    return logo_is_light()


def context(doc, kind: str, for_pdf=False) -> dict:
    co = {k: Setting.get(f"company.{k}", "") for k in ("name", "address", "phone", "email", "website", "license_number")}
    co["email"] = Setting.get("company.billing_email", "") or co["email"]
    co["name"] = co["name"] or "Weststar MSP"
    co["website"] = co["website"].replace("https://", "").replace("http://", "").strip("/")
    is_inv = kind == "invoice"
    balance = (doc.total or Decimal(0)) - (getattr(doc, "amount_paid", 0) or Decimal(0)) if is_inv else Decimal(0)
    stamp = ""
    if is_inv and doc.status in ("Paid", "Void"):
        stamp = doc.status.upper()
    elif is_inv and doc.status == "Overdue":
        stamp = "OVERDUE"
    elif not is_inv and doc.status in ("Accepted", "Declined"):
        stamp = doc.status.upper()
    pct = Decimal(Setting.get("billing.quote_deposit_pct", "0") or 0) if not is_inv else Decimal(0)
    contact = _person(doc, kind)
    terms = fill(Setting.get("billing.invoice_terms" if is_inv else "billing.quote_terms", ""))
    if not is_inv and Setting.get("billing.quote_disclaimer", ""):
        terms = (terms + "\n\n" + fill(Setting.get("billing.quote_disclaimer", ""))).strip()
    from django.utils import timezone
    date_ = doc.invoice_date if is_inv else doc.quote_date
    due_ = doc.due_date if is_inv else doc.expires_on
    days = (due_ - date_).days if (date_ and due_) else None
    terms_label = ("Due on receipt" if days is not None and days <= 0 else f"Net {days}") if is_inv and days is not None else ""
    overdue = is_inv and balance > 0 and doc.status not in ("Draft", "Void", "Paid") and (doc.status == "Overdue" or (due_ and due_ < timezone.localdate()))
    from apps.core import legal
    state, county = legal.jurisdiction(doc.client)  # Texas clients: Texas law; everyone else Arizona (Settings › Legal & terms)
    law = ""
    if state:
        law = f"This {'invoice' if is_inv else 'quote'} is governed by the laws of the State of {state}" + (f", and any dispute will be heard in {county} County, {state}." if county else ".")
    from . import quote_math
    lines = list(doc.lines.all())
    extra = {"slip": is_inv and balance > 0 and doc.status not in ("Draft", "Void")}
    if is_inv:
        extra["payments"] = list(doc.payments.filter(archived_at__isnull=True, status="Succeeded").order_by("paid_on", "pk")) if doc.pk else []
        extra["paid_up"] = doc.status == "Paid"
    else:
        qp = quote_math.parts(doc, lines)
        extra.update(split=qp["split"], monthly_lines=qp["monthly"], once_lines=qp["once"], monthly_total=qp["monthly_total"], once_total=qp["once_total"],
                     open_quote=doc.status in ("Draft", "Sent"), next_steps=doc.status in ("Draft", "Sent"))
        if doc.pk and doc.status in ("Accepted", "Invoiced"):
            extra["approval"] = doc.approvals.filter(decision="accepted").order_by("-created_at").first()
            extra["after"] = {"contracts": list(doc.contracts.filter(archived_at__isnull=True)), "deposit": doc.deposit_invoice}
    return {
        "doc": doc, "kind": kind, "title": "Invoice" if is_inv else "Quote", "co": co, "logo_src": _logo_src(for_pdf), "logo_light": _logo_light(),
        "accent": Setting.get("brand.color", "") or "#0A4B85", "page_size": "letter",
        "date": doc.invoice_date if is_inv else doc.quote_date, "due": doc.due_date if is_inv else doc.expires_on,
        "lines": lines, "balance": balance, "today": timezone.localdate(), "tax_rate_txt": f"{float(doc.tax_rate):g}" if doc.tax_rate else "", "stamp": stamp, "bill_to_contact": contact.name if contact else "",
        "tax_label": Setting.get("billing.tax_label", "") or "Tax",
        "deposit_pct": pct, "deposit": quote_math.deposit(doc, pct) if not is_inv else 0, **extra,
        "pay_url": invoice_link(doc) if is_inv and doc.status not in ("Draft", "Void") else "",
        "instructions": Setting.get("billing.payment_instructions", "") if is_inv else "",
        "terms": terms, "terms_label": terms_label, "law": law,
        "late_notice": fill(Setting.get("billing.late_notice", "")) if overdue else "",
        "late_policy": late_policy() if is_inv else "",
        "legal_html": legal.html("invoice_terms" if is_inv else "quote_terms", doc.client), "footer": Setting.get("billing.invoice_footer" if is_inv else "billing.quote_footer", ""),
    }


def fill(text: str) -> str:
    """Put the current late-fee amount and grace period into terms text ({late_fee}, {grace_days})."""
    if "{" not in (text or ""):
        return text or ""
    from .latefees import fee_text, rules
    r = rules()
    return text.replace("{late_fee}", fee_text(r)).replace("{grace_days}", str(r["grace"]))


def late_policy() -> str:
    """One plain line about late fees, printed with the terms when late fees are on and the terms don't already say it."""
    from .latefees import fee_text, rules
    r = rules()
    if not r["on"]:
        return ""
    terms = Setting.get("billing.invoice_terms", "")
    if "{late_fee}" in terms:
        return ""
    when = f"more than {r['grace']} days past due" if r["grace"] else "not paid by the due date"
    return f"Late payment: a late fee of {fee_text(r)} is added to any balance {when}" + (", and again every 30 days it stays unpaid." if r["repeat"] else ".")


def pdf(doc, kind: str) -> bytes:
    import logging
    for name in ("fontTools", "weasyprint"):
        logging.getLogger(name).setLevel(logging.WARNING)
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    # Everything the PDF needs is inline (the logo is a data: URI): never touch the network or the disk.
    fetcher = URLFetcher(allowed_protocols={"data"}, allow_redirects=False)
    html = render_to_string("billing/pdf.html", context(doc, kind, for_pdf=True))
    return HTML(string=html, base_url=None, url_fetcher=fetcher).write_pdf()


def filename(doc, kind) -> str:
    return f"{'Invoice' if kind == 'invoice' else 'Quote'}-{doc.number or doc.pk}.pdf"


def default_subject(doc, kind) -> str:
    company = Setting.get("company.name", "") or "Weststar MSP"
    if kind == "invoice":
        tpl = Setting.get("billing.invoice_email_subject", "") or "Invoice {number} from {company}"
        return tpl.replace("{number}", doc.number or "").replace("{company}", company).replace("{total}", f"${doc.total:,.2f}").replace("{due_date}", f"{doc.due_date:%b %d, %Y}")
    tpl = Setting.get("billing.quote_email_subject", "") or "Quote {number} from {company}"
    return tpl.replace("{number}", doc.number or "").replace("{company}", company).replace("{total}", f"${doc.total:,.2f}")


def default_message(doc, kind) -> str:
    first = ""
    c = _person(doc, kind)
    if c:
        first = c.name.split(" ")[0]
    hi = f"Hi {first}," if first else "Hello,"
    if kind == "invoice":
        due = f" It's due {doc.due_date:%B %d, %Y}." if doc.due_date else ""
        return f"{hi}\n\nAttached is invoice {doc.number} for ${doc.total:,.2f}.{due}\n\nYou can view, download and pay it online with the button below — no sign-in needed. Thank you for your business!"
    return f"{hi}\n\nHere is quote {doc.number} for ${doc.total:,.2f}. You can review and approve it online with the button below.\n\nLet us know if you have any questions."
