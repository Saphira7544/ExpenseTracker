"""What a trip cost (pure, no database).

A trip's lines are its tagged transactions, split ones expanded into their parts,
already converted to the trip's currency at the rate of the day they were paid.
Only spending counts: income, investments and ignored categories (own-account
moves) don't. A refund on a tagged line is negative spending and lowers the total.
"""

from datetime import date

import pandas as pd

from app.services.analytics_core import SPENDING


def _r(x: float) -> float:
    return round(float(x), 2) + 0.0


def summary(lines: pd.DataFrame, start: date, end: date, budget: float | None = None) -> dict:
    """lines: transaction_id, paid_on, category, kind, value (negative = money out)."""
    days = (end - start).days + 1
    spending = lines[lines["kind"] == SPENDING] if not lines.empty else lines
    spent = -float(spending["value"].sum()) if not spending.empty else 0.0
    by_category = []
    if not spending.empty:
        per = (-spending.groupby(spending["category"].fillna("Uncategorized"))["value"].sum()).sort_values(ascending=False)
        by_category = [{"category": c, "spent": _r(v), "share_pct": round(v / spent * 100, 1) if spent else 0.0}
                       for c, v in per.items() if abs(v) >= 0.005]
    paid = pd.to_datetime(spending["paid_on"]).dt.date if not spending.empty else pd.Series(dtype=object)
    before = -float(spending.loc[paid < start, "value"].sum()) if not spending.empty else 0.0
    return {
        "days": days,
        "spent": _r(spent),
        "per_day": _r(spent / days),
        "paid_before": _r(before),            # booked ahead: flights, hotels
        "paid_during": _r(spent - before),    # on the trip and after (late card bills)
        "count": int(lines["transaction_id"].nunique()) if not lines.empty else 0,
        "by_category": by_category,
        "budget": _r(budget) if budget is not None else None,
        "budget_left": _r(budget - spent) if budget is not None else None,
        "budget_used_pct": round(spent / budget * 100, 1) if budget else None,
    }


def status(start: date, end: date, today: date) -> str:
    return "upcoming" if today < start else "past" if today > end else "now"
