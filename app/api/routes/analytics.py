
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from pydantic import BaseModel, Field
from app.core.dependencies import get_current_user
from app.services.analytics import (
    get_overview_bundle,
    get_monthly_bundle,
    get_networth_analytics_bundle,
)

router = APIRouter()


@router.get("/api/analytics/overview")
def analytics_overview(
    year: Optional[str] = None,  # 'YYYY' or 'all' — defaults to 'all'
    currency: Optional[str] = None,  # 'CHF' / 'EUR' — defaults to the user's display currency
    user: dict = Depends(get_current_user),
):
    return get_overview_bundle(user["id"], year, currency)


@router.get("/api/analytics/monthly")
def analytics_monthly(
    month: Optional[str] = None,  # 'YYYY-MM' — defaults to most recent month with data
    currency: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    return get_monthly_bundle(user["id"], month, currency)


@router.get("/api/analytics/networth-charts")
def analytics_networth_charts(
    currency: Optional[str] = None,  # 'CHF' / 'EUR' — defaults to the user's display currency
    user: dict = Depends(get_current_user),
):
    return get_networth_analytics_bundle(user["id"], currency)


@router.get("/api/analytics/swiss-tax")
def analytics_swiss_tax(year: Optional[int] = None, user: dict = Depends(get_current_user)):
    from app.services.analytics import get_swiss_tax
    return get_swiss_tax(user["id"], year or date.today().year)


class WealthThreshold(BaseModel):
    threshold: float = Field(ge=0)
    label: str = Field(default="", max_length=80)


@router.put("/api/analytics/swiss-tax/threshold")
def analytics_wealth_threshold(payload: WealthThreshold, user: dict = Depends(get_current_user)):
    from app.services.analytics import save_tax_settings
    save_tax_settings(user["id"], payload.threshold, payload.label)
    return {"status": "ok"}


class Pillar3aLimit(BaseModel):
    limit_chf: float = Field(gt=0)


@router.put("/api/analytics/swiss-tax/3a-limit/{year}")
def analytics_3a_limit(year: int, payload: Pillar3aLimit, user: dict = Depends(get_current_user)):
    if not 2000 <= year <= 2100:
        raise HTTPException(status_code=400, detail="Year out of range")
    from app.services.analytics import save_3a_limit
    save_3a_limit(user["id"], year, payload.limit_chf)
    return {"status": "ok"}


@router.get("/api/fx/rate")
def fx_rate(
    from_currency: str,
    to_currency: str = "CHF",
    on: Optional[date] = None,
    user: dict = Depends(get_current_user),
):
    """ECB reference rate (cached), e.g. to fill in a net-worth valuation's FX to CHF."""
    from app.services.fx import rate_on
    result = rate_on(from_currency, to_currency, on or date.today())
    if result is None:
        raise HTTPException(status_code=404, detail=f"No exchange rate for {from_currency}/{to_currency}")
    return result
