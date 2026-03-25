import uuid
from datetime import datetime, timezone

from azure.cosmos.exceptions import CosmosResourceNotFoundError
from fastapi import APIRouter, HTTPException, Query, Depends

from database import sessions_container
from models import MessageAppend, SessionCreate, SessionUpdate
from auth_utils import verify_user_access

router = APIRouter(prefix="/users/{user_id}/sessions", tags=["sessions"])


@router.get("")
async def list_sessions(
    user_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(verify_user_access),
):
    """List sessions for the user. Requires authentication."""
    results = list(
        sessions_container.query_items(
            query="SELECT * FROM c WHERE c.user_id = @uid ORDER BY c.updated_at DESC OFFSET @off LIMIT @lim",
            parameters=[
                {"name": "@uid", "value": user_id},
                {"name": "@off", "value": offset},
                {"name": "@lim", "value": limit},
            ],
            partition_key=user_id,
        )
    )
    sessions = [
        {
            "session_id": s["session_id"],
            "user_id": s["user_id"],
            "title": s.get("title", ""),
            "created_at": s["created_at"],
            "updated_at": s["updated_at"],
            "message_count": len(s.get("messages", [])),
        }
        for s in results
    ]
    return {"sessions": sessions}


@router.get("/{session_id}")
async def get_session(
    user_id: str,
    session_id: str,
    current_user: dict = Depends(verify_user_access),
):
    """Load a session with full chat history. Requires authentication."""
    try:
        doc = sessions_container.read_item(item=session_id, partition_key=user_id)
    except CosmosResourceNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": doc["session_id"],
        "user_id": doc["user_id"],
        "title": doc.get("title", ""),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "messages": doc.get("messages", []),
    }


@router.post("")
async def create_session(
    user_id: str,
    body: SessionCreate = SessionCreate(),
    current_user: dict = Depends(verify_user_access),
):
    """Create a new session. Requires authentication."""
    session_id = f"session_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        "id": session_id,
        "session_id": session_id,
        "user_id": user_id,
        "title": body.title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    sessions_container.create_item(doc)
    return {
        "session_id": session_id,
        "user_id": user_id,
        "title": body.title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }


@router.patch("/{session_id}")
async def update_session(
    user_id: str,
    session_id: str,
    body: SessionUpdate,
    current_user: dict = Depends(verify_user_access),
):
    """Update session (append messages, update title). Requires authentication."""
    try:
        doc = sessions_container.read_item(item=session_id, partition_key=user_id)
    except CosmosResourceNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    if body.title is not None:
        doc["title"] = body.title

    if body.messages is not None:
        doc["messages"] = [m.model_dump() for m in body.messages]

    doc["updated_at"] = datetime.now(timezone.utc).isoformat()
    sessions_container.upsert_item(doc)
    return {
        "session_id": doc["session_id"],
        "user_id": doc["user_id"],
        "title": doc.get("title", ""),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "messages": doc.get("messages", []),
    }


@router.post("/{session_id}/messages")
async def append_message(
    user_id: str,
    session_id: str,
    body: MessageAppend,
    current_user: dict = Depends(verify_user_access),
):
    """Append a single message to a session's history. Requires authentication."""
    try:
        doc = sessions_container.read_item(item=session_id, partition_key=user_id)
    except CosmosResourceNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")

    doc.setdefault("messages", []).append({"role": body.role, "content": body.content})
    doc["updated_at"] = datetime.now(timezone.utc).isoformat()
    sessions_container.upsert_item(doc)
    return {
        "status": "ok",
        "message_count": len(doc["messages"]),
        "updated_at": doc["updated_at"],
    }


@router.delete("/{session_id}")
async def delete_session(
    user_id: str,
    session_id: str,
    current_user: dict = Depends(verify_user_access),
):
    """Delete a session. Requires authentication."""
    try:
        sessions_container.delete_item(item=session_id, partition_key=user_id)
    except CosmosResourceNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "deleted"}
