"""Emergency fund: how many months of regular spending your cash covers (pure, no database).

Cash is every liquid account whose account type (Net Worth Config) is a
current/checking or savings account: money you can use straight away without
selling anything. Investment accounts don't count, even the cash held at a
broker or ETFs that could be sold, since their value can fall just when you
need it; pensions are illiquid. Regular spending leaves trips (occasional
spending) out, since you'd cut those first.
"""

import re

CASH_TYPES = re.compile(r"checking|current|debit|savings", re.I)
TARGET_MONTHS = (3, 6)          # the usual guideline: 3 months at least, 6 comfortable


def counts_as_cash(account: dict) -> bool:
    liquidity = (account.get("liquidity_status") or "").lower()
    liquid = "liquid" in liquidity and "illiquid" not in liquidity
    return liquid and bool(CASH_TYPES.search(account.get("account_type") or ""))


def emergency_fund(accounts: list[dict], monthly_spending: float | None, spending_window: dict | None = None) -> dict:
    """accounts: account_name, account_type, liquidity_status, value_chf (latest), as_of.
    monthly_spending: average regular spending per month, positive."""
    cash = sorted((a for a in accounts if counts_as_cash(a) and a.get("value_chf")), key=lambda a: -float(a["value_chf"]))
    total = round(sum(float(a["value_chf"]) for a in cash), 2)
    months = round(total / monthly_spending, 1) if monthly_spending and monthly_spending > 0 else None
    low, high = TARGET_MONTHS
    return {
        "cash_chf": total,
        "monthly_spending_chf": round(monthly_spending, 2) if monthly_spending else None,
        "spending_window": spending_window,
        "months": months,
        "target_months": list(TARGET_MONTHS),
        "status": None if months is None else "low" if months < low else "ok" if months < high else "comfortable",
        # Beyond the comfortable level: money that could be invested instead; below the minimum: what's missing.
        "above_target_chf": round(total - high * monthly_spending, 2) if months is not None and months > high else 0.0,
        "short_of_minimum_chf": round(low * monthly_spending - total, 2) if months is not None and months < low else 0.0,
        "accounts": [{"account_name": a["account_name"], "account_type": a.get("account_type"),
                      "value_chf": round(float(a["value_chf"]), 2), "as_of": str(a.get("as_of") or "")[:10]} for a in cash],
    }
