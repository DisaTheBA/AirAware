"""
Game Scores Router - Save and retrieve Beat the Clock quiz game results.

Endpoints:
  POST /game/scores       - Save a game result (requires auth token)
  GET  /game/scores       - Get user's game history (requires auth token)
  GET  /game/leaderboard  - Get global leaderboard (public)
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from database import game_scores_container, users_container
from auth_utils import get_current_user

router = APIRouter(prefix="/game", tags=["game"])


# ── Request/Response Models ──

class GameScoreRequest(BaseModel):
    """Request body for saving a game score."""
    score: int
    rank: str
    correct: int
    total: int
    played_at: Optional[str] = None  # ISO timestamp, defaults to now


class GameScoreEntry(BaseModel):
    """A single game score entry."""
    id: str
    score: int
    rank: str
    correct: int
    total: int
    played_at: str


class GameScoresResponse(BaseModel):
    """Response for GET /game/scores."""
    best_score: int
    last_score: Optional[int] = None
    last_rank: Optional[str] = None
    total_games: int
    history: list[GameScoreEntry]


class SaveScoreResponse(BaseModel):
    """Response for POST /game/scores."""
    status: str
    id: str


class LeaderboardEntry(BaseModel):
    """A single entry on the leaderboard."""
    rank: int
    user_id: str
    display_name: str
    best_score: int
    best_rank: str
    total_games: int


class LeaderboardResponse(BaseModel):
    """Response for GET /game/leaderboard."""
    leaderboard: list[LeaderboardEntry]
    total_players: int


# ── Helper Functions ──

def _get_user_scores(user_id: str) -> list[dict]:
    """Fetch all game scores for a user, sorted by played_at descending."""
    items = list(game_scores_container.query_items(
        query="SELECT * FROM c WHERE c.user_id = @uid ORDER BY c.played_at DESC",
        parameters=[{"name": "@uid", "value": user_id}],
        enable_cross_partition_query=True,
    ))
    return items


# ── Endpoints ──

@router.post("/scores", response_model=SaveScoreResponse)
async def save_score(
    data: GameScoreRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Save a game result for the authenticated user.
    
    The user's identity comes from the auth token (Bearer token in header).
    """
    user_id = current_user["user_id"]
    
    # Use provided timestamp or current time
    played_at = data.played_at or datetime.now(timezone.utc).isoformat()
    
    doc_id = str(uuid.uuid4())
    doc = {
        "id": doc_id,
        "user_id": user_id,
        "score": data.score,
        "rank": data.rank,
        "correct": data.correct,
        "total": data.total,
        "played_at": played_at,
    }
    
    game_scores_container.create_item(doc)
    
    return {"status": "saved", "id": doc_id}


@router.get("/scores", response_model=GameScoresResponse)
async def get_scores(
    current_user: dict = Depends(get_current_user)
):
    """
    Get the authenticated user's game history.
    
    Returns:
    - best_score: Highest score achieved
    - last_score: Most recent game score
    - last_rank: Most recent game rank
    - total_games: Total number of games played
    - history: Full list of game entries (newest first)
    """
    user_id = current_user["user_id"]
    
    scores = _get_user_scores(user_id)
    
    if not scores:
        return {
            "best_score": 0,
            "last_score": None,
            "last_rank": None,
            "total_games": 0,
            "history": [],
        }
    
    # Calculate stats
    best_score = max(s["score"] for s in scores)
    last_entry = scores[0]  # Already sorted by played_at DESC
    
    history = [
        {
            "id": s["id"],
            "score": s["score"],
            "rank": s["rank"],
            "correct": s["correct"],
            "total": s["total"],
            "played_at": s["played_at"],
        }
        for s in scores
    ]
    
    return {
        "best_score": best_score,
        "last_score": last_entry["score"],
        "last_rank": last_entry["rank"],
        "total_games": len(scores),
        "history": history,
    }


@router.get("/leaderboard", response_model=LeaderboardResponse)
async def get_leaderboard(
    limit: int = Query(default=10, ge=1, le=100, description="Number of top players to return")
):
    """
    Get the global leaderboard showing top players by best score.
    
    This endpoint is public (no auth required).
    
    Returns:
    - leaderboard: Ranked list of top players with their best scores
    - total_players: Total number of unique players
    """
    # Fetch all scores
    all_scores = list(game_scores_container.query_items(
        query="SELECT c.user_id, c.score, c.rank FROM c",
        enable_cross_partition_query=True,
    ))
    
    if not all_scores:
        return {"leaderboard": [], "total_players": 0}
    
    # Aggregate by user: find best score and count games
    user_stats: dict[str, dict] = {}
    for score in all_scores:
        uid = score["user_id"]
        if uid not in user_stats:
            user_stats[uid] = {
                "best_score": score["score"],
                "best_rank": score["rank"],
                "total_games": 1,
            }
        else:
            user_stats[uid]["total_games"] += 1
            if score["score"] > user_stats[uid]["best_score"]:
                user_stats[uid]["best_score"] = score["score"]
                user_stats[uid]["best_rank"] = score["rank"]
    
    # Sort by best score descending
    sorted_users = sorted(
        user_stats.items(),
        key=lambda x: x[1]["best_score"],
        reverse=True
    )[:limit]
    
    # Fetch display names for top users
    user_ids = [uid for uid, _ in sorted_users]
    display_names: dict[str, str] = {}
    
    for uid in user_ids:
        try:
            results = list(users_container.query_items(
                query="SELECT c.name, c.email FROM c WHERE c.user_id = @uid",
                parameters=[{"name": "@uid", "value": uid}],
                enable_cross_partition_query=True,
            ))
            if results:
                user_doc = results[0]
                display_names[uid] = user_doc.get("name") or user_doc.get("email", "Anonymous")
            else:
                display_names[uid] = "Anonymous"
        except Exception:
            display_names[uid] = "Anonymous"
    
    # Build leaderboard
    leaderboard = [
        {
            "rank": idx + 1,
            "user_id": uid,
            "display_name": display_names.get(uid, "Anonymous"),
            "best_score": stats["best_score"],
            "best_rank": stats["best_rank"],
            "total_games": stats["total_games"],
        }
        for idx, (uid, stats) in enumerate(sorted_users)
    ]
    
    return {
        "leaderboard": leaderboard,
        "total_players": len(user_stats),
    }
