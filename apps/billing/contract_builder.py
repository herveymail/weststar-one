"""Builds the wording of a client agreement from what was picked in the contract builder.

Two kinds:
- MSA: the Master Services Agreement on its own (the general terms; signed once per client).
- Managed: a Managed Services schedule — services covered, support hours, prices, term — either with the MSA terms
  attached (one signature covers both) or under an MSA the client already signed.

The result is saved into the contract's `scope` (the schedule) and `terms` (the MSA), which is what the client reads
and signs; the signature keeps a fingerprint of exactly that text.
"""
import re
from decimal import Decimal

from apps.core import legal
from apps.core.models import Setting

from . import contract_texts as T

ZERO = Decimal("0")


def _money(v) -> str:
    v = Decimal(v or 0)
    return f"${v:,.2f}".replace(".00", "")


def _dur(minutes: int) -> str:
    if minutes % 1440 == 0:
        d = minutes // 1440
        return f"{d} day{'s' if d != 1 else ''}"
    if minutes % 60 == 0:
        h = minutes // 60
        return f"{h} hour{'s' if h != 1 else ''}"
    return f"{minutes} minutes"


def _months(n) -> str:
    if not n:
        return "month to month"
    if n % 12 == 0:
        y = n // 12
        return f"{y} year{'s' if y != 1 else ''} ({n} months)"
    return f"{n} months"


def price_lines(c) -> list[tuple[str, Decimal]]:
    """The recurring price, line by line: (label, monthly amount)."""
    out = []
    for qty, rate, one, many in ((c.users, c.user_rate, "user", "users"), (c.workstations, c.workstation_rate, "computer", "computers"),
                                 (c.servers, c.server_rate, "server", "servers")):
        if qty and rate:
            out.append((f"{qty} {one if qty == 1 else many} × {_money(rate)} per {one} per month", Decimal(qty) * rate))
    if c.flat_fee:
        out.append(("Base monthly fee", c.flat_fee))
    out += extra_charges(c)
    return out


_CHARGE = re.compile(r"^(?P<label>.*?\S)\s*[:=|–—-]+\s*\$?\s*(?P<amt>[\d,]+(?:\.\d{1,2})?)\s*(?:/\s*mo(?:nth)?\.?|per month|a month|monthly)?\s*$", re.I)


def extra_charges(c) -> list[tuple[str, Decimal]]:
    """Other monthly charges typed one per line, e.g. "VoIP phones (8): 240" or "Alarm monitoring - $45/mo"."""
    out = []
    for ln in (c.extra_charges or "").splitlines():
        m = _CHARGE.match(ln.strip().lstrip("-•").strip())
        if m:
            out.append((m.group("label").strip()[:200], Decimal(m.group("amt").replace(",", ""))))
    return out


def bad_charge_lines(text: str) -> list[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip() and not _CHARGE.match(ln.strip().lstrip("-•").strip())]


def list_total(c) -> Decimal:
    """The monthly fee before any discount."""
    lines = price_lines(c)
    return sum((a for _l, a in lines), ZERO) if lines else (c.monthly_rate or ZERO)


def discount_amount(c, base: Decimal) -> Decimal:
    """Dollars taken off `base` by this contract's discount (never more than the base)."""
    v = c.discount_value or ZERO
    if v <= 0 or not base:
        return ZERO
    off = (base * v / 100) if c.discount_kind == "percent" else v
    return min(off, base).quantize(Decimal("0.01"))


def discount_label(c) -> str:
    """"Discount (Nonprofit): 10% off" — how the discount reads on the contract and the invoice."""
    v = c.discount_value or ZERO
    how = f"{v.normalize():f}% off" if c.discount_kind == "percent" else f"{_money(v)} off"
    return f"Discount ({c.discount_note.strip()}): {how}" if (c.discount_note or "").strip() else f"Discount: {how}"


def monthly_total(c) -> Decimal:
    """What the client is billed each month: the fee after the discount."""
    base = list_total(c)
    return base - discount_amount(c, base) if price_lines(c) else base  # a discount only applies to a contract priced in the builder


def _fill(text: str, values: dict) -> str:
    return re.sub(r"\{([a-z_]+)\}", lambda m: str(values.get(m.group(1), m.group(0))), text)


def _post_cancel_rate(c) -> str:
    """Support after the cancellation date is billed at the normal hourly rate, unless Settings names a special one."""
    special = (Setting.get("legal.post_cancel_rate", "") or "").strip()
    if special:
        return f"{_money(special)} per hour"
    normal = (Setting.get("billing.hourly_rate", "") or "").strip()   # our off-contract rate, not this client's contract rate
    try:
        return f"our standard hourly rate ({_money(normal)} per hour at the time of this Agreement)" if normal and Decimal(normal) > 0 else "our standard hourly rate in effect at the time"
    except Exception:  # noqa: BLE001 — a mistyped rate in Settings
        return "our standard hourly rate in effect at the time"


OFFICES = "its corporate office in El Paso, Texas and a local office in Phoenix, Arizona"
TZ_NAMES = {"America/Phoenix": "Arizona time", "America/Denver": "Mountain time", "America/Chicago": "Central time",
            "America/Los_Angeles": "Pacific time", "America/New_York": "Eastern time"}


def client_tz(client) -> str:
    """The time zone support hours are stated in: the client's own. Their saved zone if set, else worked out from their state."""
    from django.conf import settings
    if client is None:
        return settings.TIME_ZONE
    state, city = (client.state or "").strip().upper().rstrip("."), (client.city or "").lower()
    if state in ("AZ", "ARIZONA"):   # certain, whatever zone was saved on the client
        return "America/Phoenix"
    if client.hours_timezone:
        return client.hours_timezone
    if state in ("TX", "TEXAS"):
        return "America/Denver" if "el paso" in city or not city else "America/Chicago"
    if state in ("NM", "NEW MEXICO", "CO", "COLORADO", "UT", "UTAH"):
        return "America/Denver"
    if state in ("CA", "CALIFORNIA", "NV", "NEVADA"):
        return "America/Los_Angeles"
    # No state on the client: follow the state whose law governs the agreement, so the two never disagree.
    return "America/Denver" if legal.jurisdiction(client)[0] == "Texas" else "America/Phoenix"


def base_values(c) -> dict:
    v = legal.values(c.client, "msa")
    net = c.client.net_terms if c.client_id and c.client.net_terms is not None else int(Setting.get("billing.net_terms", "30") or 30)
    start = c.start_date
    offices = (Setting.get("legal.offices", OFFICES) or "").strip().rstrip(".")
    v.update({
        "client": c.client.name, "company_short": v["company"], "notice_days": c.notice_days or 30,
        "effective_date": f"{start:%B %-d, %Y}" if start else "the date it is signed by both parties",
        "net_terms_text": f"within {net} days of the invoice date" if net else "when you receive them",
        "liability_months": Setting.get("legal.liability_months", "") or "12",
        "breach_days": Setting.get("legal.baa_breach_days", "") or "10",
        "wisp_notice_hours": Setting.get("legal.wisp_notice_hours", "") or "72",
        "help_phone": f" at {v['company_phone']}" if v.get("company_phone") else "",
        "after_hours_phone": f" at {Setting.get('company.after_hours_phone', '')}" if Setting.get("company.after_hours_phone", "") else "",
        "portal_name": Setting.get("brand.app_name", "") or "Weststar ONE",
        # One company, two offices. (These three names are kept so agreement wording saved in Settings still fills in.)
        "entities_line": f" {v['company']} is one company, with {offices}." if offices else "",
        "company_entities_cap": v["company"], "company_entities_or_cap": v["company"],
        "cancel_email": Setting.get("legal.cancel_email", "chervey@weststarmsp.com") or v.get("support_email") or "our office",
        "transition_rate": _money(Setting.get("legal.transition_rate", "") or 175), "post_cancel_rate": _post_cancel_rate(c),
        "late_policy": v.get("late_policy") or "Balances not paid by the due date may be charged a late fee.",
        "bill_increment": Setting.get("legal.bill_increment", "") or "15", "bill_minimum": Setting.get("legal.bill_minimum", "") or "one hour",
        "project_hours": Setting.get("legal.project_hours", "") or "4",
    })
    return v


def msa_text(c) -> str:
    return _fill(legal.text("msa"), base_values(c)).strip()


def wisp_text(c) -> str:
    return _fill(legal.text("wisp"), base_values(c)).strip()


def baa_text(c) -> str:
    return _fill(legal.text("baa"), base_values(c)).strip()


def _msa_line(c, v) -> str:
    if c.include_msa:
        return 'It is part of the Master Services Agreement between the parties that follows this Schedule (the "Agreement"); one signature covers both.'
    if c.msa_id:
        sig = c.msa.signatures.order_by("created_at").first()
        when = f" signed {sig.created_at:%B %-d, %Y}" if sig else ""
        return f'It is a Schedule under the Master Services Agreement between the parties{when}{" (" + c.msa.number + ")" if c.msa.number else ""} (the "Agreement").'
    return f'It is governed by {v["company"]}\'s standard terms of service (the "Agreement").'


def _support_lines(v, managed: bool, after_hours_included=False, after_hours_rate=None, client=None) -> list[str]:
    from apps.helpdesk import hours as H
    from apps.helpdesk import services as hd
    office = " ".join(H.office_label().replace(" · ", ", ").replace("Mon–Fri", "Monday to Friday").split()).strip(" ,.")
    office = re.sub(r"(\d)\s*([AaPp])\.?[Mm]\.?", lambda m: f"{m.group(1)} {m.group(2).upper()}M", office)   # "7:30AM" → "7:30 AM"
    if office and not re.search(r"mon|tue|wed|thu|fri|sat|sun|day|24", office, re.I):
        office = f"Monday to Friday, {office}"   # hours typed without days in Company profile
    tz = client_tz(client)
    zone = TZ_NAMES.get(tz, "")
    same = " Arizona does not change its clocks, so these hours are the same all year." if tz == "America/Phoenix" else ""
    sup = [f"- Support hours: {office}{', ' + zone if zone else ''}, excluding public holidays. These are your local times.{same}" if office
           else "- Support hours: our normal business hours in your time zone, excluding public holidays.",
           "- How to ask for help: the client portal, email " + (v.get("support_email") or "our support address") + (f", or phone {v['company_phone']}" if v.get("company_phone") else "") + "."]
    targets = ", ".join(f"{p} — {_dur(hd.response_minutes(p, None))}" for p in ("Critical", "High", "Medium", "Low"))
    if managed:
        sup.append(f"- Response targets, counted during support hours{' (Critical around the clock)' if Setting.get('tickets.sla_critical_247', 'true') != 'false' else ''}: {targets}.")
    else:
        sup.append(f"- We aim to respond within these times during support hours, as our schedule allows: {targets}. These are goals, not guarantees.")
    sup.append("- Critical means your business cannot operate; High means a person or key system cannot work; Medium and Low are everything else.")
    if after_hours_included:
        sup.append("- Emergency support outside support hours is included for issues that stop your business from operating.")
    elif after_hours_rate:
        sup.append("- Support outside support hours is available at the after-hours rate" + (" in Section 4." if managed else " above."))
    return sup


def hourly_text(c) -> str:
    v = base_values(c)
    pr = [f"- Standard rate: {_money(c.overage_rate)} per hour during support hours."]
    if c.after_hours_rate:
        pr.append(f"- After-hours rate: {_money(c.after_hours_rate)} per hour outside support hours.")
    if c.trip_fee:
        pr.append(f"- Onsite trip charge: {_money(c.trip_fee)} per visit.")
    if c.included_hours:
        pr.append(f"- Minimum charge: {c.included_hours.normalize():f} hour{'s' if c.included_hours != 1 else ''} per onsite visit.")
    pr += [f"- {ln.strip().lstrip('-').strip()}" for ln in (c.service_notes or "").splitlines() if ln.strip()]
    pr.append("- Time is billed for the time worked, including travel where a trip charge does not apply.")
    v.update({"msa_line": _msa_line(c, v), "pricing": "\n".join(pr), "support": "\n".join(_support_lines(v, False, after_hours_rate=c.after_hours_rate, client=c.client)),
              "start_text": f"{c.start_date:%B %-d, %Y}" if c.start_date else "the date it is signed"})
    return re.sub(r"\n{3,}", "\n\n", _fill(T.HOURLY_SCHEDULE, v)).strip()


def schedule_text(c) -> str:
    v = base_values(c)
    picked = [k for k in (c.services or [])]
    catalog = T.all_services()
    names = dict((k, (n, d)) for k, n, d in catalog)
    capped = bool(c.included_hours)
    hrs = f"{c.included_hours.normalize():f} hour{'s' if c.included_hours != 1 else ''}" if capped else ""
    # Never promise "unlimited" on a contract that includes a set number of hours.
    svc = [f"- {names[k][0]}: {names[k][1].replace('{unlimited}', 'R' if capped else 'Unlimited r')}"
           + (f" Up to {hrs} per month are included (Section 4)." if capped and k == "help_desk" else "") for k, _n, _d in catalog if k in picked]
    svc += [f"- {ln.strip().lstrip('-').strip()}" for ln in (c.service_notes or "").splitlines() if ln.strip()]
    sup = _support_lines(v, True, "after_hours" in picked, c.after_hours_rate, client=c.client)
    # pricing
    lines, total = price_lines(c), monthly_total(c)
    pr = [f"- {label}: {_money(amt)} per month." for label, amt in lines] if len(lines) > 1 or (lines and c.extra_charges) else []
    off = discount_amount(c, list_total(c))
    if off:
        pr.append(f"- Standard monthly fee: {_money(list_total(c))}.")
        pr.append(f"- {discount_label(c)}, which is {_money(off)} less each month for as long as this Schedule is in effect.")
    pr.append(f"- Monthly fee{' after the discount' if off else ''}: {_money(total)}, billed in advance each month.")
    if c.training:
        pr.append(f"- StaffShield security awareness training: {_money(training_rate(c))} per trainee, per month, on top of the monthly fee. "
                  "Each month we bill for the number of your staff on the training roster; adding or removing people changes the next invoice.")
    if c.setup_fee:
        pr.append(f"- One-time onboarding fee: {_money(c.setup_fee)}, due when this Schedule is signed.")
    if c.included_hours:
        pr.append(f"- The monthly fee includes up to {hrs} of help desk support per month: the time our technicians spend on support requests from your users. Unused hours do not carry over.")
        pr.append("- Only help desk time counts toward those hours. The other Covered Services in Section 2, including monitoring, patching, backups, security and the work we do "
                  "behind the scenes on your servers and network, are included in the monthly fee and are not limited by hours.")
    else:
        pr.append("- Covered Services are not metered: there is no hourly charge for them.")
    if c.overage_rate:
        pr.append(f"- {'Help desk support beyond the included hours, and work that is not covered' if c.included_hours else 'Work that is not covered'}: {_money(c.overage_rate)} per hour during support hours.")
    if c.after_hours_rate:
        pr.append(f"- After-hours rate: {_money(c.after_hours_rate)} per hour outside support hours.")
    if c.trip_fee:
        pr.append(f"- Onsite trip charge: {_money(c.trip_fee)} per visit" + ("" if "onsite" in picked else " (onsite visits are not part of the Covered Services)") + ".")
    elif "onsite" not in picked:
        pr.append("- Onsite visits are not part of the Covered Services and are billed at the hourly rate.")
    # exclusions
    ex = [f"- {x.replace('{project_hours}', str(v['project_hours']))}" for x in T.EXCLUSIONS] + [f"- {ln.strip().lstrip('-').strip()}" for ln in (c.exclusions or "").splitlines() if ln.strip()]
    msa_line = _msa_line(c, v)
    renew = c.renewal_months or c.term_months or 12
    v.update({
        "covered_intro": (f'The following services ("Covered Services") are included for the monthly fee, for the users, devices and locations counted in Section 4. '
                          f"Help desk support is included up to {hrs} per month; the other services are not limited by hours:" if capped else
                          'The following services are included for the monthly fee ("Covered Services"), for the users, devices and locations counted in Section 4:'),
        "msa_line": msa_line, "services": "\n".join(svc) or "- (no services picked yet)", "support": "\n".join(sup), "pricing": "\n".join(pr), "exclusions": "\n".join(ex),
        "start_text": f"{c.start_date:%B %-d, %Y}" if c.start_date else "the date this Schedule is signed",
        "term_text": _months(c.term_months),
        "renewal_text": (f"this Schedule renews automatically for successive terms of {_months(renew).split(' (')[0]}." if c.auto_renew and c.term_months
                         else "this Schedule continues month to month until either party ends it." if not c.term_months
                         else "this Schedule ends at the end of the initial term unless both parties agree in writing to renew it."),
        "increase_line": f"- At each renewal the monthly fee increases by {c.increase_pct.normalize():f}%." if c.increase_pct else "",
        "early_line": ("If you cancel this Schedule before the end of its term, you owe the remaining contract amount: the monthly fee in Section 4 "
                       f"({_money(total)} today) for every month left in the term then running, due in one payment on the cancellation date. "
                       "The only exception is where you end it because of a material breach by us that we did not fix, as the Agreement describes." if c.term_months
                       else "Because this Schedule runs month to month, there is no early-termination charge. You pay through the end of the notice period."),
    })
    return re.sub(r"\n{3,}", "\n\n", _fill(T.MSP_SCHEDULE, v)).strip()


def _notes(c) -> list[str]:
    return [f"- {ln.strip().lstrip('-•').strip()}" for ln in (c.service_notes or "").splitlines() if ln.strip()]


def _span(months: int) -> str:
    """36 → "3 years (36 months)", 18 → "18 months"."""
    if months % 12 == 0:
        y = months // 12
        return f"{y} year{'s' if y != 1 else ''} ({months} months)"
    return f"{months} month{'s' if months != 1 else ''}"


def _start(c) -> str:
    return f"{c.start_date:%B %-d, %Y}" if c.start_date else "the date it is signed"


def one_time_text(c) -> str:
    v = base_values(c)
    pr = []
    off = discount_amount(c, c.flat_fee or ZERO)
    if c.flat_fee and off:
        pr += [f"- Standard price: {_money(c.flat_fee)}.", f"- {discount_label(c)}, which is {_money(off)} less.",
               f"- Fixed price after the discount: {_money(c.flat_fee - off)} for the work in Section 1."]
    elif c.flat_fee:
        pr.append(f"- Fixed price: {_money(c.flat_fee)} for the work in Section 1.")
    if c.overage_rate:
        pr.append(f"- {'Work beyond Section 1' if c.flat_fee else 'Hourly rate'}: {_money(c.overage_rate)} per hour during our support hours.")
        if c.included_hours and not c.flat_fee:
            pr.append(f"- We estimate about {c.included_hours.normalize():f} hour{'s' if c.included_hours != 1 else ''}. This is an estimate, not a cap; we will ask you before going past it.")
    if c.after_hours_rate:
        pr.append(f"- After-hours rate: {_money(c.after_hours_rate)} per hour outside support hours.")
    if c.trip_fee:
        pr.append(f"- Onsite trip charge: {_money(c.trip_fee)} per visit.")
    pr += [f"- {label}: {_money(amt)}." for label, amt in extra_charges(c)]
    if c.include_msa:
        msa, lim = " The Master Services Agreement that follows is part of it; one signature covers both.", "\n- Where the Master Services Agreement that follows says more on a subject, it applies as well."
    elif c.msa_id:
        msa, lim = " It is made under the Master Services Agreement between the parties.", "\n- The Master Services Agreement between the parties applies as well."
    else:
        msa, lim = "", ""
    v.update({"work": "\n".join(_notes(c)) or "- (describe the work)", "pricing": "\n".join(pr), "msa_line": msa, "limits_msa": lim, "start_text": _start(c),
              "warranty_days": Setting.get("legal.onetime_warranty_days", "") or "30"})
    return re.sub(r"\n{3,}", "\n\n", _fill(T.ONE_TIME, v)).strip()


def nda_text(c) -> str:
    v = base_values(c)
    purpose = " ".join((c.service_notes or "").split()).rstrip(".") or "discussing and carrying out IT services between the parties"
    v.update({"purpose": purpose, "nda_years": _span(c.term_months or 36)})
    return _fill(T.NDA, v).strip()


def contractor_text(c) -> str:
    v = base_values(c)
    months = min(c.term_months or 24, 24)
    steps = [m for m in (24, 12, 6) if m < months][:2]
    pr = [f"- The Company pays the Contractor {_money(c.overage_rate)} per hour for approved time worked."] if c.overage_rate else \
         ["- The Company pays the Contractor the rate agreed in writing for each assignment."]
    if c.after_hours_rate:
        pr.append(f"- After-hours work the Company asks for: {_money(c.after_hours_rate)} per hour.")
    if c.trip_fee:
        pr.append(f"- Onsite trip payment: {_money(c.trip_fee)} per visit.")
    pr.append("- The Contractor sends the Company an invoice or time record for each pay period, and the Company pays approved time within 15 days.")
    v.update({"work": "\n".join(_notes(c)), "pricing": "\n".join(pr), "protect_text": _span(months), "start_text": _start(c),
              "step_text": " or, if that is still too long, ".join(_span(m) for m in steps) if steps else "the longest period the court will enforce"})
    return re.sub(r"\n{3,}", "\n\n", _fill(T.CONTRACTOR, v)).strip()


def training_rate(c) -> Decimal:
    """Price per trainee a month on this contract: its own, else the standard StaffShield price in Settings."""
    if c.training_rate is not None:
        return c.training_rate
    from apps.integrations import staffshield
    return staffshield.seat_price()


def has_training(c) -> bool:
    return c.type == "Training" or (c.type == "Managed" and c.training)


def training_text(c) -> str:
    v = base_values(c)
    if c.include_msa:
        msa, lim = " The Master Services Agreement that follows is part of it; one signature covers both.", ""
    elif c.msa_id:
        msa, lim = " It is made under the Master Services Agreement between the parties.", ""
    else:
        msa = ""
        lim = ("\n- Our total liability under this Agreement is limited to the fees you paid us under it in the 12 months before the claim. "
               "Neither party is liable for lost profits, lost data or other indirect losses.")
    rate = _money(training_rate(c))
    renew = c.renewal_months or c.term_months
    v.update({"msa_line": msa, "limits": lim, "work": "\n".join(_notes(c)), "start_text": _start(c), "rate": rate,
              "term_line": f"Initial term: {_span(c.term_months)}." if c.term_months else "This Agreement runs month to month.",
              "renewal_line": (f"Renewal: it renews automatically for successive terms of {_span(renew)}. To stop a renewal, either party gives written notice at least {c.notice_days} days before the current term ends."
                               if c.term_months and c.auto_renew else f"Either party may end it with {c.notice_days} days' written notice."
                               if not c.term_months else f"It ends at the end of the initial term unless both parties agree to renew. Either party gives {c.notice_days} days' written notice of its plans."),
              "early_line": (f"If you cancel before the end of the term, you owe the remaining contract amount: {rate} for each trainee on your roster on the cancellation date, "
                             "for every month left in the term then running, due in one payment on the cancellation date. The only exception is where you end it because of a material breach by us that we did not fix."
                             if c.term_months else "Because this Agreement runs month to month, there is no early-termination charge. You pay through the end of the notice period.")})
    return re.sub(r"\n{3,}", "\n\n", _fill(T.TRAINING, v)).strip()


def exhibit_text(c) -> str:
    """Exhibit A: what this one client gets that the standard terms don't. Empty when there is nothing special."""
    items = [f"- {ln.strip().lstrip('-•').strip()}" for ln in (c.exhibit or "").splitlines() if ln.strip()]
    return _fill(T.EXHIBIT, {**base_values(c), "items": "\n".join(items)}).strip() if items else ""


def build(c, save=True):
    """Write the agreement's wording (and the monthly total) from the builder fields."""
    from datetime import date
    if c.type == "MSA":
        c.scope, c.terms = "", msa_text(c)
        c.monthly_rate = None
    elif c.type == "WISP":
        c.scope, c.terms, c.monthly_rate = "", wisp_text(c), None
    elif c.type == "Training":
        c.scope = training_text(c)
        c.terms = msa_text(c) if c.include_msa else ""
        c.monthly_rate = None   # billed by the number of trainees each month
    elif c.type == "BAA":
        c.scope, c.terms = "", baa_text(c)
        c.monthly_rate = None
    elif c.type == "NDA":
        c.scope, c.terms, c.monthly_rate = "", nda_text(c), None
    elif c.type == "Contractor":
        c.scope, c.terms, c.monthly_rate = "", contractor_text(c), None
    elif c.type == "One-time":
        c.scope = one_time_text(c)
        c.terms = msa_text(c) if c.include_msa else ""
        c.monthly_rate = None
    elif c.type == "Break/fix":
        c.scope = hourly_text(c)
        c.terms = msa_text(c) if c.include_msa else ""
        c.monthly_rate = None
    else:
        c.monthly_rate = monthly_total(c) or None
        c.scope = schedule_text(c)
        c.terms = msa_text(c) if c.include_msa else ""
        if c.start_date and c.term_months and not c.end_date:
            y, m = divmod(c.start_date.month - 1 + c.term_months, 12)
            try:
                c.end_date = date(c.start_date.year + y, m + 1, c.start_date.day) - __import__("datetime").timedelta(days=1)
            except ValueError:  # e.g. the 31st of a shorter month
                c.end_date = date(c.start_date.year + y, m + 1, 28)
    if c.type in ("MSA", "Managed", "Break/fix", "One-time", "WISP", "Training"):  # same list as contract_views.EXHIBIT_KINDS
        ex = exhibit_text(c)
        if ex and c.terms:   # always the last thing in the document
            c.terms += "\n\n" + ex
        elif ex:
            c.scope += "\n\n" + ex
    c.built = True
    if save:
        c.save()
    return c


def first_month_part(c, today=None) -> dict | None:
    """The monthly fee for the days left in the starting month (the recurring invoice only starts on the next 1st)."""
    from calendar import monthrange
    from datetime import date

    from django.utils import timezone
    today = today or timezone.localdate()
    start = c.start_date if c.start_date and c.start_date > today else today
    total = monthly_total(c)
    if start.day == 1 or not total:
        return None
    dim = monthrange(start.year, start.month)[1]
    days = dim - start.day + 1
    return {"amount": (total * days / dim).quantize(Decimal("0.01")), "days": days, "of": dim,
            "label": f"Managed services — {start:%b %-d} to {date(start.year, start.month, dim):%b %-d, %Y} ({days} of {dim} days)"}


def _client_changes(c) -> dict:
    """What the client's account should say once this contract is in force."""
    cl, out = c.client, {}
    if cl.status in ("Lead", "Inactive", "Former"):
        out["status"] = "Active"
    if c.type == "Managed" and not (cl.plan or "").startswith("Managed"):
        out["plan"] = "Managed"
    if c.type == "Break/fix" and cl.plan != "Break/fix":
        out["plan"] = "Break/fix"
    if c.type in ("Managed", "Break/fix") and c.overage_rate and cl.hourly_rate != c.overage_rate:
        out["hourly_rate"] = c.overage_rate
    return out


def setup_steps(c) -> list[str]:
    """Plain-words list of what "Set up billing and the account" will still do for this contract."""
    if c.type not in ("Managed", "Break/fix", "One-time", "Training") or not c.built:
        return []
    out = []
    if has_training(c):
        from apps.integrations.models import StaffShieldLink
        link = StaffShieldLink.objects.filter(client=c.client).first()
        if link is None or not link.enabled or link.seat_price != training_rate(c):
            out.append(f"Put the client on StaffShield training at {_money(training_rate(c))} per trainee a month" if link is None or not link.enabled
                       else f"Set their StaffShield price to {_money(training_rate(c))} per trainee a month")
    if c.type == "Managed" and not c.recurring_id and monthly_total(c) > 0:
        out.append(f"Start the monthly recurring invoice ({_money(monthly_total(c))}, billed on the 1st)")
    if not c.setup_invoice_id:
        if c.type == "Managed" and c.setup_fee:
            out.append(f"Make a draft invoice for the {_money(c.setup_fee)} onboarding fee")
        if c.type == "One-time" and (c.flat_fee or extra_charges(c)):
            out.append(f"Make a draft invoice for the job ({_money((c.flat_fee or ZERO) - discount_amount(c, c.flat_fee or ZERO) + sum((a for _l, a in extra_charges(c)), ZERO))})")
    ch = _client_changes(c)
    if "status" in ch:
        out.append("Mark the client Active")
    if "plan" in ch:
        out.append(f"Set the client's plan to {ch['plan']}")
    if "hourly_rate" in ch:
        out.append(f"Set the client's hourly rate to {_money(ch['hourly_rate'])}")
    return out


def setup_account(c, user=None, prorate=False) -> list[str]:
    """Everything a signed contract needs behind it: recurring invoice, first invoice, and the client's plan and rate. Safe to run twice."""
    from apps.crm.models import Client
    done = []
    ch = _client_changes(c)
    made = create_billing(c, user, prorate=prorate)
    if has_training(c):
        from apps.integrations import staffshield
        from apps.integrations.models import StaffShieldLink
        rate = training_rate(c)
        try:
            link = StaffShieldLink.objects.filter(client=c.client, enabled=True).first()
            if link is None:
                if not staffshield.configured():
                    raise staffshield.StaffShieldError("StaffShield isn't connected yet (Settings › StaffShield training)")
                link = staffshield.add(c.client, user)
                done.append("client put on StaffShield training")
            if link.seat_price != rate:
                link.seat_price = rate
                link.save(update_fields=["seat_price"])
                done.append(f"StaffShield price set to {_money(rate)} per trainee a month")
        except staffshield.StaffShieldError as e:
            done.append(f"StaffShield NOT set up: {e}")
    if made.get("recurring"):
        r = made["recurring"]
        done.append(f"recurring invoice of ${r.total:,.2f} a month, first one on {r.next_run:%b %-d, %Y}")
    if made.get("invoice"):
        inv = made["invoice"]
        what = "the job" if c.type == "One-time" else " and ".join(x for x in ("the onboarding fee" if c.setup_fee else "", "the rest of this month" if made.get("prorated") else "") if x)
        done.append(f"draft invoice {inv.number} for {what} (${inv.total:,.2f})")
    if ch:
        Client.objects.filter(pk=c.client_id).update(**ch)
        if "status" in ch:
            done.append("client marked Active")
        if "plan" in ch:
            done.append(f"plan set to {ch['plan']}")
        if "hourly_rate" in ch:
            done.append(f"hourly rate set to {_money(ch['hourly_rate'])}")
    return done


def create_billing(c, user=None, prorate=False) -> dict:
    """From a signed managed-services contract: the recurring monthly invoice, and a draft invoice for the onboarding fee."""
    from datetime import date, timedelta

    from django.db import transaction
    from django.utils import timezone

    from apps.core.numbering import next_number

    from .models import Contract, Invoice, InvoiceLine, RecurringInvoice, RecurringLine
    made = {}
    labor_tax = Setting.get("billing.labor_taxable", "no") == "yes"
    try:
        tax = Decimal(Setting.get("billing.default_tax_rate", "0") or 0)
    except Exception:  # noqa: BLE001
        tax = ZERO
    today = timezone.localdate()
    with transaction.atomic():
        c = Contract.objects.select_for_update().select_related("client").get(pk=c.pk)
        if c.type == "Managed" and not c.recurring_id and monthly_total(c) > 0:
            start = c.start_date if c.start_date and c.start_date > today else today
            first = start if start.day == 1 else date(start.year + (start.month == 12), start.month % 12 + 1, 1)   # billed in advance on the 1st
            r = RecurringInvoice.objects.create(name=c.name[:200], client=c.client, frequency="Month", next_run=first, status="Active", tax_rate=tax,
                                                notes=f"Per agreement {c.number or c.name}.", created_by=user)
            rows = []
            for qty, rate, what in ((c.users, c.user_rate, "per user"), (c.workstations, c.workstation_rate, "per computer"), (c.servers, c.server_rate, "per server")):
                if qty and rate:
                    rows.append((f"Managed services — {what}", qty, rate))
            if c.flat_fee:
                rows.append(("Managed services — base monthly fee", 1, c.flat_fee))
            rows += [(label, 1, amt) for label, amt in extra_charges(c)]
            if not rows:
                rows.append(("Managed services — monthly fee", 1, c.monthly_rate))
            off = discount_amount(c, list_total(c))
            if off and price_lines(c):
                rows.append((discount_label(c), 1, -off))
            for i, (desc, qty, rate) in enumerate(rows):
                RecurringLine.objects.create(schedule=r, description=desc, qty=qty, rate=rate, taxable=labor_tax, sort_order=i)
            r.recalc()
            c.recurring = made["recurring"] = r
        first_lines = []
        if c.type == "One-time":
            if c.flat_fee:
                first_lines.append((f"{c.name} — fixed price per agreement {c.number or c.name}", c.flat_fee))
                if discount_amount(c, c.flat_fee):
                    first_lines.append((discount_label(c), -discount_amount(c, c.flat_fee)))
            first_lines += extra_charges(c)
        else:
            if c.setup_fee:
                first_lines.append((f"One-time onboarding fee per agreement {c.number or c.name}", c.setup_fee))
            part = first_month_part(c, today) if prorate else None
            if part:
                first_lines.append((part["label"], part["amount"]))
                made["prorated"] = part["amount"]
        if not c.setup_invoice_id and first_lines:
            inv = Invoice.objects.create(number=next_number("invoice"), client=c.client, status="Draft", invoice_date=today,
                                         due_date=today + timedelta(days=c.client.net_terms or 0), tax_rate=tax,
                                         scope=(c.name if c.type == "One-time" else f"Getting started — {c.name}")[:255], created_by=user)
            for desc, amt in first_lines:
                InvoiceLine.objects.create(invoice=inv, description=desc[:500], qty=1, rate=amt, taxable=labor_tax)
            inv.recalc()
            c.setup_invoice = made["invoice"] = inv
        if made:
            Contract.objects.filter(pk=c.pk).update(recurring=c.recurring, setup_invoice=c.setup_invoice)
    return made
