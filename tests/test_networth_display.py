from app.services.networth_display import convert_bundle

RATES = {None: 1.10, "2026-01-01": 1.00, "2026-06-01": 1.05}


def rate(day):
    return RATES[day]


def bundle():
    account = {"account_id": 1, "as_of": "2026-06-01", "put_in_chf": 100.0, "value_chf": 120.0,
               "growth_chf": 20.0, "growth_pct": 20.0, "realised_chf": 0.0}
    return {
        "networth_trend": [{"snapshot_date": "2026-01-01", "total_liquid_chf": 600, "total_illiquid_chf": 400, "total_networth_chf": 1000}],
        "investment_trend": [{"date": "2026-06-01", "total_chf": 120}],
        "asset_allocation": [{"asset_category": "ETF", "total_chf": 120}],
        "liquidity_split": [], "institution_allocation": [{"institution": "IBKR", "total_chf": 120}],
        "performance": {"totals": {"put_in_chf": 100.0, "value_chf": 120.0, "growth_chf": 20.0, "growth_pct": 20.0, "realised_chf": 0.0},
                        "institutions": [{"institution": "IBKR", "put_in_chf": 100.0, "value_chf": 120.0, "growth_chf": 20.0,
                                          "growth_pct": 20.0, "realised_chf": 0.0, "accounts": [account]}],
                        "missing": [{"account_id": 2, "value_chf": 50.0}],
                        "history": [{"date": "2026-01-01", "put_in_chf": 100.0, "value_chf": 100.0, "growth_chf": 0.0}]},
    }


def test_each_amount_converts_at_its_own_dates_rate():
    b = convert_bundle(bundle(), rate)
    assert b["networth_trend"][0]["total_networth_chf"] == 1000.0           # 1 Jan at 1.00
    assert b["investment_trend"][0]["total_chf"] == 126.0                   # 1 Jun at 1.05
    assert b["asset_allocation"][0]["total_chf"] == 132.0                   # latest at today's 1.10
    [account] = b["performance"]["institutions"][0]["accounts"]
    assert (account["put_in_chf"], account["value_chf"], account["growth_chf"]) == (105.0, 126.0, 21.0)
    assert b["performance"]["missing"][0]["value_chf"] == 55.0


def test_percentages_stay_and_totals_add_up_from_the_rows():
    b = convert_bundle(bundle(), rate)
    p = b["performance"]
    assert p["institutions"][0]["growth_pct"] == 20.0 and p["totals"]["growth_pct"] == 20.0
    assert p["totals"]["value_chf"] == p["institutions"][0]["value_chf"] == 126.0
