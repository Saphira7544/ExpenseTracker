from app.services.emergency_fund import counts_as_cash, emergency_fund


def acc(name, value, category="Cash", liquidity="Liquid"):
    return {"account_name": name, "value_chf": value, "asset_category": category, "liquidity_status": liquidity, "as_of": "2026-12-02"}


def test_only_liquid_cash_and_savings_count_not_investments_or_pensions():
    assert counts_as_cash(acc("UBS", 1))
    assert counts_as_cash(acc("Savings", 1, category="Savings"))
    assert not counts_as_cash(acc("CSPX", 1, category="ETF - Equity"))
    assert not counts_as_cash(acc("AXA", 1, category="Retirement - 2nd Pillar", liquidity="Illiquid"))
    assert not counts_as_cash(acc("No status", 1, liquidity=None))


def test_months_covered_and_what_is_beyond_six_months():
    r = emergency_fund([acc("UBS", 20000), acc("Savings", 10000, category="Savings"), acc("ETF", 50000, category="ETF")], 3750)
    assert (r["cash_chf"], r["months"], r["status"]) == (30000.0, 8.0, "comfortable")
    assert r["above_target_chf"] == 7500.0 and r["short_of_minimum_chf"] == 0.0
    assert [a["account_name"] for a in r["accounts"]] == ["UBS", "Savings"]


def test_below_three_months_says_what_is_missing():
    r = emergency_fund([acc("UBS", 5000)], 2500)
    assert (r["months"], r["status"], r["short_of_minimum_chf"]) == (2.0, "low", 2500.0)


def test_between_three_and_six_is_ok():
    assert emergency_fund([acc("UBS", 10000)], 2500)["status"] == "ok"


def test_no_spending_yet_gives_no_months():
    r = emergency_fund([acc("UBS", 5000)], None)
    assert r["months"] is None and r["status"] is None
