from datetime import date

import pandas as pd

from app.services.trips_core import status, summary


def lines(*rows):
    return pd.DataFrame(rows, columns=["transaction_id", "paid_on", "category", "kind", "value"])


START, END = date(2027, 4, 1), date(2027, 4, 10)


def test_spending_by_category_and_per_day():
    r = summary(lines(("a", "2027-04-02", "Restaurants", "spending", -300.0),
                      ("b", "2027-04-03", "Travel", "spending", -600.0),
                      ("c", "2027-04-05", "Restaurants", "spending", -100.0)), START, END)
    assert (r["spent"], r["days"], r["per_day"], r["count"]) == (1000.0, 10, 100.0, 3)
    assert r["by_category"] == [{"category": "Travel", "spent": 600.0, "share_pct": 60.0},
                                {"category": "Restaurants", "spent": 400.0, "share_pct": 40.0}]


def test_booked_before_the_trip_is_shown_apart_and_refunds_lower_the_total():
    r = summary(lines(("flight", "2027-01-15", "Travel", "spending", -900.0),
                      ("hotel", "2027-04-02", "Travel", "spending", -500.0),
                      ("refund", "2027-04-20", "Travel", "spending", 100.0)), START, END)
    assert (r["spent"], r["paid_before"], r["paid_during"]) == (1300.0, 900.0, 400.0)


def test_only_spending_counts_and_a_split_counts_once():
    r = summary(lines(("x", "2027-04-02", "Restaurants", "spending", -60.0),
                      ("x", "2027-04-02", "Internal", "ignored", -40.0),
                      ("y", "2027-04-03", "Salary", "income", 5000.0)), START, END)
    assert (r["spent"], r["count"]) == (60.0, 2)


def test_budget():
    r = summary(lines(("a", "2027-04-02", "Travel", "spending", -1500.0)), START, END, budget=2000)
    assert (r["budget_left"], r["budget_used_pct"]) == (500.0, 75.0)


def test_nothing_tagged_yet():
    r = summary(lines(), START, END, budget=None)
    assert (r["spent"], r["by_category"], r["budget_left"]) == (0.0, [], None)


def test_status():
    assert [status(START, END, d) for d in (date(2027, 3, 1), date(2027, 4, 5), date(2027, 5, 1))] == ["upcoming", "now", "past"]
