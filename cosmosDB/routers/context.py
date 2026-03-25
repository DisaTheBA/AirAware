"""Unified context endpoint — gives the chatbot everything it needs in one call."""

import os

import requests
from fastapi import APIRouter, Query, Depends

from database import conditions_container
from auth_utils import verify_user_access

router = APIRouter(prefix="/users/{user_id}/context", tags=["context"])

AQ_API_BASE = os.getenv("AQ_API_BASE", "http://localhost:8000")


def _fetch_conditions(user_id: str) -> dict:
    items = list(conditions_container.query_items(
        query="SELECT * FROM c WHERE c.user_id = @uid",
        parameters=[{"name": "@uid", "value": user_id}],
        enable_cross_partition_query=True,
    ))
    if not items:
        return {"conditions": [], "allergies": []}
    doc = items[0]
    return {
        "conditions": doc.get("conditions", []),
        "allergies": doc.get("allergies", []),
    }


def _fetch_air_quality_summary(country: str, locality: str) -> dict | None:
    try:
        resp = requests.get(
            f"{AQ_API_BASE}/air-quality/{country}/{locality}/summary",
            timeout=10,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def _fetch_weather(locality: str) -> dict | None:
    try:
        resp = requests.get(
            f"{AQ_API_BASE}/weather/{locality}/current",
            timeout=10,
        )
        if resp.status_code == 200:
            return resp.json().get("current")
    except Exception:
        pass
    return None


@router.get("")
async def get_context(
    user_id: str,
    locality: str = Query(..., description="City for air quality & weather lookup", examples=["london"]),
    country: str = Query("GB", description="ISO country code for air quality lookup", examples=["GB"]),
    current_user: dict = Depends(verify_user_access),
):
    """Return the user's health profile, current air quality summary, and
    current weather in a single response. Requires authentication.

    This is designed for chatbot agents that need full context to give
    personalized advice (e.g. "Is it safe for me to go outside?").
    """
    health = _fetch_conditions(user_id)
    air_quality = _fetch_air_quality_summary(country, locality)
    weather = _fetch_weather(locality)

    risky_pollutants = []
    if air_quality:
        for p in air_quality.get("pollutants", []):
            if p.get("exceeds_who"):
                risky_pollutants.append(p["parameter"])

    return {
        "user_id": user_id,
        "health_profile": health,
        "air_quality": air_quality,
        "weather": weather,
        "alerts": {
            "pollutants_exceeding_who": risky_pollutants,
            "has_relevant_conditions": bool(health["conditions"]),
            "has_known_allergies": bool(health["allergies"]),
        },
    }
