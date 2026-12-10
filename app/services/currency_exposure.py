"""Currency exposure: how much of your net worth is held in each currency (pure, no database).

Each account counts in its own currency (an ETF in the currency it's traded in),
at its latest value. Seen from a home currency (CHF by default, or EUR): amounts
are converted from CHF at one rate (so they match the rest of the page), and
everything held in another currency moves with exchange rates. `move_10pct` is what a 10% change against the home currency would add or
take away.

Look-through: an account can say what share of its value is really invested in
foreign currencies (`foreign_share_pct`, e.g. a CHF pension fund holding world
equities). That share counts as "Foreign (via fund)" instead of the account's
currency; without it nothing changes.
"""

VIA_FUND = "Foreign (via fund)"


def exposure(accounts: list[dict], home: str = "CHF", rate_from_chf: float = 1.0) -> dict:
    """accounts: account_name, currency, value_chf (latest), foreign_share_pct (optional).
    rate_from_chf: units of the home currency per CHF."""
    home = home.upper()
    groups: dict[str, list[dict]] = {}
    for a in accounts:
        if not a.get("value_chf"):
            continue
        value = float(a["value_chf"]) * rate_from_chf
        share = a.get("foreign_share_pct")
        share = min(max(float(share), 0.0), 100.0) / 100 if share is not None else 0.0
        if share:
            groups.setdefault(VIA_FUND, []).append({**a, "value": value * share,
                                                    "account_name": f"{a['account_name']} ({share * 100:g}%)"})
        if share < 1:
            groups.setdefault((a.get("currency") or "CHF").upper(), []).append({**a, "value": value * (1 - share)})
    total = sum(a["value"] for items in groups.values() for a in items)
    currencies = []
    for code, items in groups.items():
        value = sum(a["value"] for a in items)
        currencies.append({
            "currency": code,
            "value": round(value, 2),
            "share_pct": round(value / total * 100, 1) if total else 0.0,
            "move_10pct": 0.0 if code == home else round(value * 0.10, 2),
            "accounts": [{"account_name": a["account_name"], "value": round(a["value"], 2)}
                         for a in sorted(items, key=lambda a: -a["value"])],
        })
    currencies.sort(key=lambda c: -c["value"])
    foreign = sum(c["value"] for c in currencies if c["currency"] != home)
    return {
        "home": home,
        "rate_from_chf": rate_from_chf,
        "total": round(total, 2),
        "currencies": currencies,
        "foreign": round(foreign, 2),
        "foreign_pct": round(foreign / total * 100, 1) if total else 0.0,
        "move_10pct": round(foreign * 0.10, 2),
    }
