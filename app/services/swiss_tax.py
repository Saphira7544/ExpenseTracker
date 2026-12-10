"""Swiss tax helpers for Net Worth (pure, no database).

Taxable wealth on 31 December: every active account whose account type isn't
exempt (2nd pillar and 3a are), at its latest value recorded on or before that
day. Rates are the ones recorded with each value, so it's an estimate: the tax
return uses the Swiss tax administration's year-end rates.

Pillar 3a: what you paid into 3a accounts in a calendar year against that
year's maximum.
"""

from datetime import date

from app.services.networth_performance import rate_to_chf

DEFAULT_THRESHOLD = 62500.0
DEFAULT_THRESHOLD_LABEL = "Lucerne, single"
DEFAULT_3A_LIMITS = {2026: 7258.0}        # employed with a pension fund (small 3a)


def _r(x: float) -> float:
    return round(float(x), 2) + 0.0


def _day(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def taxable_wealth(valuations: list[dict], year: int, threshold: float = DEFAULT_THRESHOLD,
                   label: str = DEFAULT_THRESHOLD_LABEL) -> dict:
    """valuations: account_id, account_name, institution, currency, tax_exempt, valuation_date,
    current_value_original, exchange_rate_to_chf, current_value_chf (active accounts only)."""
    year_end = date(year, 12, 31)
    latest: dict[int, dict] = {}
    for v in sorted(valuations, key=lambda v: (_day(v["valuation_date"]), v.get("id") or 0)):
        if _day(v["valuation_date"]) <= year_end:
            latest[v["account_id"]] = v
    rows, exempt = [], []
    for v in latest.values():
        if v.get("tax_exempt"):
            exempt.append(v["account_name"])
            continue
        value_chf = float(v["current_value_chf"])
        if abs(value_chf) < 0.005:
            continue
        rate = rate_to_chf(v)
        original = v.get("current_value_original")
        if original is None and rate:
            original = value_chf / rate
        rows.append({
            "account_name": v["account_name"],
            "institution": v.get("institution"),
            "currency": v.get("currency") or "CHF",
            "value_original": _r(original) if original is not None else None,
            "rate_to_chf": round(rate, 6) if rate else None,
            "value_chf": _r(value_chf),
            "as_of": _day(v["valuation_date"]).isoformat(),
        })
    rows.sort(key=lambda r: -r["value_chf"])
    total = sum(r["value_chf"] for r in rows)
    return {
        "year": year,
        "year_end": year_end.isoformat(),
        "accounts": rows,
        "exempt_accounts": sorted(exempt),
        "total_chf": _r(total),
        "threshold_chf": _r(threshold),
        "threshold_label": label,
        "above_threshold_chf": _r(max(0.0, total - threshold)),
    }


def limit_for(year: int, stored: dict[int, float]) -> dict:
    """This year's 3a maximum: the one you set, else the latest earlier one, else the built-in default."""
    if year in stored:
        return {"limit_chf": _r(stored[year]), "source": "set"}
    known = {**DEFAULT_3A_LIMITS, **stored}
    earlier = [y for y in known if y < year]
    if earlier:
        y = max(earlier)
        return {"limit_chf": _r(known[y]), "source": "set" if y in stored else "default", "from_year": y}
    if known:
        y = min(known)
        return {"limit_chf": _r(known[y]), "source": "default", "from_year": y}
    return {"limit_chf": _r(DEFAULT_3A_LIMITS[2026]), "source": "default", "from_year": 2026}


def pillar3a(contributions: list[dict], year: int, limit: dict) -> dict:
    """contributions: contribution_date, amount_chf, account_name (3a accounts only)."""
    own = [c for c in contributions if _day(c["contribution_date"]).year == year]
    paid = sum(float(c["amount_chf"]) for c in own)
    cap = limit["limit_chf"]
    return {
        "year": year,
        **limit,
        "paid_chf": _r(paid),
        "remaining_chf": _r(max(0.0, cap - paid)),
        "over_chf": _r(max(0.0, paid - cap)),
        "used_pct": round(paid / cap * 100, 1) if cap else None,
        "deadline": f"{year}-12-31",
        "payments": [{"date": _day(c["contribution_date"]).isoformat(), "account_name": c.get("account_name"),
                      "amount_chf": _r(c["amount_chf"])} for c in sorted(own, key=lambda c: _day(c["contribution_date"]))],
    }
