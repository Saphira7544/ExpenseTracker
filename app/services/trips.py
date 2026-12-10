"""Trips: create them, tag transactions with them, and see what each cost."""

from datetime import date, timedelta

from sqlalchemy import text

from app.db.session import engine
from app.services import trips_core
from app.services.settings import SUPPORTED_DISPLAY_CURRENCIES, get_settings


def _clean(payload: dict) -> dict:
    return {
        "name": payload["name"].strip(),
        "start_date": payload["start_date"],
        "end_date": payload["end_date"],
        "currency": payload.get("currency") if payload.get("currency") in SUPPORTED_DISPLAY_CURRENCIES else "CHF",
        "budget": payload.get("budget") or None,
        "notes": (payload.get("notes") or "").strip() or None,
    }


def create_trip(user_id: int, payload: dict) -> int:
    with engine.connect() as conn:
        trip_id = conn.execute(text("""
            INSERT INTO trips (user_id, name, start_date, end_date, currency, budget, notes)
            VALUES (:user_id, :name, :start_date, :end_date, :currency, :budget, :notes) RETURNING id
        """), {"user_id": user_id, **_clean(payload)}).scalar()
        conn.commit()
    return trip_id


def update_trip(user_id: int, trip_id: int, payload: dict) -> bool:
    with engine.connect() as conn:
        n = conn.execute(text("""
            UPDATE trips SET name = :name, start_date = :start_date, end_date = :end_date,
                             currency = :currency, budget = :budget, notes = :notes
            WHERE id = :id AND user_id = :user_id
        """), {"id": trip_id, "user_id": user_id, **_clean(payload)}).rowcount
        conn.commit()
    return n > 0


def delete_trip(user_id: int, trip_id: int) -> bool:
    """The trip goes; its transactions stay, untagged."""
    with engine.connect() as conn:
        n = conn.execute(text("DELETE FROM trips WHERE id = :id AND user_id = :user_id"),
                         {"id": trip_id, "user_id": user_id}).rowcount
        conn.commit()
    return n > 0


def _trips(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, name, start_date, end_date, currency, budget, notes FROM trips
            WHERE user_id = :user_id ORDER BY start_date DESC, id DESC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def trip_names(user_id: int) -> list[dict]:
    """For pickers and tags: id, name and dates, newest first."""
    return [{"id": t["id"], "name": t["name"], "start_date": t["start_date"].isoformat(),
             "end_date": t["end_date"].isoformat()} for t in _trips(user_id)]


def set_trip(user_id: int, transaction_ids: list[str], trip_id: int | None) -> int | None:
    """Tag transactions with a trip (or untag with None). None if the trip isn't the user's."""
    with engine.connect() as conn:
        if trip_id is not None and not conn.execute(text("SELECT 1 FROM trips WHERE id = :id AND user_id = :user_id"),
                                                    {"id": trip_id, "user_id": user_id}).first():
            return None
        n = conn.execute(text("""
            UPDATE transactions SET trip_id = :trip_id
            WHERE user_id = :user_id AND transactionId = ANY(:ids)
        """), {"trip_id": trip_id, "user_id": user_id, "ids": list(transaction_ids)}).rowcount
        conn.commit()
    return n


def _tagged_lines(user_id: int, currency: str):
    """All tagged lines (splits expanded) in `currency`, with their trip_id."""
    from app.services.analytics import _prepare
    lines, _, _ = _prepare(user_id, currency)
    with engine.connect() as conn:
        tags = dict(conn.execute(text("""
            SELECT transactionId, trip_id FROM transactions WHERE user_id = :user_id AND trip_id IS NOT NULL
        """), {"user_id": user_id}).all())
    if lines.empty:
        return lines.assign(trip_id=None)
    lines = lines.assign(trip_id=lines["transaction_id"].map(tags))
    return lines[lines["trip_id"].notna()]


def list_trips(user_id: int) -> list[dict]:
    trips = _trips(user_id)
    lines = {c: _tagged_lines(user_id, c) for c in {t["currency"] for t in trips}}
    today = date.today()
    result = []
    for t in trips:
        own = lines[t["currency"]]
        own = own[own["trip_id"] == t["id"]] if not own.empty else own
        s = trips_core.summary(own, t["start_date"], t["end_date"], t["budget"])
        result.append({**_out(t), "status": trips_core.status(t["start_date"], t["end_date"], today),
                       **{k: s[k] for k in ("days", "spent", "per_day", "count", "budget_left", "budget_used_pct")}})
    return result


def _out(t: dict) -> dict:
    return {**t, "start_date": t["start_date"].isoformat(), "end_date": t["end_date"].isoformat()}


def trip_detail(user_id: int, trip_id: int) -> dict | None:
    trip = next((t for t in _trips(user_id) if t["id"] == trip_id), None)
    if trip is None:
        return None
    lines = _tagged_lines(user_id, trip["currency"])
    own = lines[lines["trip_id"] == trip_id] if not lines.empty else lines
    with engine.connect() as conn:
        txs = conn.execute(text("""
            SELECT transactionId AS transaction_id, date, description, account, category, amount, currency
            FROM transactions WHERE user_id = :user_id AND trip_id = :trip_id ORDER BY date, transactionId
        """), {"user_id": user_id, "trip_id": trip_id}).mappings().all()
    converted = own.groupby("transaction_id")["value"].sum().to_dict() if not own.empty else {}
    counted = set(own.loc[own["kind"] == "spending", "transaction_id"]) if not own.empty else set()
    return {
        **_out(trip),
        "status": trips_core.status(trip["start_date"], trip["end_date"], date.today()),
        **trips_core.summary(own, trip["start_date"], trip["end_date"], trip["budget"]),
        "transactions": [{**dict(t), "date": t["date"].isoformat(),
                          "value": round(float(converted.get(t["transaction_id"], 0)), 2),
                          "counted": t["transaction_id"] in counted} for t in txs],
    }


def candidates(user_id: int, trip_id: int, date_from: str | None, date_to: str | None, search: str | None) -> list[dict] | None:
    """Money out not yet on any trip, in the given dates (default: the trip's, plus a week
    after for late card bills), leaving out income, investment and ignored categories."""
    trip = next((t for t in _trips(user_id) if t["id"] == trip_id), None)
    if trip is None:
        return None
    s = get_settings(user_id)
    skip = list(s["income_categories"]) + list(s["investment_categories"]) + list(s["ignored_categories"])
    params = {"user_id": user_id, "skip": skip,
              "date_from": date_from or trip["start_date"].isoformat(),
              "date_to": date_to or (trip["end_date"] + timedelta(days=7)).isoformat()}
    where = ""
    if search:
        where = " AND description ILIKE :search"
        params["search"] = f"%{search}%"
    with engine.connect() as conn:
        rows = conn.execute(text(f"""
            SELECT transactionId AS transaction_id, date, description, account, category, amount, currency
            FROM transactions
            WHERE user_id = :user_id AND trip_id IS NULL AND amount < 0
              AND date BETWEEN :date_from AND :date_to
              AND (category IS NULL OR NOT (category = ANY(:skip))){where}
            ORDER BY date, transactionId
            LIMIT 500
        """), params).mappings().all()
    return [{**dict(r), "date": r["date"].isoformat()} for r in rows]
