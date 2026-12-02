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
