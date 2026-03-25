from pydantic import BaseModel, EmailStr, Field
from typing import Optional


# ── User ──

class UserResponse(BaseModel):
    user_id: str
    email: str = ""
    name: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None


# ── Authentication ──

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72, description="Password must be 8-72 characters")
    name: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    user: UserResponse

class UserInfoResponse(BaseModel):
    user_id: str
    email: str
    name: Optional[str] = None


# ── Conditions & Allergies ──

class ConditionCreate(BaseModel):
    type: str
    description: Optional[str] = None
    severity: Optional[str] = "mild"
    notes: Optional[str] = ""


class AllergyCreate(BaseModel):
    plant_identification: str
    symptoms_reported: list[str] = []
    severity: Optional[str] = "mild"
    notes: Optional[str] = ""
    image_id: Optional[str] = None


# ── Sessions ──

class MessageItem(BaseModel):
    role: str  # "human" | "assistant"
    content: str


class SessionCreate(BaseModel):
    title: Optional[str] = "New chat"


class SessionUpdate(BaseModel):
    messages: Optional[list[MessageItem]] = None
    title: Optional[str] = None


class MessageAppend(BaseModel):
    role: str
    content: str


# ── Plant Knowledge ──

class PlantSearchRequest(BaseModel):
    query: str
    top_k: int = 5


class PlantSearchResult(BaseModel):
    plant_identification: str
    allergy_relevance: Optional[str] = None
    peak_season: Optional[str] = None
    symptoms: Optional[str] = None


class PlantSearchResponse(BaseModel):
    results: list[PlantSearchResult]


class PlantKnowledgeCreate(BaseModel):
    id: str
    plant_identification: str
    allergy_relevance: str
    peak_season: str
    symptoms: Optional[str] = None


class PlantKnowledgeResponse(BaseModel):
    status: str
    id: str


class PlantKnowledgeErrorResponse(BaseModel):
    status: str
    message: str
