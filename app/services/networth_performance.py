"""Money put in vs growth, per net worth account (pure calculations, no database).

"Put in" for an account, at each recorded value:
- positions (quantity and average purchase price): quantity x average price,
  i.e. what was paid for the units held;
- anything else (cash funds, pension plans...): the "money put in so far" the
  user recorded with the value.
Growth is the value minus what was put in. Both are converted to CHF at that
value's own rate, so growth is in the account's currency, without exchange-rate
effects. Realised P&L is what selling has already made, as recorded.
"""

NOT_INVESTED_CATEGORIES = {"cash"}   # plain cash has nothing to grow; no prompt to fill it in


def put_in_original(v: dict) -> float | None:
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


def _r(x: float) -> float:
    return round(float(x), 2) + 0.0


def _row(v: dict) -> dict | None:
    put_in, rate = put_in_original(v), rate_to_chf(v)
    if put_in is None or rate is None:
        return None
    value = float(v["current_value_chf"])
    put_in_chf = put_in * rate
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
    for v in sorted(valuations, key=lambda v: str(v["valuation_date"])):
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


def performance(valuations: list[dict]) -> dict:
    """Latest money put in vs value per account and institution, what's
    missing, and the totals over time."""
    latest = _latest(valuations)
    rows, missing = [], []
    for v in latest.values():
        row = _row(v)
        if row:
            rows.append(row)
        elif (v.get("asset_category") or "").lower() not in NOT_INVESTED_CATEGORIES and float(v["current_value_chf"]) > 0:
            missing.append({"account_id": v["account_id"], "account_name": v["account_name"],
                            "value_chf": _r(v["current_value_chf"])})

    groups = {}
    for row in sorted(rows, key=lambda r: (r["institution"], -r["value_chf"])):
        groups.setdefault(row["institution"], []).append(row)

    # Over time: at each date, every account's latest value with "put in" known so far.
    tracked = [v for v in valuations if _row(v)]
    history = []
    for day in sorted({str(v["valuation_date"])[:10] for v in tracked}):
        on_day = _latest([v for v in tracked if str(v["valuation_date"])[:10] <= day])
        day_rows = [_row(v) for v in on_day.values()]
        history.append({"date": day, **{k: t for k, t in _totals(day_rows).items() if k in ("put_in_chf", "value_chf", "growth_chf")}})

    return {
        "totals": _totals(rows),
        "institutions": [{"institution": name, **_totals(items), "accounts": items} for name, items in groups.items()],
        "missing": sorted(missing, key=lambda m: -m["value_chf"]),
        "history": history,
    }
