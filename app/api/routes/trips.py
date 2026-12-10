from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.dependencies import get_current_user
from app.services.trips import (
    candidates, create_trip, delete_trip, list_trips, set_trip, trip_detail, trip_names, update_trip,
)

router = APIRouter()


class TripPayload(BaseModel):
    name: str
    start_date: date
    end_date: date
    currency: str = "CHF"
    budget: Optional[float] = None
    notes: Optional[str] = None


class TagPayload(BaseModel):
    transaction_ids: list[str]
    trip_id: Optional[int] = None      # None removes them from their trip


def _check(payload: TripPayload) -> dict:
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Give the trip a name")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="The trip can't end before it starts")
    if payload.budget is not None and payload.budget < 0:
        raise HTTPException(status_code=400, detail="The budget can't be negative")
    return payload.model_dump()


@router.get("/api/trips")
def get_trips(user: dict = Depends(get_current_user)):
    return list_trips(user["id"])


@router.get("/api/trips/names")
def get_trip_names(user: dict = Depends(get_current_user)):
    return trip_names(user["id"])


@router.post("/api/trips")
def add_trip(payload: TripPayload, user: dict = Depends(get_current_user)):
    return {"id": create_trip(user["id"], _check(payload))}


@router.get("/api/trips/{trip_id}")
def get_trip(trip_id: int, user: dict = Depends(get_current_user)):
    trip = trip_detail(user["id"], trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip


@router.put("/api/trips/{trip_id}")
def edit_trip(trip_id: int, payload: TripPayload, user: dict = Depends(get_current_user)):
    if not update_trip(user["id"], trip_id, _check(payload)):
        raise HTTPException(status_code=404, detail="Trip not found")
    return {"ok": True}


@router.delete("/api/trips/{trip_id}")
def remove_trip(trip_id: int, user: dict = Depends(get_current_user)):
    if not delete_trip(user["id"], trip_id):
        raise HTTPException(status_code=404, detail="Trip not found")
    return {"ok": True}


@router.get("/api/trips/{trip_id}/candidates")
def trip_candidates(trip_id: int, date_from: Optional[str] = None, date_to: Optional[str] = None,
                    search: Optional[str] = None, user: dict = Depends(get_current_user)):
    rows = candidates(user["id"], trip_id, date_from, date_to, search)
    if rows is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return rows


@router.post("/api/trips/tag")
def tag_transactions(payload: TagPayload, user: dict = Depends(get_current_user)):
    n = set_trip(user["id"], payload.transaction_ids, payload.trip_id)
    if n is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return {"updated": n}
