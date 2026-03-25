from fastapi import APIRouter, HTTPException, Depends

from database import users_container
from models import UserResponse
from auth_utils import verify_user_access

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(user_id: str, current_user: dict = Depends(verify_user_access)):
    """Get user profile. Requires authentication and user_id must match token."""
    results = list(
        users_container.query_items(
            query="SELECT * FROM c WHERE c.user_id = @uid",
            parameters=[{"name": "@uid", "value": user_id}],
            enable_cross_partition_query=True,
        )
    )

    if not results:
        try:
            uid_int = user_id
            results = list(
                users_container.query_items(
                    query="SELECT * FROM c WHERE c.user_id = @uid",
                    parameters=[{"name": "@uid", "value": uid_int}],
                    enable_cross_partition_query=True,
                )
            )
        except ValueError:
            pass

    if not results:
        raise HTTPException(status_code=404, detail="User not found")

    doc = results[0]
    return UserResponse(
        user_id=doc["user_id"],
        email=doc.get("email", ""),
        name=doc.get("name"),
        created_at=doc.get("created_at", ""),
        updated_at=doc.get("updated_at"),
    )
