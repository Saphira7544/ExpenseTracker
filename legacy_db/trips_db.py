from sqlalchemy import text
from legacy_db.db import get_engine


def create_trips_table():
    with get_engine().connect() as conn:
        # A trip: its dates, and optionally a budget in the trip's currency (CHF or EUR).
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS trips (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                currency TEXT NOT NULL DEFAULT 'CHF',
                budget FLOAT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT NOW(),
                CHECK (end_date >= start_date)
            )
        """))
        # Which trip a transaction belongs to (a split transaction's parts all go with it).
        # Deleting a trip just untags its transactions.
        conn.execute(text("""
            ALTER TABLE transactions
            ADD COLUMN IF NOT EXISTS trip_id INTEGER REFERENCES trips(id) ON DELETE SET NULL
        """))
        conn.execute(text("CREATE INDEX IF NOT EXISTS transactions_trip_idx ON transactions (trip_id) WHERE trip_id IS NOT NULL"))
        conn.commit()
