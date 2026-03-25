from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends

from database import conditions_container
from models import ConditionCreate, AllergyCreate
from auth_utils import verify_user_access

router = APIRouter(prefix="/users/{user_id}/conditions", tags=["conditions"])


def _find_doc(user_id: str) -> dict | None:
    """Find the conditions document for this user, or return None."""
    items = list(conditions_container.query_items(
        query="SELECT * FROM c WHERE c.user_id = @uid",
        parameters=[{"name": "@uid", "value": user_id}],
        enable_cross_partition_query=True,
    ))
    return items[0] if items else None


def _get_or_create_doc(user_id: str) -> dict:
    """Return the single conditions document for this user, creating it if missing."""
    doc = _find_doc(user_id)
    if doc:
        return doc
    doc = {
        "id": user_id,
        "user_id": user_id,
        "conditions": [],
        "allergies": [],
    }
    conditions_container.create_item(doc)
    return doc


@router.get("")
async def get_conditions(user_id: str, current_user: dict = Depends(verify_user_access)):
    """Get conditions and allergies. Requires authentication."""
    doc = _find_doc(user_id)
    if not doc:
        return {"conditions": [], "allergies": []}
    return {
        "conditions": doc.get("conditions", []),
        "allergies": doc.get("allergies", []),
    }


@router.post("")
async def add_condition(user_id: str, body: ConditionCreate, current_user: dict = Depends(verify_user_access)):
    """Add a health condition. Requires authentication."""
    doc = _get_or_create_doc(user_id)
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "type": body.type,
        "description": body.description,
        "severity": body.severity,
        "notes": body.notes,
        "recorded_at": now,
    }
    doc["conditions"].append(entry)
    conditions_container.upsert_item(doc)
    return {"status": "ok", "condition": entry}


@router.post("/allergies")
async def add_allergy(user_id: str, body: AllergyCreate, current_user: dict = Depends(verify_user_access)):
    """Add or update an allergy record. Requires authentication."""
    doc = _get_or_create_doc(user_id)
    now = datetime.now(timezone.utc).isoformat()

    existing = next(
        (a for a in doc["allergies"] if a["plant_identification"] == body.plant_identification),
        None,
    )
    if existing:
        existing["symptoms_reported"] = list(set(existing["symptoms_reported"] + body.symptoms_reported))
        existing["severity"] = body.severity
        existing["notes"] = body.notes or existing.get("notes", "")
        existing["recorded_at"] = now
        if body.image_id:
            existing["image_id"] = body.image_id
    else:
        entry = {
            "plant_identification": body.plant_identification,
            "symptoms_reported": body.symptoms_reported,
            "severity": body.severity,
            "notes": body.notes,
            "recorded_at": now,
        }
        if body.image_id:
            entry["image_id"] = body.image_id
        doc["allergies"].append(entry)

    conditions_container.upsert_item(doc)
    return {"status": "ok"}
