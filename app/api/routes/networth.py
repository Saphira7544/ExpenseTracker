from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from app.core.dependencies import get_current_user
from app.services.networth import (
    get_networth_dashboard,
    get_lookup_bundle,
    list_lookup,
    create_lookup,
    update_lookup,
    delete_lookup,
    set_account_type_tax_exempt,
    create_account,
    update_account,
    delete_account,
    create_valuation,
    update_valuation,
    delete_valuation,
    create_snapshot,
    update_snapshot,
    delete_snapshot,
    compute_snapshot_from_valuations,
    save_contribution,
    delete_contribution,
    bank_transfers_to,
    import_bank_transfers,
    account_refs_belong_to_user,
    account_belongs_to_user,
    LOOKUP_TABLES,
    LookupInUse,
    LookupDuplicate,
    SnapshotDateTaken,
)

router = APIRouter()


def _check_table_key(table_key: str) -> None:
    if table_key not in LOOKUP_TABLES:
        raise HTTPException(status_code=404, detail="Unknown lookup table")


def _check_account_refs(user_id: int, payload: dict) -> None:
    if not account_refs_belong_to_user(user_id, payload):
        raise HTTPException(status_code=400, detail="Unknown institution, category, type, currency or liquidity status")


def _check_valuation_account(user_id: int, account_id: int) -> None:
    if not account_belongs_to_user(user_id, account_id):
        raise HTTPException(status_code=400, detail="Unknown account")

class LookupCreate(BaseModel):
    value: str
    sort_order: int = 0

class LookupUpdate(BaseModel):
    value: str
    sort_order: int = 0
    is_active: bool = True

class AccountPayload(BaseModel):
    account_name: str
    institution_id: Optional[int] = None
    asset_category_id: Optional[int] = None
    account_type_id: Optional[int] = None
    currency_id: Optional[int] = None
    liquidity_status_id: Optional[int] = None
    ticker_symbol: Optional[str] = None
    is_active: bool = True
    foreign_share_pct: Optional[float] = Field(default=None, ge=0, le=100)

class TaxExemptPayload(BaseModel):
    tax_exempt: bool

class ValuationPayload(BaseModel):
    account_id: int
    valuation_date: str
    quantity: Optional[float] = None
    avg_purchase_price: Optional[float] = None
    current_price: Optional[float] = None
    current_value_original: Optional[float] = None
    exchange_rate_to_chf: Optional[float] = None
    current_value_chf: float
    realized_pnl: Optional[float] = 0
    invested_original: Optional[float] = None   # money put in so far, account currency
    interest_original: Optional[float] = None   # or interest earned so far (pensions): put in = value - interest
    source: Optional[str] = "manual"
    note: Optional[str] = None

class ContributionPayload(BaseModel):
    account_id: Optional[int] = None       # one account's, in its currency
    institution_id: Optional[int] = None   # or a whole institution's, in CHF
    contribution_date: str
    amount: float                          # put in positive, taken out negative
    note: Optional[str] = None

class ImportPayload(BaseModel):
    transaction_ids: list[str]

class SnapshotPayload(BaseModel):
    snapshot_date: str
    total_liquid_chf: float
    total_illiquid_chf: float
    total_networth_chf: float
    mom_change_chf: Optional[float] = None
    mom_change_pct: Optional[float] = None
    notes: Optional[str] = None

def _check_contribution(payload: ContributionPayload) -> None:
    if (payload.account_id is None) == (payload.institution_id is None):
        raise HTTPException(status_code=400, detail="Choose an account or an institution")
    if not payload.amount:
        raise HTTPException(status_code=400, detail="Enter an amount")


@router.post("/api/networth/contributions")
def add_contribution(payload: ContributionPayload, user: dict = Depends(get_current_user)):
    _check_contribution(payload)
    new_id = save_contribution(user["id"], payload.model_dump())
    if new_id is None:
        raise HTTPException(status_code=400, detail="Unknown account or institution")
    return {"id": new_id}

@router.patch("/api/networth/contributions/{contribution_id}")
def edit_contribution(contribution_id: int, payload: ContributionPayload, user: dict = Depends(get_current_user)):
    _check_contribution(payload)
    if save_contribution(user["id"], payload.model_dump(), contribution_id) is None:
        raise HTTPException(status_code=404, detail="Contribution not found")
    return {"ok": True}

@router.delete("/api/networth/contributions/{contribution_id}")
def remove_contribution(contribution_id: int, user: dict = Depends(get_current_user)):
    if not delete_contribution(user["id"], contribution_id):
        raise HTTPException(status_code=404, detail="Contribution not found")
    return {"ok": True}

@router.get("/api/networth/institutions/{institution_id}/bank-transfers")
def institution_bank_transfers(institution_id: int, user: dict = Depends(get_current_user)):
    rows = bank_transfers_to(user["id"], institution_id)
    if rows is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    return rows

@router.post("/api/networth/institutions/{institution_id}/bank-transfers/import")
def import_institution_transfers(institution_id: int, payload: ImportPayload, user: dict = Depends(get_current_user)):
    added = import_bank_transfers(user["id"], institution_id, payload.transaction_ids)
    if added is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    return {"added": added}


@router.get("/api/networth/dashboard")
def networth_dashboard(user: dict = Depends(get_current_user)):
    return get_networth_dashboard(user["id"])

@router.get("/api/networth/lookups")
def networth_lookups(user: dict = Depends(get_current_user)):
    return get_lookup_bundle(user["id"])

@router.get("/api/networth/lookups/{table_key}")
def get_lookup_items(table_key: str, user: dict = Depends(get_current_user)):
    _check_table_key(table_key)
    return list_lookup(table_key, user["id"])

@router.post("/api/networth/lookups/{table_key}")
def create_lookup_item(table_key: str, payload: LookupCreate, user: dict = Depends(get_current_user)):
    _check_table_key(table_key)
    try:
        item_id = create_lookup(table_key, user["id"], payload.value, payload.sort_order)
    except LookupDuplicate as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"id": item_id}

@router.patch("/api/networth/lookups/{table_key}/{item_id}")
def update_lookup_item(table_key: str, item_id: int, payload: LookupUpdate, user: dict = Depends(get_current_user)):
    _check_table_key(table_key)
    try:
        ok = update_lookup(table_key, user["id"], item_id, payload.value, payload.sort_order, payload.is_active)
    except LookupDuplicate as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Lookup item not found")
    return {"status": "ok"}

@router.put("/api/networth/lookups/account_types/{item_id}/tax-exempt")
def set_tax_exempt(item_id: int, payload: TaxExemptPayload, user: dict = Depends(get_current_user)):
    if not set_account_type_tax_exempt(user["id"], item_id, payload.tax_exempt):
        raise HTTPException(status_code=404, detail="Account type not found")
    return {"status": "ok"}

@router.delete("/api/networth/lookups/{table_key}/{item_id}")
def delete_lookup_item(table_key: str, item_id: int, user: dict = Depends(get_current_user)):
    _check_table_key(table_key)
    try:
        ok = delete_lookup(table_key, user["id"], item_id)
    except LookupInUse as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Lookup item not found")
    return {"status": "deleted"}

@router.post("/api/networth/accounts")
def add_account(payload: AccountPayload, user: dict = Depends(get_current_user)):
    _check_account_refs(user["id"], payload.model_dump())
    account_id = create_account(user["id"], payload.model_dump())
    return {"id": account_id}

@router.patch("/api/networth/accounts/{account_id}")
def edit_account(account_id: int, payload: AccountPayload, user: dict = Depends(get_current_user)):
    _check_account_refs(user["id"], payload.model_dump())
    ok = update_account(user["id"], account_id, payload.model_dump())
    if not ok:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"status": "ok"}

@router.delete("/api/networth/accounts/{account_id}")
def remove_account(account_id: int, user: dict = Depends(get_current_user)):
    ok = delete_account(user["id"], account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Account not found")
    return {"status": "deleted"}

@router.post("/api/networth/valuations")
def add_valuation(payload: ValuationPayload, user: dict = Depends(get_current_user)):
    _check_valuation_account(user["id"], payload.account_id)
    valuation_id = create_valuation(user["id"], payload.model_dump())
    return {"id": valuation_id}

@router.patch("/api/networth/valuations/{valuation_id}")
def edit_valuation(valuation_id: int, payload: ValuationPayload, user: dict = Depends(get_current_user)):
    _check_valuation_account(user["id"], payload.account_id)
    ok = update_valuation(user["id"], valuation_id, payload.model_dump())
    if not ok:
        raise HTTPException(status_code=404, detail="Valuation not found")
    return {"status": "ok"}

@router.delete("/api/networth/valuations/{valuation_id}")
def remove_valuation(valuation_id: int, user: dict = Depends(get_current_user)):
    ok = delete_valuation(user["id"], valuation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Valuation not found")
    return {"status": "deleted"}

@router.post("/api/networth/snapshots")
def add_snapshot(payload: SnapshotPayload, user: dict = Depends(get_current_user)):
    try:
        snapshot_id = create_snapshot(user["id"], payload.model_dump())
    except SnapshotDateTaken as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"id": snapshot_id}

@router.patch("/api/networth/snapshots/{snapshot_id}")
def edit_snapshot(snapshot_id: int, payload: SnapshotPayload, user: dict = Depends(get_current_user)):
    try:
        ok = update_snapshot(user["id"], snapshot_id, payload.model_dump())
    except SnapshotDateTaken as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not ok:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return {"status": "ok"}

@router.delete("/api/networth/snapshots/{snapshot_id}")
def remove_snapshot(snapshot_id: int, user: dict = Depends(get_current_user)):
    ok = delete_snapshot(user["id"], snapshot_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return {"status": "deleted"}

@router.post("/api/networth/compute-snapshot")
def compute_snapshot_endpoint(user: dict = Depends(get_current_user)):
    """
    Compute totals by summing current valuations for user:
     - totals by liquidity: Liquid vs Illiquid
    """
    totals = compute_snapshot_from_valuations(user["id"])
    return totals