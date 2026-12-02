from app.services.transactions import _filter_clause


def test_uncategorized_finds_transactions_with_no_category():
    where, params = _filter_clause(7, category="Uncategorized")
    assert "category IS NULL OR category = ''" in where
    assert "category" not in params


def test_a_normal_category_is_matched_by_name():
    where, params = _filter_clause(7, category="Groceries")
    assert "category = :category" in where and params["category"] == "Groceries"


def test_no_category_filter_means_everything():
    where, params = _filter_clause(7)
    assert "category" not in where and params == {"user_id": 7}


def test_a_category_also_finds_splits_with_a_part_in_it():
    where, params = _filter_clause(7, category="Rents")
    assert "category = :category OR (category = 'Split'" in where
    assert "s.category = :category" in where and params["category"] == "Rents"


def test_search_also_looks_in_split_part_notes():
    where, params = _filter_clause(7, search="renda")
    assert "description ILIKE :search OR (category = 'Split'" in where
    assert "s.note ILIKE :search" in where and params["search"] == "%renda%"


def test_uncategorized_does_not_look_inside_splits():
    where, _ = _filter_clause(7, category="Uncategorized")
    assert "transaction_splits" not in where
