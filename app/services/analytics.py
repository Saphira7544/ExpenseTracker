from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import text

from app.db.session import engine
from app.services import analytics_core as core
from app.services import fx
from app.services.settings import get_settings, SUPPORTED_DISPLAY_CURRENCIES


# ---------------------------------------------------------------------------
# Shared loading: transactions -> lines (splits expanded) -> converted values
# ---------------------------------------------------------------------------

def _load_frames(user_id: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    with engine.connect() as conn:
        tx_rows = conn.execute(text("""
            SELECT transactionId AS transaction_id, date, description, category, amount, currency, counts_in
            FROM transactions
            WHERE user_id = :user_id
        """), {"user_id": user_id}).mappings().all()
        split_rows = conn.execute(text("""
            SELECT transactionId AS transaction_id, category, amount, note, counts_in
            FROM transaction_splits
            WHERE user_id = :user_id
        """), {"user_id": user_id}).mappings().all()

    tx = pd.DataFrame([dict(r) for r in tx_rows], columns=core.TX_COLUMNS + ["counts_in"])
    tx["date"] = pd.to_datetime(tx["date"])
    tx["currency"] = tx["currency"].astype(str).str.strip().str.upper()
    splits = pd.DataFrame([dict(r) for r in split_rows], columns=core.SPLIT_COLUMNS + ["note", "counts_in"])
    return tx, splits


def _prepare(user_id: int, currency: str | None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Lines with `value` (in the display currency) and `kind`, the raw
    transactions, and metadata about the conversion for the response."""
    settings = get_settings(user_id)
    target = currency if currency in SUPPORTED_DISPLAY_CURRENCIES else settings["display_currency"]

    tx, splits = _load_frames(user_id)
    lines = core.build_lines(tx, splits)

    missing: list[str] = []
    if lines.empty:
        lines["value"] = pd.Series(dtype=float)
    else:
        currencies = set(lines["currency"]) | {target}
        fx.ensure_rates(currencies, lines["paid_on"].min().date())
        lines["value"], missing = fx.convert(lines.assign(date=lines["paid_on"]), target, fx.load_rates(currencies))
        lines = lines.dropna(subset=["value"])

    lines = core.classify(lines, settings["income_categories"], settings["investment_categories"],
                          settings["ignored_categories"], settings["occasional_categories"])
    meta = {
        "currency": target,
        "available_currencies": SUPPORTED_DISPLAY_CURRENCIES,
        "converted_currencies": sorted(set(tx["currency"]) - {target}),
        "fx_missing": missing,
        "fx_source": fx.SOURCE_LABEL,
        "occasional_categories": settings["occasional_categories"],
    }
    return lines, tx, meta


# ---------------------------------------------------------------------------
# DASHBOARD (annual / all-time) — used by "/"
# ---------------------------------------------------------------------------

def get_overview_bundle(user_id: int, year: str | None = None, currency: str | None = None) -> dict:
    """
    - year == None or 'all'  -> one point PER YEAR
    - year == 'YYYY'         -> one point PER MONTH within that year
    """
    lines, tx, meta = _prepare(user_id, currency)
    available_years = sorted(set(tx["date"].dt.strftime("%Y")) | set(core.periods(lines, "%Y")), reverse=True)
    selected_year = year or "all"

    if selected_year == "all":
        scoped, fmt = lines, "%Y"
    else:
        scoped, fmt = lines[core.periods(lines, "%Y") == selected_year], "%Y-%m"

    trend = core.trend(scoped, fmt)
    today = date.today()
    return {
        "available_years": available_years,
        "selected_year": selected_year,
        "summary": core.totals(scoped),
        "monthly_average": core.monthly_average(scoped, today.strftime("%Y-%m")),
        # Only where this year is on screen. Needs every line: it looks at last year too.
        "year_end_projection": (core.year_end_projection(lines, today.strftime("%Y-%m"))
                                if selected_year in ("all", str(today.year)) else None),
        "occasional_lines": core.occasional_lines(scoped),
        "income_expenses_trend": trend,
        "savings_rate_trend": core.savings_rate_trend(trend),
        "category_heatmap": core.category_heatmap(scoped),
        **meta,
    }


# ---------------------------------------------------------------------------
# MONTHLY — used by "/monthly"
# ---------------------------------------------------------------------------

def get_monthly_bundle(user_id: int, month: str | None = None, currency: str | None = None) -> dict:
    lines, tx, meta = _prepare(user_id, currency)
    tx_months = tx["date"].dt.strftime("%Y-%m")
    available_months = sorted(set(tx_months) | set(core.periods(lines, "%Y-%m")), reverse=True)
    selected_month = month or (available_months[0] if available_months else None)

    if not selected_month:
        return {
            "available_months": [], "selected_month": None, "month_summary": None,
            "lines": [], "history": None, **meta,
        }

    scoped = lines[core.periods(lines, "%Y-%m") == selected_month]
    return {
        "available_months": available_months,
        "selected_month": selected_month,
        "month_summary": core.month_summary(scoped, txn_count=int((tx_months == selected_month).sum())),
        # Every spending line of the month: the page filters and aggregates them
        # itself, so clicking a category or a day updates every chart instantly.
        "lines": core.spending_lines(scoped),
        "history": core.category_history(lines, selected_month),
        **meta,
    }


# ---------------------------------------------------------------------------
# NET WORTH — used by "/networth/analytics" (unchanged from before)
# ---------------------------------------------------------------------------

def get_networth_trend(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT
                snapshot_date,
                total_liquid_chf,
                total_illiquid_chf,
                total_networth_chf,
                mom_change_pct
            FROM networth_snapshots
            WHERE user_id = :user_id
            ORDER BY snapshot_date ASC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def get_investment_trend(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT
                v.valuation_date,
                ac.name AS asset_category,
                a.account_name,
                SUM(v.current_value_chf) AS total_chf
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_asset_categories ac ON a.asset_category_id = ac.id
            LEFT JOIN networth_account_types at ON a.account_type_id = at.id
            WHERE v.user_id = :user_id
              -- Accounts whose type (Net Worth Config) is an investment account, cash at the broker included.
              AND LOWER(COALESCE(at.name, '')) LIKE '%%invest%%'
            GROUP BY v.valuation_date, ac.name, a.account_name
            ORDER BY v.valuation_date ASC
        """), {"user_id": user_id}).mappings().all()

    by_date = {}
    for r in rows:
        d = r["valuation_date"].isoformat() if hasattr(r["valuation_date"], "isoformat") else str(r["valuation_date"])
        by_date[d] = by_date.get(d, 0.0) + float(r["total_chf"] or 0)

    return [{"date": d, "total_chf": v} for d, v in sorted(by_date.items())]


def get_asset_allocation(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT
                COALESCE(ac.name, 'Unclassified') AS asset_category,
                SUM(v.current_value_chf) AS total_chf
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_asset_categories ac ON a.asset_category_id = ac.id
            WHERE v.user_id = :user_id
              AND v.valuation_date = (
                  SELECT MAX(v2.valuation_date)
                  FROM networth_valuations v2
                  WHERE v2.account_id = a.id AND v2.user_id = :user_id
              )
            GROUP BY COALESCE(ac.name, 'Unclassified')
            ORDER BY total_chf DESC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def get_liquidity_split(user_id: int) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT
                COALESCE(ls.name, 'Unclassified') AS liquidity_status,
                SUM(v.current_value_chf) AS total_chf
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_liquidity_statuses ls ON a.liquidity_status_id = ls.id
            WHERE v.user_id = :user_id
              AND v.valuation_date = (
                  SELECT MAX(v2.valuation_date)
                  FROM networth_valuations v2
                  WHERE v2.account_id = a.id AND v2.user_id = :user_id
              )
            GROUP BY COALESCE(ls.name, 'Unclassified')
            ORDER BY total_chf DESC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def get_institution_allocation(user_id: int) -> list[dict]:
    """Latest value per account, summed by institution."""
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT
                COALESCE(i.name, 'No institution') AS institution,
                SUM(v.current_value_chf) AS total_chf
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_institutions i ON a.institution_id = i.id
            WHERE v.user_id = :user_id
              AND v.valuation_date = (
                  SELECT MAX(v2.valuation_date)
                  FROM networth_valuations v2
                  WHERE v2.account_id = a.id AND v2.user_id = :user_id
              )
            GROUP BY COALESCE(i.name, 'No institution')
            ORDER BY total_chf DESC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def get_investment_performance(user_id: int) -> dict:
    from app.services.networth_performance import performance
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT v.account_id, a.account_name, i.name AS institution, ac.name AS asset_category,
                   c.code AS currency, v.valuation_date, v.quantity, v.avg_purchase_price,
                   v.current_value_original, v.exchange_rate_to_chf, v.current_value_chf,
                   v.realized_pnl, v.invested_original, v.interest_original
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_institutions i ON a.institution_id = i.id
            LEFT JOIN networth_asset_categories ac ON a.asset_category_id = ac.id
            LEFT JOIN networth_currencies c ON a.currency_id = c.id
            WHERE v.user_id = :user_id AND a.is_active
        """), {"user_id": user_id}).mappings().all()
        contributions = conn.execute(text("""
            SELECT k.account_id, i.name AS institution, k.contribution_date, k.amount, k.currency
            FROM networth_contributions k
            LEFT JOIN networth_institutions i ON k.institution_id = i.id
            LEFT JOIN networth_accounts a ON k.account_id = a.id
            WHERE k.user_id = :user_id AND (a.id IS NULL OR a.is_active)
        """), {"user_id": user_id}).mappings().all()
    # Institution-wide contributions are stored in CHF already.
    contributions = [{**dict(c), "amount_chf": c["amount"] if c["account_id"] is None else None} for c in contributions]
    return performance([dict(r) for r in rows], contributions)


def _latest_account_values(user_id: int) -> list[dict]:
    """Each active account's latest recorded value, with its category, liquidity and currency."""
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT DISTINCT ON (a.id) a.account_name, ac.name AS asset_category, at.name AS account_type,
                   ls.name AS liquidity_status,
                   c.code AS currency, a.foreign_share_pct,
                   v.current_value_chf AS value_chf, v.current_value_original,
                   v.valuation_date AS as_of
            FROM networth_accounts a
            JOIN networth_valuations v ON v.account_id = a.id
            LEFT JOIN networth_asset_categories ac ON a.asset_category_id = ac.id
            LEFT JOIN networth_account_types at ON a.account_type_id = at.id
            LEFT JOIN networth_liquidity_statuses ls ON a.liquidity_status_id = ls.id
            LEFT JOIN networth_currencies c ON a.currency_id = c.id
            WHERE a.user_id = :user_id AND a.is_active
            ORDER BY a.id, v.valuation_date DESC, v.id DESC
        """), {"user_id": user_id}).mappings().all()
    return [dict(r) for r in rows]


def _chf_rate(target: str, since: date):
    """A function: date ('YYYY-MM-DD', None = today) -> units of `target` per CHF (ECB, latest on or before)."""
    if target == "CHF":
        return lambda day: 1.0
    fx.ensure_rates({"CHF", target}, since)
    rates = fx.load_rates({"CHF", target})
    cache: dict = {}

    def rate(day):
        if day not in cache:
            when = np.array([np.datetime64(day or date.today().isoformat(), "ns")])
            value = (fx.per_eur(when, target, rates) / fx.per_eur(when, "CHF", rates))[0]
            cache[day] = 1.0 if np.isnan(value) else float(value)
        return cache[day]
    return rate


def get_currency_exposure(user_id: int, target: str = "CHF", rate_today: float = 1.0) -> dict:
    """What's held in each currency, seen from the display currency."""
    from app.services.currency_exposure import exposure
    return {**exposure(_latest_account_values(user_id), target, rate_today), "rate_date": date.today().isoformat()}


def get_emergency_fund(user_id: int, target: str = "CHF", rate_today: float = 1.0) -> dict:
    """Cash accounts' latest values vs regular monthly spending over the last 12 complete
    months, both in the display currency (keys keep their _chf names)."""
    from app.services.emergency_fund import emergency_fund
    accounts = [{**a, "value_chf": float(a["value_chf"]) * rate_today} for a in _latest_account_values(user_id)]
    lines, _, _ = _prepare(user_id, target)
    this_month = pd.Timestamp(date.today()).to_period("M")
    first = (this_month - 12).strftime("%Y-%m")
    recent = lines[core.periods(lines, "%Y-%m") >= first] if not lines.empty else lines
    avg = core.monthly_average(recent, this_month.strftime("%Y-%m"))
    spending = -avg["regular_expenses"] if avg else None
    window = {"from": avg["from"], "to": avg["to"], "months": avg["months"]} if avg else None
    return emergency_fund(accounts, spending, window)


def get_tax_settings(user_id: int) -> dict:
    from app.services.swiss_tax import DEFAULT_THRESHOLD, DEFAULT_THRESHOLD_LABEL
    with engine.connect() as conn:
        row = conn.execute(text("SELECT wealth_tax_threshold, wealth_tax_label FROM networth_tax_settings WHERE user_id = :u"),
                           {"u": user_id}).first()
    return {"threshold": float(row[0]) if row else DEFAULT_THRESHOLD, "label": row[1] if row else DEFAULT_THRESHOLD_LABEL}


def save_tax_settings(user_id: int, threshold: float, label: str) -> None:
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO networth_tax_settings (user_id, wealth_tax_threshold, wealth_tax_label) VALUES (:u, :t, :l)
            ON CONFLICT (user_id) DO UPDATE SET wealth_tax_threshold = :t, wealth_tax_label = :l
        """), {"u": user_id, "t": threshold, "l": label.strip()})
        conn.commit()


def save_3a_limit(user_id: int, year: int, limit_chf: float) -> None:
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO pillar3a_limits (user_id, year, limit_chf) VALUES (:u, :y, :l)
            ON CONFLICT (user_id, year) DO UPDATE SET limit_chf = :l
        """), {"u": user_id, "y": year, "l": limit_chf})
        conn.commit()


def get_swiss_tax(user_id: int, year: int) -> dict:
    """Taxable wealth on 31 Dec of `year` and pillar 3a paid that year, always in CHF."""
    from app.services.swiss_tax import limit_for, pillar3a, taxable_wealth
    with engine.connect() as conn:
        valuations = conn.execute(text("""
            SELECT v.id, v.account_id, a.account_name, i.name AS institution, c.code AS currency,
                   COALESCE(at.tax_exempt, FALSE) AS tax_exempt, v.valuation_date,
                   v.current_value_original, v.exchange_rate_to_chf, v.current_value_chf
            FROM networth_valuations v
            JOIN networth_accounts a ON v.account_id = a.id
            LEFT JOIN networth_institutions i ON a.institution_id = i.id
            LEFT JOIN networth_currencies c ON a.currency_id = c.id
            LEFT JOIN networth_account_types at ON a.account_type_id = at.id
            WHERE v.user_id = :u AND a.is_active
        """), {"u": user_id}).mappings().all()
        # Paid into a 3a account, or into an institution whose accounts are all 3a
        # (e.g. Finpension, as the bank-transfer import records it).
        contributions = conn.execute(text("""
            SELECT k.contribution_date, k.amount, k.currency, COALESCE(a.account_name, i.name) AS account_name
            FROM networth_contributions k
            LEFT JOIN networth_accounts a ON k.account_id = a.id
            LEFT JOIN networth_account_types at ON a.account_type_id = at.id
            LEFT JOIN networth_institutions i ON k.institution_id = i.id
            WHERE k.user_id = :u
              AND EXTRACT(YEAR FROM k.contribution_date) = :y
              AND (
                LOWER(TRIM(at.name)) = 'retirement - 3a'
                OR (k.institution_id IS NOT NULL AND NOT EXISTS (
                      SELECT 1 FROM networth_accounts a2
                      LEFT JOIN networth_account_types t2 ON a2.account_type_id = t2.id
                      WHERE a2.institution_id = k.institution_id AND a2.user_id = :u
                        AND LOWER(TRIM(COALESCE(t2.name, ''))) <> 'retirement - 3a')
                    AND EXISTS (SELECT 1 FROM networth_accounts a3
                                WHERE a3.institution_id = k.institution_id AND a3.user_id = :u))
              )
        """), {"u": user_id, "y": year}).mappings().all()
        limits = {r[0]: float(r[1]) for r in conn.execute(
            text("SELECT year, limit_chf FROM pillar3a_limits WHERE user_id = :u"), {"u": user_id}).all()}
    paid = []
    for k in contributions:
        ccy = (k["currency"] or "CHF").upper()
        amount = float(k["amount"])
        if ccy != "CHF":                      # 3a accounts are in CHF; convert anything else at that day's ECB rate
            r = fx.rate_on(ccy, "CHF", k["contribution_date"])
            amount = amount * r["rate"] if r else amount
        paid.append({**k, "amount_chf": amount})
    settings = get_tax_settings(user_id)
    first = min((v["valuation_date"].year for v in valuations), default=date.today().year)
    return {
        "year": year,
        "years": list(range(max(date.today().year, year), min(first, year) - 1, -1)),
        "taxable_wealth": taxable_wealth([dict(v) for v in valuations], year, settings["threshold"], settings["label"]),
        "pillar3a": pillar3a(paid, year, limit_for(year, limits)),
    }


def get_networth_analytics_bundle(user_id: int, currency: str | None = None) -> dict:
    """Everything on Net Worth Analytics, in CHF or the chosen display currency."""
    from app.services.networth_display import convert_bundle
    target = currency if currency in SUPPORTED_DISPLAY_CURRENCIES else get_settings(user_id)["display_currency"]
    bundle = {
        "performance": get_investment_performance(user_id),
        "institution_allocation": get_institution_allocation(user_id),
        "networth_trend": get_networth_trend(user_id),
        "investment_trend": get_investment_trend(user_id),
        "asset_allocation": get_asset_allocation(user_id),
        "liquidity_split": get_liquidity_split(user_id),
    }
    dates = [str(r["snapshot_date"])[:10] for r in bundle["networth_trend"]] + [r["date"] for r in bundle["investment_trend"]]
    rate = _chf_rate(target, date.fromisoformat(min(dates)) if dates else date.today())
    if target != "CHF":
        bundle = convert_bundle(bundle, rate)
    return {
        **bundle,
        "emergency_fund": get_emergency_fund(user_id, target, rate(None)),
        "currency_exposure": get_currency_exposure(user_id, target, rate(None)),
        "currency": target,
        "available_currencies": SUPPORTED_DISPLAY_CURRENCIES,
        "rate_from_chf": rate(None),
    }
