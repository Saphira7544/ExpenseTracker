"""Net Worth Analytics in another display currency (pure, no I/O).

Everything is stored in CHF. To show it in, say, euros, each amount is converted
at the ECB rate of its own date: a snapshot at the snapshot's date, a recorded
value at its valuation date, and the latest allocation at today's rate. Shares
and growth percentages don't change, since put in and value convert alike.

Keys keep their `_chf` names (they now hold the display currency's amount);
the response's `currency` says which it is.
"""

from typing import Callable

Rate = Callable[[str | None], float]      # date ('YYYY-MM-DD', None = today) -> display units per CHF


def _scale(row: dict, keys, factor: float) -> dict:
    return {**row, **{k: round(float(row[k]) * factor, 2) for k in keys if row.get(k) is not None}}


def convert_bundle(bundle: dict, rate: Rate) -> dict:
    """bundle: get_networth_analytics_bundle's CHF sections (not the emergency fund or
    currency exposure, which are built in the display currency directly)."""
    today = rate(None)
    perf = bundle["performance"]
    row_keys = ("put_in_chf", "value_chf", "growth_chf", "realised_chf")

    def institution(g):
        accounts = [_scale(a, row_keys, rate(a["as_of"])) for a in g["accounts"]]
        totals = {k: round(sum(a[k] for a in accounts), 2) for k in row_keys}
        return {**g, **totals, "accounts": accounts}

    institutions = [institution(g) for g in perf["institutions"]]
    totals = {k: round(sum(g[k] for g in institutions), 2) for k in row_keys}
    return {
        **bundle,
        "networth_trend": [_scale(r, ("total_liquid_chf", "total_illiquid_chf", "total_networth_chf"), rate(str(r["snapshot_date"])[:10]))
                           for r in bundle["networth_trend"]],
        "investment_trend": [_scale(r, ("total_chf",), rate(r["date"])) for r in bundle["investment_trend"]],
        "asset_allocation": [_scale(r, ("total_chf",), today) for r in bundle["asset_allocation"]],
        "liquidity_split": [_scale(r, ("total_chf",), today) for r in bundle["liquidity_split"]],
        "institution_allocation": [_scale(r, ("total_chf",), today) for r in bundle["institution_allocation"]],
        "performance": {
            **perf,
            "totals": {**perf["totals"], **totals},
            "institutions": institutions,
            "missing": [_scale(m, ("value_chf",), today) for m in perf["missing"]],
            "history": [_scale(h, ("put_in_chf", "value_chf", "growth_chf"), rate(h["date"])) for h in perf["history"]],
        },
    }
