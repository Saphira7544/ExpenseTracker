from app.services.swiss_tax import limit_for, pillar3a, taxable_wealth


def val(account_id, day, chf, **kw):
    return {"account_id": account_id, "account_name": kw.pop("name", f"A{account_id}"), "institution": "Bank",
            "currency": kw.pop("currency", "CHF"), "tax_exempt": kw.pop("exempt", False),
            "valuation_date": day, "current_value_chf": chf, **kw}


def test_latest_value_on_or_before_year_end_and_exempt_accounts_left_out():
    r = taxable_wealth([
        val(1, "2026-06-30", 1000), val(1, "2026-12-02", 1200), val(1, "2027-01-15", 9999),   # 2027 value ignored
        val(2, "2026-12-02", 930, currency="EUR", current_value_original=1000, exchange_rate_to_chf=0.93),
        val(3, "2026-12-02", 9257, name="AXA", exempt=True),
        val(4, "2026-12-02", 0),                                                               # empty account
    ], 2026, threshold=2000)
    assert [(a["account_name"], a["value_chf"]) for a in r["accounts"]] == [("A1", 1200.0), ("A2", 930.0)]
    eur = r["accounts"][1]
    assert (eur["value_original"], eur["rate_to_chf"], eur["currency"]) == (1000.0, 0.93, "EUR")
    assert (r["total_chf"], r["above_threshold_chf"], r["exempt_accounts"]) == (2130.0, 130.0, ["AXA"])


def test_below_the_threshold():
    r = taxable_wealth([val(1, "2026-12-02", 50000)], 2026)
    assert (r["threshold_chf"], r["threshold_label"], r["above_threshold_chf"]) == (62500.0, "Lucerne, single", 0.0)


def test_3a_limit_set_carried_forward_or_default():
    assert limit_for(2026, {}) == {"limit_chf": 7258.0, "source": "default", "from_year": 2026}
    assert limit_for(2027, {}) == {"limit_chf": 7258.0, "source": "default", "from_year": 2026}
    assert limit_for(2027, {2027: 7300}) == {"limit_chf": 7300.0, "source": "set"}
    assert limit_for(2028, {2027: 7300})["limit_chf"] == 7300.0


def test_3a_paid_remaining_and_only_that_year():
    r = pillar3a([{"contribution_date": "2026-03-01", "amount_chf": 3000, "account_name": "Finpension"},
                  {"contribution_date": "2026-11-01", "amount_chf": 2000, "account_name": "Finpension"},
                  {"contribution_date": "2025-12-30", "amount_chf": 7000, "account_name": "Finpension"}],
                 2026, {"limit_chf": 7258.0, "source": "default"})
    assert (r["paid_chf"], r["remaining_chf"], r["over_chf"], r["used_pct"], r["deadline"]) == (5000.0, 2258.0, 0.0, 68.9, "2026-12-31")
    assert len(r["payments"]) == 2


def test_3a_over_the_limit():
    r = pillar3a([{"contribution_date": "2026-05-01", "amount_chf": 8000}], 2026, {"limit_chf": 7258.0, "source": "set"})
    assert (r["remaining_chf"], r["over_chf"]) == (0.0, 742.0)
