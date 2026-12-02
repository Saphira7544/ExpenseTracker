from app.services.networth_performance import performance, put_in_original


def val(account_id, day, value_chf, **kw):
    return {"account_id": account_id, "account_name": kw.pop("name", f"A{account_id}"),
            "institution": kw.pop("institution", "Bank"), "asset_category": kw.pop("category", "ETF"),
            "currency": kw.pop("currency", "CHF"), "valuation_date": day, "current_value_chf": value_chf, **kw}


ETF = dict(quantity=10, avg_purchase_price=100, current_value_original=1200, exchange_rate_to_chf=0.9)


def test_positions_use_quantity_times_average_price_in_chf():
    perf = performance([val(1, "2026-12-02", 1080, currency="EUR", **ETF)])
    [row] = perf["institutions"][0]["accounts"]
    assert (row["put_in_chf"], row["value_chf"], row["growth_chf"], row["growth_pct"]) == (900.0, 1080.0, 180.0, 20.0)


def test_other_accounts_use_the_money_put_in_so_far():
    perf = performance([val(2, "2026-12-02", 10334.01, currency="EUR", category="Savings",
                            current_value_original=10993.63, exchange_rate_to_chf=0.94, invested_original=10000)])
    t = perf["totals"]
    assert t["put_in_chf"] == 9400.0 and t["growth_chf"] == 934.01
    assert perf["missing"] == []


def test_accounts_without_it_are_listed_as_missing_but_cash_is_not():
    perf = performance([val(3, "2026-12-02", 2250.52, category="PPR"), val(4, "2026-12-02", 500, category="Cash")])
    assert [m["account_id"] for m in perf["missing"]] == [3]
    assert perf["institutions"] == []


def test_only_the_latest_value_counts_and_realised_pnl_is_added():
    perf = performance([
        val(1, "2026-09-09", 950, **{**ETF, "current_value_original": 1055.56}),
        val(1, "2026-12-02", 1080, realized_pnl=50, **ETF),
    ])
    [row] = perf["institutions"][0]["accounts"]
    assert row["as_of"] == "2026-12-02" and row["realised_chf"] == 45.0


def test_history_carries_each_account_forward():
    perf = performance([
        val(1, "2026-09-09", 1000, quantity=10, avg_purchase_price=90, current_value_original=1000),
        val(2, "2026-10-01", 600, invested_original=500, current_value_original=600),
        val(1, "2026-12-02", 1200, quantity=10, avg_purchase_price=90, current_value_original=1200),
    ])
    assert perf["history"] == [
        {"date": "2026-09-09", "put_in_chf": 900.0, "value_chf": 1000.0, "growth_chf": 100.0},
        {"date": "2026-10-01", "put_in_chf": 1400.0, "value_chf": 1600.0, "growth_chf": 200.0},
        {"date": "2026-12-02", "put_in_chf": 1400.0, "value_chf": 1800.0, "growth_chf": 400.0},
    ]


def test_institutions_are_subtotalled():
    perf = performance([
        val(1, "2026-12-02", 1080, institution="IBKR", currency="EUR", **ETF),
        val(2, "2026-12-02", 300, institution="IBKR", quantity=2, avg_purchase_price=100, current_value_original=300),
    ])
    [g] = perf["institutions"]
    assert (g["institution"], g["put_in_chf"], g["value_chf"], g["growth_chf"]) == ("IBKR", 1100.0, 1380.0, 280.0)


def test_put_in_prefers_the_holdings_over_a_typed_amount():
    assert put_in_original({"quantity": 2, "avg_purchase_price": 5, "invested_original": 99}) == 10.0


def test_pensions_use_value_minus_interest_earned():
    perf = performance([val(5, "2026-12-02", 9257, category="Retirement", interest_original=58.90)])
    [row] = perf["institutions"][0]["accounts"]
    assert (row["put_in_chf"], row["growth_chf"]) == (9198.1, 58.9)


def test_interest_and_put_in_carry_over_to_later_values():
    perf = performance([
        val(5, "2026-07-13", 7590, interest_original=58.90),
        val(5, "2026-12-02", 9257),
        val(6, "2026-07-13", 1000, invested_original=900),
        val(6, "2026-12-02", 1100),
    ])
    rows = {r["account_id"]: r for g in perf["institutions"] for r in g["accounts"]}
    assert (rows[5]["as_of"], rows[5]["put_in_chf"], rows[5]["growth_chf"]) == ("2026-12-02", 9198.1, 58.9)
    assert (rows[6]["put_in_chf"], rows[6]["growth_chf"]) == (900.0, 200.0)
    assert perf["missing"] == []


def test_a_newer_entry_replaces_the_carried_one():
    perf = performance([
        val(5, "2026-07-13", 7590, interest_original=58.90),
        val(5, "2027-01-15", 10000, interest_original=180.0),
    ])
    assert perf["totals"]["growth_chf"] == 180.0


def test_positions_ignore_interest_and_dont_need_carrying():
    perf = performance([val(1, "2026-12-02", 1080, interest_original=999, currency="EUR", **ETF)])
    assert perf["totals"]["growth_chf"] == 180.0


def test_best_return_first_not_biggest_amount():
    perf = performance([
        val(1, "2026-12-02", 12000, institution="Big", invested_original=10000),   # +2,000 but +20%
        val(2, "2026-12-02", 1300, institution="Small", invested_original=1000),   # +300 and +30%
        val(3, "2026-12-02", 110, institution="Small", invested_original=100),     # +10%
        val(4, "2026-12-02", 1500, institution="Big", invested_original=1000),     # +50%
    ])
    # Small: 310 on 1,100 = 28.2% beats Big: 2,500 on 11,000 = 22.7%, though Big grew more CHF
    assert [g["institution"] for g in perf["institutions"]] == ["Small", "Big"]
    assert [[a["account_id"] for a in g["accounts"]] for g in perf["institutions"]] == [[2, 3], [4, 1]]


# ---------- yearly return from dated contributions ----------

from app.services.networth_performance import xirr, yearly_return


def test_xirr_of_one_payment_is_the_plain_yearly_rate():
    assert round(xirr([("2024-12-02", -1000), ("2026-12-02", 1210)]) * 100, 2) == 10.0


def test_later_money_counts_for_less_time():
    # 1,000 two years ago and 1,000 one year ago, worth 2,310 now: 10% a year
    r = yearly_return([("2024-12-02", 1000), ("2025-12-02", 1000)], 2310, "2026-12-02")
    assert (r["yearly_pct"], r["yearly_since"], r["yearly_short"]) == (10.0, "2024-12-02", False)


def test_under_a_year_is_not_annualised():
    r = yearly_return([("2026-06-01", 1000)], 1100, "2026-12-02")
    assert r["yearly_pct"] is None and r["yearly_short"]


def test_account_contributions_give_a_yearly_return_in_its_currency():
    perf = performance(
        [val(14, "2026-12-02", 1100 * 0.9, currency="EUR", current_value_original=1100, exchange_rate_to_chf=0.9)],
        [{"account_id": 14, "contribution_date": "2025-12-02", "amount": 1000}])
    [g] = perf["institutions"]
    [row] = g["accounts"]
    assert row["put_in_chf"] == 900.0              # from the contributions, nothing else entered
    assert row["yearly_pct"] == 10.0 and g["yearly_pct"] == 10.0


def test_institution_deposits_compare_with_everything_held_there():
    perf = performance(
        [val(1, "2026-12-02", 1000, institution="IBKR", quantity=10, avg_purchase_price=90, current_value_original=1000),
         val(6, "2026-12-02", 100, institution="IBKR", category="Cash", current_value_original=100)],
        [{"account_id": None, "institution": "IBKR", "contribution_date": "2025-12-02", "amount_chf": 1000}])
    [g] = perf["institutions"]
    assert g["yearly_pct"] == 10.0
    assert g["accounts"][0]["yearly_pct"] is None
