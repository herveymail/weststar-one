"""A quote's lines split into what repeats every month and what is charged once, with tax worked out for each part."""
from decimal import ROUND_HALF_UP, Decimal

ZERO, CENT = Decimal("0"), Decimal("0.01")


def parts(q, lines=None) -> dict:
    """{"split": any monthly lines?, "monthly": [...], "once": [...], "monthly_total", "once_total"} — totals include tax."""
    lines = list(q.lines.all()) if lines is None else lines
    monthly = [ln for ln in lines if getattr(ln, "monthly", False)]
    once = [ln for ln in lines if not getattr(ln, "monthly", False)]
    rate = q.tax_rate or ZERO

    def total(group):
        sub = sum((ln.line_total or ZERO for ln in group), ZERO)
        tax = (sum((ln.line_total or ZERO for ln in group if ln.taxable), ZERO) * rate / 100).quantize(CENT, ROUND_HALF_UP)
        return sub + tax
    m = total(monthly)
    return {"split": bool(monthly), "monthly": monthly, "once": once, "monthly_total": m, "once_total": (q.total or ZERO) - m if monthly else (q.total or ZERO)}


def deposit(q, pct: Decimal) -> Decimal:
    """The deposit due on acceptance: a share of the one-time part (monthly service isn't paid up front)."""
    if not pct or pct <= 0:
        return ZERO
    return (parts(q)["once_total"] * pct / 100).quantize(CENT, ROUND_HALF_UP)
