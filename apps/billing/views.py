"""Stripe webhook (no sign-in; checked by Stripe's signature) and staff payment actions."""
import json
import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST


from apps.core import mail
from apps.core.audit import audit
from apps.core.models import Setting
from apps.core.permissions import can
from apps.crm.models import Client

from . import payments, stripe_api
from .models import Invoice

log = logging.getLogger("weststar.payments")


@csrf_exempt
@require_POST
def stripe_webhook(request):
    try:
        event = stripe_api.verify_webhook(request.body, request.headers.get("Stripe-Signature", ""))
    except (stripe_api.StripeError, ValueError, json.JSONDecodeError) as e:
        log.warning("Stripe webhook rejected: %s", e)
        from django.utils import timezone

        from apps.core.models import Setting
        Setting.put("stripe.last_webhook_error", f"{timezone.now().isoformat()}|{str(e)[:200]}")
        return HttpResponse(status=400)
    try:
        payments.handle_event(event)
        from apps.core.models import Setting
        if Setting.get("stripe.last_webhook_error", ""):
            Setting.put("stripe.last_webhook_error", "")
    except stripe_api.StripeError as e:
        log.error("Stripe webhook %s failed: %s", event.get("type"), e)
        return HttpResponse(status=500)  # Stripe retries
    return HttpResponse("ok")


@login_required
@require_POST
def client_autopay(request, pk):
    """Client page › AutoPay box: send a setup link, charge now, or turn AutoPay off."""
    if not can(request.user, "billing", "edit"):
        raise PermissionDenied
    c = get_object_or_404(Client, pk=pk)
    action = request.POST.get("action")
    back = f"/clients/{c.pk}/?tab=Invoices"
    try:
        if action == "link":
            link = payments.make_link(c, by=request.user)
            to = [a.strip() for a in request.POST.get("to", "").replace(";", ",").split(",") if "@" in a]
            if to and mail.send(to, f"Set up AutoPay with {mail.from_address().split('<')[0].strip() or 'us'}", "email/autopay_setup_link",
                                {"c": c, "link": link, "expires": timezone.now() + timedelta(days=7)}):
                messages.success(request, f"Emailed the AutoPay setup link to {', '.join(to)}.")
            else:
                messages.info(request, f"Here's the AutoPay setup link (works once, for 7 days): {link}")
            audit(request, "autopay_link", "client", c.pk, f"AutoPay setup link made for {c.name}", area="billing")
        elif action == "off":
            payments.turn_off(c, by=request.user.name)
            messages.success(request, "AutoPay is off and the card was removed from Stripe.")
        elif action == "charge":
            inv = get_object_or_404(Invoice, pk=request.POST.get("invoice") or 0, client=c)
            p = payments.charge_invoice(inv, source="staff", by=request.user)
            if p and p.status == "Succeeded":
                messages.success(request, f"Charged ${p.amount} to {c.autopay_label} for {inv.number}.")
            elif p:
                messages.info(request, f"Bank payment of ${p.amount} started for {inv.number}; it clears in a few business days.")
            else:
                inv.refresh_from_db()
                messages.error(request, f"The charge didn't go through: {inv.autopay_error or 'declined'}")
    except stripe_api.StripeError as e:
        messages.error(request, str(e))
    return redirect(back)


# ── invoice / quote documents ──
def _doc_or_404(request, kind, pk, need="view"):
    from django.http import Http404

    from .documents import KINDS
    if kind not in KINDS:
        raise Http404
    if not can(request.user, "billing", need):
        raise PermissionDenied
    return get_object_or_404(KINDS[kind].objects.select_related("client"), pk=pk)


@login_required
def document(request, kind, pk):
    from django.shortcuts import render

    from .documents import context
    doc = _doc_or_404(request, kind, pk)
    ctx = context(doc, kind)
    ctx.update(can_edit=can(request.user, "billing", "edit"), slug="invoices" if kind == "invoice" else "quotes",
               payments=doc.payments.filter(archived_at__isnull=True).order_by("-paid_on") if kind == "invoice" else [],
               approvals=list(doc.approvals.order_by("-created_at")) if kind == "quote" else [],
               public_link=__import__("apps.billing.models", fromlist=["quote_link"]).quote_link(doc) if kind == "quote" else "")
    if kind == "quote":
        ctx["quote_contracts"] = list(doc.contracts.filter(archived_at__isnull=True))
    else:
        from . import insights
        ctx["credit_left"] = insights.credits_left(doc.client)
    return render(request, "billing/document.html", ctx)


@login_required
def document_pdf(request, kind, pk):
    from .documents import filename, pdf
    doc = _doc_or_404(request, kind, pk)
    r = HttpResponse(pdf(doc, kind), content_type="application/pdf")
    disp = "inline" if request.GET.get("view") else "attachment"
    r["Content-Disposition"] = f'{disp}; filename="{filename(doc, kind)}"'
    return r


def send_doc(request, doc, kind, to, cc, subject, message, attach=True) -> bool:
    """Email an invoice or quote (PDF attached, view-and-pay / approve link), mark a draft Sent, and audit it."""
    from . import documents
    from .models import invoice_link, quote_link
    link = invoice_link(doc) if kind == "invoice" else quote_link(doc)
    files = [(documents.filename(doc, kind), documents.pdf(doc, kind), "application/pdf")] if attach else None
    ctx = {"doc": doc, "message": message, "link": link, "sender": request.user.name, "meta": f"{documents.context(doc, kind)['title']} {doc.number}"}
    if not mail.send(to, subject, f"email/{kind}", ctx, cc=cc, attachments=files):
        return False
    if doc.status == "Draft":
        type(doc).objects.filter(pk=doc.pk).update(status="Sent")
    audit(request, "send", kind, doc.pk, f"Emailed {kind} {doc.number} to {', '.join(list(to) + list(cc))}", area="billing")
    return True


@login_required
def document_send(request, kind, pk):
    """Send an invoice/quote: edit the email, see exactly what goes out, PDF attached."""
    from django.shortcuts import render

    from apps.billing.payments import _billing_people

    from . import documents
    doc = _doc_or_404(request, kind, pk, "edit")
    if doc.status == "Void":
        messages.error(request, "This invoice is void.")
        return redirect(f"/billing/{kind}/{pk}/")
    from .models import invoice_link, quote_link
    link = invoice_link(doc) if kind == "invoice" else quote_link(doc)
    from apps.crm import people
    form = {"to": ", ".join(_billing_people(doc.client) if kind == "invoice" else people.main_emails(doc.client)), "cc": "", "subject": documents.default_subject(doc, kind),
            "message": documents.default_message(doc, kind), "attach": True}
    error = ""
    if request.method == "POST":
        form = {"to": request.POST.get("to", ""), "cc": request.POST.get("cc", ""), "subject": request.POST.get("subject", "")[:200],
                "message": request.POST.get("message", "")[:10000], "attach": request.POST.get("attach") == "1"}
        to = [a.strip() for a in form["to"].replace(";", ",").split(",") if "@" in a]
        cc = [a.strip() for a in form["cc"].replace(";", ",").split(",") if "@" in a]
        if request.POST.get("preview"):
            pass
        elif not to:
            error = "Add at least one email address."
        elif not doc.lines.exists():
            error = "Add line items before sending."
        else:
            if send_doc(request, doc, kind, to, cc, form["subject"], form["message"], form["attach"]):
                messages.success(request, f"Sent {doc.number} to {', '.join(to)}.")
                return redirect(f"/billing/{kind}/{pk}/")
            error = "The email couldn't be sent. Check Settings › Email sending (Send test email)."
    preview_ctx = {"doc": doc, "message": form["message"], "link": link, "sender": request.user.name, "company": Setting.get("company.name") or "Weststar MSP",
                   "meta": f"{'Invoice' if kind == 'invoice' else 'Quote'} {doc.number}"}
    from django.template.loader import render_to_string
    import re

    from django.utils.safestring import mark_safe
    email_html = mail.render_html(f"email/{kind}", preview_ctx, render_to_string(f"email/{kind}.txt", preview_ctx), form["subject"])
    m = re.search(r"<body[^>]*>(.*)</body>", email_html, re.S)
    email_html = mark_safe(m.group(1) if m else email_html)  # our own template; every value in it is escaped
    return render(request, "billing/send.html", {"doc": doc, "kind": kind, "form": form, "error": error, "email_html": email_html,
                                                  "title": "Invoice" if kind == "invoice" else "Quote", "mail_ok": mail.configured()})


@login_required
def contract_send(request, pk):
    """Email a contract for signature: the client reads and signs it from the link, no sign-in."""
    from django.shortcuts import render
    from django.template.loader import render_to_string
    import re

    from django.utils.safestring import mark_safe


    from .models import Contract, contract_link
    if not can(request.user, "billing", "edit"):
        raise PermissionDenied
    c = get_object_or_404(Contract.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    if c.status in ("Cancelled", "Expired"):
        messages.error(request, f"This contract is {c.status.lower()}.")
        return redirect(f"/billing/contract/{pk}/")
    link = contract_link(c)
    company = Setting.get("company.name") or "Weststar MSP"
    from apps.crm import people
    to_default = ", ".join(people.main_emails(c.client))
    first = ""
    pc = people.main_contact(c.client)
    if pc and pc.name:
        first = pc.name.split(" ")[0]
    form = {"to": to_default, "cc": "", "subject": (Setting.get("billing.contract_email_subject", "") or "Please sign: {name} — {company}").replace("{name}", c.name).replace("{number}", c.number or "").replace("{company}", company),
            "message": f"{'Hi ' + first + ',' if first else 'Hello,'}\n\nHere is our {c.type.lower()} agreement \"{c.name}\" for {c.client.name}. "
                       "You can read it and sign it online with the button below — no account or sign-in needed.\n\nLet us know if you have any questions."}
    error = ""
    if request.method == "POST":
        form = {"to": request.POST.get("to", ""), "cc": request.POST.get("cc", ""), "subject": request.POST.get("subject", "")[:200],
                "message": request.POST.get("message", "")[:10000]}
        to = [a.strip() for a in form["to"].replace(";", ",").split(",") if "@" in a]
        cc = [a.strip() for a in form["cc"].replace(";", ",").split(",") if "@" in a]
        if request.POST.get("preview"):
            pass
        elif not to:
            error = "Add at least one email address."
        else:
            ctx = {"c": c, "message": form["message"], "link": link, "sender": request.user.name, "company": company, "meta": f"Agreement {c.number or c.name}"}
            if mail.send(to, form["subject"], "email/contract", ctx, cc=cc):
                if c.status == "Draft":
                    Contract.objects.filter(pk=c.pk).update(status="Sent", updated_at=timezone.now())
                if not c.our_signed_at:  # sending it is us signing it
                    Contract.objects.filter(pk=c.pk).update(our_signed_at=timezone.now(), our_signer=c.our_signer or request.user.name,
                                                            our_title=c.our_title or getattr(request.user, "title", "") or "")
                audit(request, "send", "contracts", c.pk, f"Emailed contract {c} for signature to {', '.join(to + cc)}", area="billing")
                messages.success(request, f"Sent {c.name} to {', '.join(to)} for signature.")
                return redirect(f"/billing/contract/{pk}/send/")
            error = "The email couldn't be sent. Check Settings › Email sending (Send test email)."
    ctx = {"c": c, "message": form["message"], "link": link, "sender": request.user.name, "company": company, "meta": f"Agreement {c.number or c.name}"}
    email_html = mail.render_html("email/contract", ctx, render_to_string("email/contract.txt", ctx), form["subject"])
    m = re.search(r"<body[^>]*>(.*)</body>", email_html, re.S)
    email_html = mark_safe(m.group(1) if m else email_html)  # our own template; every value in it is escaped
    return render(request, "billing/contract_send.html", {"c": c, "form": form, "error": error, "email_html": email_html, "link": link,
                                                          "signature": c.signatures.order_by("-created_at").first(), "mail_ok": mail.configured()})


@login_required
def renewal_quote(request, pk):
    from apps.core.today import renewal_quote as make

    from .models import Renewal
    if request.method != "POST" or not can(request.user, "billing", "edit"):
        raise PermissionDenied
    r = get_object_or_404(Renewal.objects.select_related("client"), pk=pk, archived_at__isnull=True)
    q = make(r, request.user)
    if q is None:
        messages.error(request, "Pick a client for this renewal first.")
        return redirect(f"/m/renewals/?open_form=/m/renewals/{pk}/")
    audit(request, "create", "quote", q.pk, f"Renewal quote {q.number} for {r.item}", area="billing")
    messages.success(request, f"Draft quote {q.number} created. Check it, then send it.")
    return redirect(f"/billing/quote/{q.pk}/")
