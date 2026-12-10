from sqlalchemy import text
from legacy_db.db import get_engine

def create_networth_tables():
    with get_engine().connect() as conn:
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_institutions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, name)
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_asset_categories (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, name)
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_account_types (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, name)
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_currencies (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            code TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, code)
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_liquidity_statuses (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, name)
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_accounts (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            account_name TEXT NOT NULL,
            institution_id INTEGER REFERENCES networth_institutions(id),
            asset_category_id INTEGER REFERENCES networth_asset_categories(id),
            account_type_id INTEGER REFERENCES networth_account_types(id),
            currency_id INTEGER REFERENCES networth_currencies(id),
            liquidity_status_id INTEGER REFERENCES networth_liquidity_statuses(id),
            ticker_symbol TEXT,
            is_active BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_valuations (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            account_id INTEGER NOT NULL REFERENCES networth_accounts(id) ON DELETE CASCADE,
            valuation_date DATE NOT NULL,
            quantity FLOAT,
            avg_purchase_price FLOAT,
            current_price FLOAT,
            current_value_original FLOAT,
            exchange_rate_to_chf FLOAT,
            current_value_chf FLOAT NOT NULL,
            source TEXT DEFAULT 'manual',
            note TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        )
        """))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_snapshots (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            snapshot_date DATE NOT NULL,
            total_liquid_chf FLOAT NOT NULL,
            total_illiquid_chf FLOAT NOT NULL,
            total_networth_chf FLOAT NOT NULL,
            mom_change_chf FLOAT,
            mom_change_pct FLOAT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT NOW(),
            UNIQUE (user_id, snapshot_date)
        )
        """))

        conn.execute(text("""
            ALTER TABLE networth_valuations
            ADD COLUMN IF NOT EXISTS realized_pnl FLOAT DEFAULT 0
        """))
        # Money put in so far (account currency), for accounts without units and an
        # average price (cash funds, pension plans): what the value is compared with.
        conn.execute(text("""
            ALTER TABLE networth_valuations
            ADD COLUMN IF NOT EXISTS invested_original FLOAT
        """))
        # Interest earned so far (account currency), for pensions: contributions come in
        # every month, interest once a year, so put in = value - interest.
        conn.execute(text("""
            ALTER TABLE networth_valuations
            ADD COLUMN IF NOT EXISTS interest_original FLOAT
        """))

        # Dated money put in (positive) or taken out (negative), for the yearly return.
        # Either one account's (in its currency) or a whole institution's (e.g. broker
        # deposits spread over several ETFs). transaction_id: imported from that bank line.
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_contributions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            account_id INTEGER REFERENCES networth_accounts(id) ON DELETE CASCADE,
            institution_id INTEGER REFERENCES networth_institutions(id) ON DELETE CASCADE,
            contribution_date DATE NOT NULL,
            amount FLOAT NOT NULL,
            currency TEXT NOT NULL,
            transaction_id TEXT,
            note TEXT,
            created_at TIMESTAMP DEFAULT NOW(),
            CHECK ((account_id IS NULL) <> (institution_id IS NULL)),
            UNIQUE (user_id, transaction_id)
        )
        """))

        # Swiss wealth tax: account types whose money isn't taxable wealth (2nd pillar, 3a).
        conn.execute(text("""
            ALTER TABLE networth_account_types
            ADD COLUMN IF NOT EXISTS tax_exempt BOOLEAN NOT NULL DEFAULT FALSE
        """))
        # Look-through currency exposure: the share (%) of an account's value that is
        # really in foreign currencies (e.g. a CHF 3a fund holding world equities). NULL = none.
        conn.execute(text("""
            ALTER TABLE networth_accounts
            ADD COLUMN IF NOT EXISTS foreign_share_pct FLOAT
        """))
        # Tax-free wealth threshold shown on the taxable-wealth card (a missing row = defaults).
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS networth_tax_settings (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            wealth_tax_threshold FLOAT NOT NULL DEFAULT 62500,
            wealth_tax_label TEXT NOT NULL DEFAULT 'Lucerne, single'
        )
        """))
        # Pillar 3a maximum contribution per calendar year (CHF).
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS pillar3a_limits (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            year INTEGER NOT NULL,
            limit_chf FLOAT NOT NULL,
            PRIMARY KEY (user_id, year)
        )
        """))

        conn.commit()
        print("✅ Net worth tables ready")