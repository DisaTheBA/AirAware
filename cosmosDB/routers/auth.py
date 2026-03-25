from datetime import datetime, timezone, timedelta
import uuid

from fastapi import APIRouter, HTTPException, status, Depends
from azure.core.exceptions import AzureError

from models import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
    UserInfoResponse,
)
from database import users_container
from auth_utils import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
)
from config import ACCESS_TOKEN_EXPIRE_MINUTES

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest):
    """
    Create a new user account.
    
    Returns access and refresh tokens along with user info.
    """
    existing = list(
        users_container.query_items(
            query="SELECT * FROM c WHERE c.email = @email",
            parameters=[{"name": "@email", "value": body.email}],
            enable_cross_partition_query=True,
        )
    )
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    user_id = f"user_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    
    user_doc = {
        "id": user_id,
        "user_id": user_id,
        "email": body.email,
        "password_hash": hash_password(body.password),
        "name": body.name,
        "created_at": now,
        "updated_at": now,
    }
    
    try:
        users_container.create_item(user_doc)
    except AzureError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create user: {str(e)}",
        )
    
    access_token = create_access_token(
        data={"sub": user_id, "email": body.email}
    )
    refresh_token = create_refresh_token(
        data={"sub": user_id, "email": body.email}
    )
    
    user_response = UserResponse(
        user_id=user_id,
        email=body.email,
        name=body.name,
        created_at=now,
        updated_at=now,
    )
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user_response,
    )


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest):
    """
    Authenticate and receive tokens.
    
    Returns access and refresh tokens along with user info.
    """
    results = list(
        users_container.query_items(
            query="SELECT * FROM c WHERE c.email = @email",
            parameters=[{"name": "@email", "value": body.email}],
            enable_cross_partition_query=True,
        )
    )
    
    if not results:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    user = results[0]
    
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    access_token = create_access_token(
        data={"sub": user["user_id"], "email": user["email"]}
    )
    refresh_token = create_refresh_token(
        data={"sub": user["user_id"], "email": user["email"]}
    )
    
    user_response = UserResponse(
        user_id=user["user_id"],
        email=user["email"],
        name=user.get("name"),
        created_at=user["created_at"],
        updated_at=user.get("updated_at"),
    )
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user_response,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshTokenRequest):
    """
    Refresh access token when expired.
    
    Uses refresh token to issue new access and refresh tokens.
    """
    try:
        payload = decode_token(body.refresh_token)
    except HTTPException:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    
    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not a refresh token",
        )
    
    user_id = payload.get("sub")
    email = payload.get("email")
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing subject",
        )
    
    results = list(
        users_container.query_items(
            query="SELECT * FROM c WHERE c.user_id = @uid",
            parameters=[{"name": "@uid", "value": user_id}],
            enable_cross_partition_query=True,
        )
    )
    
    if not results:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    
    user = results[0]
    
    access_token = create_access_token(
        data={"sub": user_id, "email": email}
    )
    new_refresh_token = create_refresh_token(
        data={"sub": user_id, "email": email}
    )
    
    user_response = UserResponse(
        user_id=user["user_id"],
        email=user["email"],
        name=user.get("name"),
        created_at=user["created_at"],
        updated_at=user.get("updated_at"),
    )
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user_response,
    )


@router.get("/me", response_model=UserInfoResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    """
    Get current user from token.
    
    Returns user info based on the authenticated token.
    """
    user_id = current_user["user_id"]
    
    results = list(
        users_container.query_items(
            query="SELECT * FROM c WHERE c.user_id = @uid",
            parameters=[{"name": "@uid", "value": user_id}],
            enable_cross_partition_query=True,
        )
    )
    
    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    user = results[0]
    
    return UserInfoResponse(
        user_id=user["user_id"],
        email=user["email"],
        name=user.get("name"),
    )
