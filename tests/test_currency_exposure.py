from app.services.currency_exposure import exposure


def acc(name, currency, value, original=None):
    return {"account_name": name, "currency": currency, "value_chf": value, "current_value_original": original}


def test_groups_by_currency_biggest_first_with_shares():
    r = exposure([acc("UBS", "CHF", 30000), acc("CSPX", "USD", 20000), acc("MEUD", "EUR", 5000),
                  acc("CGD", "EUR", 5000), acc("Empty", "USD", 0)])
    assert [(c["currency"], c["value"], c["share_pct"]) for c in r["currencies"]] == [
        ("CHF", 30000.0, 50.0), ("USD", 20000.0, 33.3), ("EUR", 10000.0, 16.7)]
    assert [a["account_name"] for a in r["currencies"][1]["accounts"]] == ["CSPX"]


def test_foreign_share_and_what_a_ten_percent_move_does():
    r = exposure([acc("UBS", "CHF", 60000), acc("CSPX", "USD", 30000), acc("CGD", "EUR", 10000)])
    assert (r["foreign"], r["foreign_pct"], r["move_10pct"]) == (40000.0, 40.0, 4000.0)
    assert [c["move_10pct"] for c in r["currencies"]] == [0.0, 3000.0, 1000.0]


def test_seen_from_euros():
    # 1 CHF = 1.05 EUR today: everything converts at that rate, like the rest of the page.
    r = exposure([acc("UBS", "CHF", 1000), acc("CGD", "EUR", 2000), acc("CSPX", "USD", 1000)], "EUR", 1.05)
    values = {c["currency"]: (c["value"], c["move_10pct"]) for c in r["currencies"]}
    assert values == {"CHF": (1050.0, 105.0), "EUR": (2100.0, 0.0), "USD": (1050.0, 105.0)}
    assert (r["home"], r["foreign"], r["foreign_pct"]) == ("EUR", 2100.0, 50.0)


def test_no_currency_counts_as_chf_and_nothing_gives_zeros():
    assert exposure([acc("Cash", None, 100)])["currencies"][0]["currency"] == "CHF"
    assert exposure([])["foreign_pct"] == 0.0


def test_look_through_share_counts_as_foreign_via_fund():
    r = exposure([{"account_name": "3a", "currency": "CHF", "value_chf": 1000, "foreign_share_pct": 60},
                  {"account_name": "UBS", "currency": "CHF", "value_chf": 1000}])
    by = {c["currency"]: c for c in r["currencies"]}
    assert by["CHF"]["value"] == 1400.0 and by["Foreign (via fund)"]["value"] == 600.0
    assert by["Foreign (via fund)"]["accounts"] == [{"account_name": "3a (60%)", "value": 600.0}]
    assert (r["foreign"], r["foreign_pct"], r["move_10pct"]) == (600.0, 30.0, 60.0)


def test_no_share_set_keeps_the_account_currency():
    r = exposure([{"account_name": "3a", "currency": "CHF", "value_chf": 1000, "foreign_share_pct": None}])
    assert [c["currency"] for c in r["currencies"]] == ["CHF"]
