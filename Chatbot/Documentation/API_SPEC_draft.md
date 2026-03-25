# AirAware Chatbot – API Specification & Data Requirements

This document describes all API calls and data structures needed for the AirAware plant classifier and allergy consultant. Data is user-scoped: all Cosmos DB calls require `user_id` from the logged-in user.

---

## Authentication & Registration

### `POST /auth/register`

Create a new user account. Unauthenticated.

**Request body:**
| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `email` | string | Yes | Unique, used for login |
| `password` | string | Yes | Min length, complexity rules |
| `name` | string | Optional | Display name |

**Response:**
```json
{
  "user_id": "user_abc123",
  "email": "ivan@example.com",
  "name": "Ivan",
  "created_at": "2025-03-09T14:00:00Z"
}
```

---

### `POST /auth/login`

Authenticate and receive tokens. Unauthenticated.

**Request body:**
| Field | Type | Required |
|-------|------|----------|
| `email` | string | Yes |
| `password` | string | Yes |

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "expires_in": 3600,
  "user": {
    "user_id": "user_abc123",
    "email": "ivan@example.com",
    "name": "Ivan"
  }
}
```

---

### `POST /auth/refresh`

Refresh access token when expired. Uses refresh token.

**Request body:**
| Field | Type |
|-------|------|
| `refresh_token` | string |

**Response:** Same as login (new `access_token`, `refresh_token`, `expires_in`, `user`).

---

### `GET /auth/me`

Get current user from token. Optional convenience endpoint.

**Auth:** Required (`Authorization: Bearer <access_token>`).

**Response:** Same user object as in login response.

---

### Token Usage

All protected endpoints expect:
```
Authorization: Bearer <access_token>
```

**Backend:** Validate JWT, extract `user_id` (or `sub`) from claims. For `/users/{user_id}/...` endpoints, reject if path `user_id` does not match token.

**JWT claims (minimum):**
```json
{
  "sub": "user_abc123",
  "email": "ivan@example.com",
  "exp": 1731070800,
  "iat": 1731067200
}
```

Use `sub` as `user_id` for all user-scoped calls.

---

### Azure Options

| Option | Use case |
|--------|----------|
| **Azure AD B2C** | Social login (Google, Microsoft), MFA, password reset, user flows |
| **Azure AD** | Enterprise / Microsoft 365 users |
| **Custom (Cosmos DB + JWT)** | Simple email/password, full control |

---

### Security Notes

- HTTPS only
- Hash passwords (bcrypt, Argon2)
- Short-lived access tokens (15–60 min)
- Refresh tokens for longer sessions
- Validate `user_id` in path against token on every request
- Rate limit login/register

---

## Architecture Overview

| Data | Storage | Purpose |
|------|---------|---------|
| User profile | Cosmos DB | User context (name, preferences) |
| Conditions + Allergies | Cosmos DB | User health conditions and plant-specific allergies |
| Images | Blob Storage | Plant images uploaded for identification |
| Sessions (chat history) | Cosmos DB | ChatGPT-style conversation persistence |
| Plant knowledge | Azure AI Search (RAG) | Plant allergen info, peak season, allergy relevance |

---

## 1. User Profile (Cosmos DB)

### `GET /users/{user_id}`

Fetch user profile for the logged-in user.

**Auth:** Required. `user_id` in path must match authenticated user.

**Response:**
```json
{
  "user_id": "user_01",
  "name": "Ivan",
  "created_at": "2025-03-06T10:00:00Z",
  "updated_at": "2025-03-06T12:30:00Z"
}
```

> **Note:** This schema is not final. User preferences are not yet defined and may be added later (e.g. notification settings, units, language).

**Used by:** `_get_user_data(user_id)` – user context, name display.

---

## 2. Conditions & Allergies (Cosmos DB)

### `GET /users/{user_id}/conditions`

Fetch conditions and allergies for the logged-in user.

**Auth:** Required.

**Response:**
```json
{
  "conditions": [
    {
      "type": "asthma",
      "description": "User has asthma, triggered by pollen and exercise",
      "severity": "moderate",
      "notes": "",
      "recorded_at": "2025-03-06T10:30:00Z"
    }
  ],
  "allergies": [
    {
      "plant_identification": "ragweed",
      "symptoms_reported": ["sneezing", "temperature"],
      "severity": "moderate",
      "notes": "User reports sneezing after exposure.",
      "recorded_at": "2025-03-06T11:15:00Z",
      "image_id": "optional-uuid"
    }
  ]
}
```

**Used by:** `_get_allergy_records(user_id)` – uses the `allergies` array.

---

### `POST /users/{user_id}/conditions/allergies`

Add or update an allergy record (e.g. when user reports symptoms).

**Auth:** Required.

**Request body:**
```json
{
  "plant_identification": "ragweed",
  "symptoms_reported": ["sneezing", "itching"],
  "severity": "moderate",
  "notes": "optional notes",
  "image_id": "optional-if-from-image"
}
```

**Response:** Success confirmation (e.g. `{"status": "ok"}` or the saved record).

**Note:** The agent merges allergies by plant (one record per plant). Backend can either merge server-side or accept merged payloads and upsert by `plant_identification`.

**Used by:** `_save_allergy_record(data)` – called from `classify_allergy_feedback` tool.

---

### `POST /users/{user_id}/conditions` 

Add or update a general health condition (asthma, COPD, hay_fever, etc.). Not used by current plant_analysis.py but supported by DATA_STRUCTURE for future use.

**Auth:** Required.

**Request body:**
```json
{
  "type": "asthma",
  "description": "Triggered by pollen and exercise",
  "severity": "moderate",
  "notes": ""
}
```

---

## 3. Images (Blob Storage)

### `POST /users/{user_id}/images`

Upload a plant image. Used when user uploads an image for identification or allergy check.

**Auth:** Required.

**Request:** `multipart/form-data` with `file` (image bytes) or `Content-Type: image/jpeg` with raw body.

**Response:**
```json
{
  "image_id": "uuid-abc123",
  "url": "https://...",
  "created_at": "2025-03-09T14:00:00Z"
}
```

**Used by:** `save_picture(image_bytes, image_path)` – called when user provides an image (plant_analysis.py line 1889). Store with naming `{uuid}.jpg` or `{uuid}.png` per DATA_STRUCTURE. Can link `image_id` to allergy records via `image_id` field when user reports symptoms from that image.

---

## 4. Sessions – ChatGPT-Style Chat History (Cosmos DB)

Sessions store conversation history per user. Each session is a thread the user can open, continue, or switch between.

### `GET /users/{user_id}/sessions`

List sessions for the user (for sidebar / session picker).

**Auth:** Required.

**Query params (optional):**
- `limit` – max sessions to return (default: 20)
- `offset` – pagination

**Response:**
```json
{
  "sessions": [
    {
      "session_id": "session_01",
      "user_id": "user_01",
      "title": "Plant allergy check",
      "created_at": "2025-03-06T10:00:00Z",
      "updated_at": "2025-03-06T12:45:00Z",
      "message_count": 8
    }
  ]
}
```

**Used by:** Session list / sidebar UI.

---

### `GET /users/{user_id}/sessions/{session_id}`

Load a session with full chat history (like opening a ChatGPT thread).

**Auth:** Required.

**Response:**
```json
{
  "session_id": "session_01",
  "user_id": "user_01",
  "title": "Plant allergy check",
  "created_at": "2025-03-06T10:00:00Z",
  "updated_at": "2025-03-06T12:45:00Z",
  "messages": [
    {"role": "human", "content": "my name is Ivan"},
    {"role": "assistant", "content": "Hello Ivan! How can I assist you today?"},
    {"role": "human", "content": "flower_02.jpg could I be allergic to this?"},
    {"role": "assistant", "content": "Yes, you have recorded allergies to ragweed..."}
  ]
}
```

**Message format:** Compatible with LangChain `HumanMessage` / `AIMessage`:
- `role`: `"human"` | `"assistant"`
- `content`: string (text only; images handled separately)

**Used by:** `analyze(chat_history=...)` – pass `messages` as `chat_history`.

---

### `POST /users/{user_id}/sessions`

Create a new session.

**Auth:** Required.

**Request body (optional):**
```json
{
  "title": "New chat"
}
```

**Response:**
```json
{
  "session_id": "session_abc123",
  "user_id": "user_01",
  "title": "New chat",
  "created_at": "2025-03-09T14:00:00Z",
  "updated_at": "2025-03-09T14:00:00Z",
  "messages": []
}
```

**Used by:** "New chat" button.

---

### `PATCH /users/{user_id}/sessions/{session_id}`

Update session (append messages, update title, `updated_at`).

**Auth:** Required.

**Request body:**
```json
{
  "messages": [
    {"role": "human", "content": "What plant is this?"},
    {"role": "assistant", "content": "This appears to be a tulip..."}
  ],
  "title": "Plant identification"
}
```

- `messages`: full array (replace) or delta (append) – define contract with backend.
- `title`: optional; can be auto-generated from first user message.

**Used by:** After each agent response – append new human + assistant messages.

---

### `DELETE /users/{user_id}/sessions/{session_id}`

Delete a session.

**Auth:** Required.

**Used by:** "Delete chat" in UI.

---

## 5. Plant Knowledge (Azure AI Search RAG)

### `POST /plant-knowledge/search`

Semantic search for plant allergen info.

**Auth:** Optional (internal or shared).

**Request body:**
```json
{
  "query": "ragweed",
  "top_k": 3
}
```

**Response shape (agent expects):**
```json
{
  "results": [
    {
      "plant_identification": "ragweed",
      "allergy_relevance": "Common allergen, high pollen producer.",
      "peak_season": "Late summer to fall (August–October)."
    }
  ]
}
```

If multiple results, agent uses top hit or merges. Return `null` if no match.

**Used by:** `_get_plant_knowledge(plant_name)` – replaces `plant_knowledge.json` lookup. Also used when vision fails (replaces `plant_identification_fallback.json`).

---

## 6. Azure AI Search Index – Plant Knowledge

Index documents should include at least:

| Field | Type | Searchable |
|-------|------|------------|
| `plant_identification` | string | Yes |
| `allergy_relevance` | string | Yes |
| `peak_season` | string | Yes |

Use semantic search so queries like `"ambrosia"` or `"common ragweed"` match `"ragweed"` and similar variants.

---

## 7. Session Flow (ChatGPT-Style)

1. **User opens app** → `GET /users/{user_id}/sessions` → show session list.
2. **User selects session** → `GET /users/{user_id}/sessions/{session_id}` → load `messages` and pass to `analyze(chat_history=messages)`.
3. **User sends message** → `analyze()` runs → returns response.
4. **After response** → `PATCH /users/{user_id}/sessions/{session_id}` with new messages appended.
5. **New chat** → `POST /users/{user_id}/sessions` → create new session.

---

## 8. API Summary Table

| # | Endpoint | Method | Auth | Purpose |
|---|----------|--------|------|---------|
| 0a | `/auth/register` | POST | No | Create account |
| 0b | `/auth/login` | POST | No | Get tokens |
| 0c | `/auth/refresh` | POST | No (refresh token) | Refresh access token |
| 0d | `/auth/me` | GET | Yes | Current user |
| 1 | `/users/{user_id}` | GET | Yes | User profile |
| 2 | `/users/{user_id}/conditions` | GET | Yes | Conditions + allergies |
| 3 | `/users/{user_id}/conditions/allergies` | POST | Yes | Add/update allergy record |
| 4 | `/users/{user_id}/conditions` | POST | Optional | Add general condition (future) |
| 5 | `/users/{user_id}/images` | POST | Yes | Upload plant image |
| 6 | `/users/{user_id}/sessions` | GET | Yes | List sessions |
| 7 | `/users/{user_id}/sessions` | POST | Yes | Create session |
| 8 | `/users/{user_id}/sessions/{session_id}` | GET | Yes | Load session + messages |
| 9 | `/users/{user_id}/sessions/{session_id}` | PATCH | Yes | Update session (append messages) |
| 10 | `/users/{user_id}/sessions/{session_id}` | DELETE | Yes | Delete session |
| 11 | `/plant-knowledge/search` | POST | Optional | RAG search for plant info |

---

## 9. Integration Points in `plant_analysis.py`

| Function | Current | Replace with |
|----------|---------|--------------|
| `_get_user_data(user_id)` | `dummy_json/user.json` | `GET /users/{user_id}` |
| `_get_allergy_records(user_id)` | `dummy_json/allergies.json` | `GET /users/{user_id}/conditions` → `allergies` |
| `_save_allergy_record(data)` | Append to JSON | `POST /users/{user_id}/conditions/allergies` |
| `_get_plant_knowledge(plant_name)` | `dummy_json/plant_knowledge.json` | `POST /plant-knowledge/search` |
| `_get_dummy_plant_identification()` | `plant_identification_fallback.json` | Remove; use RAG search or explicit "unknown" |
| `save_picture(image_bytes, path)` | `print("image_saved")` | `POST /users/{user_id}/images` |
| Session load | N/A | `GET /users/{user_id}/sessions/{session_id}` → `chat_history` |
| Session save | N/A | `PATCH /users/{user_id}/sessions/{session_id}` after each turn |

---

## 10. Cosmos DB Partitioning

**Partition key:** `user_id`

- All user data (profile, conditions, sessions) in same partition.
- Efficient for user-scoped queries.
- Sessions can be sub-documents or separate documents with `user_id` as partition key.

---

## 11. Removed / Deprecated

- `plant_identification_fallback.json` – use plant knowledge RAG when vision fails.
- Local JSON files: `user.json`, `allergies.json`, `plant_knowledge.json`.

---

## 12. Future / External APIs (not user data)

These are referenced by `plant_analysis.py` but are not user-scoped backend APIs:

- **Pollutant agent** – Needs external air quality API (e.g. PM2.5, AQI). Backend or agent calls external service.
- **Forecast agent** – Needs weather/pollen forecast API. Backend or agent calls external service.
