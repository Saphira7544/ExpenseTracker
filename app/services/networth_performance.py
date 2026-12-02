"""Money put in vs growth, per net worth account (pure calculations, no database).

"Put in" for an account, at each recorded value, from the first that applies:
- positions (quantity and average purchase price): quantity x average price,
  i.e. what was paid for the units held;
- "interest earned so far" (pensions, where contributions come in every month
  but interest only once a year): put in = value - interest;
- "money put in so far" (cash funds, pension plans you pay into yourself).
A value that has neither of the last two uses the account's latest earlier one,
so they only need entering when they change.

Growth is the value minus what was put in. Both are converted to CHF at that
value's own rate, so growth is in the account's currency, without exchange-rate
effects. Realised P&L is what selling has already made, as recorded.

"Per year" is the annualised return (money-weighted, like a bank's effective
rate) from dated contributions: each one counts for as long as it has been in.
Contributions belong to an account (in its currency) or to a whole institution
(in CHF, e.g. deposits into a broker that spreads them over several ETFs; then
the institution's total value, cash included, is what they became). With less
than a year of history the rate isn't annualised (a few weeks' move would be
blown up), so it is left out.
"""

from datetime import date

NOT_INVESTED_CATEGORIES = {"cash"}   # plain cash has nothing to grow; no prompt to fill it in


def put_in_original(v: dict) -> float | None:
    """Only for positions or a typed amount; see _row for interest."""
    if v.get("quantity") is not None and v.get("avg_purchase_price") is not None:
        return float(v["quantity"]) * float(v["avg_purchase_price"])
    if v.get("invested_original") is not None:
        return float(v["invested_original"])
    return None


def rate_to_chf(v: dict) -> float | None:
    if v.get("exchange_rate_to_chf"):
        return float(v["exchange_rate_to_chf"])
    if v.get("current_value_original"):
        return float(v["current_value_chf"]) / float(v["current_value_original"])
    if (v.get("currency") or "").upper() == "CHF":
        return 1.0
    return None


def _day(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def xirr(flows: list[tuple]) -> float | None:
    """Yearly rate r with sum(amount / (1 + r) ** years) == 0, for (date, amount)
    flows: money paid in negative, what it's worth now positive."""
    flows = [(_day(d), float(a)) for d, a in flows if a]
    if not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        return None
    start = min(d for d, _ in flows)

    def npv(rate):
        return sum(a / (1 + rate) ** ((d - start).days / 365.0) for d, a in flows)

    lo, hi = -0.9999, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def yearly_return(paid_in: list[tuple], value: float, as_of) -> dict:
    """paid_in: (date, amount) with amounts put in positive, taken out negative."""
    if not paid_in:
        return {}
    since = min(_day(d) for d, _ in paid_in)
    years = (_day(as_of) - since).days / 365.0
    info = {"yearly_since": since.isoformat(), "yearly_years": round(years, 1)}
    if years < 1:
        return {**info, "yearly_pct": None, "yearly_short": True}
    rate = xirr([(d, -float(a)) for d, a in paid_in] + [(as_of, value)])
    return {**info, "yearly_pct": round(rate * 100, 2) if rate is not None else None, "yearly_short": False}


def _r(x: float) -> float:
    return round(float(x), 2) + 0.0


def _by_date(valuations: list[dict]) -> list[dict]:
    return sorted(valuations, key=lambda v: str(v["valuation_date"]))


def carry_forward(valuations: list[dict]) -> list[dict]:
    """Each value with the account's latest earlier "money put in" or "interest
    earned" filled in where it has neither (positions don't need them)."""
    known: dict[int, dict] = {}
    result = []
    for v in _by_date(valuations):
        has_holdings = v.get("quantity") is not None and v.get("avg_purchase_price") is not None
        own = {k: v.get(k) for k in ("invested_original", "interest_original") if v.get(k) is not None}
        if own:
            known[v["account_id"]] = own
        elif not has_holdings and v["account_id"] in known:
            v = {**v, **known[v["account_id"]]}
        result.append(v)
    return result


def _row(v: dict) -> dict | None:
    rate = rate_to_chf(v)
    if rate is None:
        return None
    value = float(v["current_value_chf"])
    put_in = put_in_original(v)
    has_holdings = v.get("quantity") is not None and v.get("avg_purchase_price") is not None
    if not has_holdings and v.get("interest_original") is not None:
        put_in_chf = value - float(v["interest_original"]) * rate
    elif put_in is not None:
        put_in_chf = put_in * rate
    else:
        return None
    growth = value - put_in_chf
    realised = float(v.get("realized_pnl") or 0) * rate
    return {
        "account_id": v["account_id"],
        "account_name": v["account_name"],
        "institution": v.get("institution") or "No institution",
        "currency": v.get("currency"),
        "as_of": str(v["valuation_date"])[:10],
        "put_in_chf": _r(put_in_chf),
        "value_chf": _r(value),
        "growth_chf": _r(growth),
        "growth_pct": round(growth / put_in_chf * 100, 2) if put_in_chf else None,
        "realised_chf": _r(realised),
    }


def _latest(valuations: list[dict]) -> dict[int, dict]:
    latest = {}
    for v in _by_date(valuations):
        latest[v["account_id"]] = v
    return latest


def _totals(rows: list[dict]) -> dict:
    put_in = sum(r["put_in_chf"] for r in rows)
    growth = sum(r["growth_chf"] for r in rows)
    return {
        "put_in_chf": _r(put_in),
        "value_chf": _r(sum(r["value_chf"] for r in rows)),
        "growth_chf": _r(growth),
        "growth_pct": round(growth / put_in * 100, 2) if put_in else None,
        "realised_chf": _r(sum(r["realised_chf"] for r in rows)),
    }


def _with_contributions(valuations: list[dict], contributions: list[dict]) -> list[dict]:
    """Accounts with dated contributions and nothing else to go on: put in =
    the contributions up to each value's date."""
    by_account: dict[int, list[dict]] = {}
    for c in contributions:
        if c.get("account_id") is not None:
            by_account.setdefault(c["account_id"], []).append(c)
    result = []
    for v in valuations:
        own = by_account.get(v["account_id"])
        if own and put_in_original(v) is None and v.get("interest_original") is None:
            day = _day(v["valuation_date"])
            v = {**v, "invested_original": sum(float(c["amount"]) for c in own if _day(c["contribution_date"]) <= day)}
        result.append(v)
    return result


def _add_yearly(rows: list[dict], institutions: list[dict], latest: dict[int, dict], contributions: list[dict]) -> None:
    for item in rows + institutions:
        item.update({"yearly_pct": None, "yearly_since": None, "yearly_years": None, "yearly_short": False})
    per_account: dict[int, list[dict]] = {}
    per_institution: dict[str, list[dict]] = {}
    for c in contributions:
        if c.get("account_id") is not None:
            per_account.setdefault(c["account_id"], []).append(c)
        elif c.get("institution"):
            per_institution.setdefault(c["institution"], []).append(c)

    for row in rows:
        own = per_account.get(row["account_id"])
        if own:
            v = latest[row["account_id"]]
            value_original = float(v["current_value_chf"]) / rate_to_chf(v)
            row.update(yearly_return([(c["contribution_date"], c["amount"]) for c in own], value_original, row["as_of"]))

    for group in institutions:
        name = group["institution"]
        as_of = max(r["as_of"] for r in group["accounts"])
        if name in per_institution:
            # Deposits into the institution as a whole: compare with everything held there, cash too.
            value = sum(float(v["current_value_chf"]) for v in latest.values()
                        if (v.get("institution") or "No institution") == name)
            group.update(yearly_return([(c["contribution_date"], c["amount_chf"]) for c in per_institution[name]], value, as_of))
        elif all(r["account_id"] in per_account for r in group["accounts"]):
            # Every account has its own: combine them in CHF at each account's latest rate.
            flows = [(c["contribution_date"], float(c["amount"]) * rate_to_chf(latest[r["account_id"]]))
                     for r in group["accounts"] for c in per_account[r["account_id"]]]
            group.update(yearly_return(flows, group["value_chf"], as_of))


def performance(valuations: list[dict], contributions: list[dict] | None = None) -> dict:
    """Latest money put in vs value per account and institution, what's
    missing, the yearly return where contributions are dated, and the totals over time."""
    contributions = contributions or []
    valuations = carry_forward(_with_contributions(valuations, contributions))
    latest = _latest(valuations)
    rows, missing = [], []
    for v in latest.values():
        row = _row(v)
        if row:
            rows.append(row)
        elif (v.get("asset_category") or "").lower() not in NOT_INVESTED_CATEGORIES and float(v["current_value_chf"]) > 0:
            missing.append({"account_id": v["account_id"], "account_name": v["account_name"],
                            "value_chf": _r(v["current_value_chf"])})

    # Best return first (growth in %, not CHF: a bigger amount put in isn't a better
    # investment): institutions by their overall %, accounts within each by their own.
    def by_return(item):
        return -(item["growth_pct"] if item["growth_pct"] is not None else float("-inf"))

    groups = {}
    for row in sorted(rows, key=by_return):
        groups.setdefault(row["institution"], []).append(row)
    institutions = sorted(({"institution": name, **_totals(items), "accounts": items} for name, items in groups.items()),
                          key=by_return)
    _add_yearly(rows, institutions, latest, contributions)

    # Over time: at each date, every account's latest value with "put in" known so far.
    tracked = [v for v in valuations if _row(v)]
    history = []
    for day in sorted({str(v["valuation_date"])[:10] for v in tracked}):
        on_day = _latest([v for v in tracked if str(v["valuation_date"])[:10] <= day])
        day_rows = [_row(v) for v in on_day.values()]
        history.append({"date": day, **{k: t for k, t in _totals(day_rows).items() if k in ("put_in_chf", "value_chf", "growth_chf")}})

    return {
        "totals": _totals(rows),
        "institutions": institutions,
        "missing": sorted(missing, key=lambda m: -m["value_chf"]),
        "history": history,
    }
