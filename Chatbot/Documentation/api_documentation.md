# AirAware Cosmos DB API — Developer Guide

A FastAPI-based backend for the AirAware application, using **Azure Cosmos DB** for persistence and **Azure Blob Storage** for plant images. This API manages users, chat sessions, health conditions, allergies, and plant knowledge search.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [Configuration](#configuration)
5. [Installation & Running](#installation--running)
6. [API Endpoints](#api-endpoints)
7. [Data Models](#data-models)
8. [Database Structure](#database-structure)
9. [Azure Blob Storage](#azure-blob-storage)
10. [Security Notes](#security-notes)

---

## Overview

| Property | Value |
|----------|-------|
| **Framework** | FastAPI 0.135 |
| **Database** | Azure Cosmos DB (NoSQL) |
| **File Storage** | Azure Blob Storage |
| **Default Port** | 8000 |

The API provides:

- **User management** — Fetch user profiles by ID
- **Chat sessions** — Create, list, update, and delete conversation sessions per user
- **Conditions & allergies** — Store health conditions and plant allergies per user
- **Image uploads** — Upload plant images to Azure Blob Storage
- **Plant knowledge** — Placeholder for Azure AI Search RAG integration

---

## Architecture

```
cosmosDB/
├── app.py              # FastAPI app, CORS, router registration
├── config.py           # Environment variables (Cosmos, Blob, JWT)
├── database.py         # Cosmos DB client and container references
├── models.py           # Pydantic request/response schemas
├── routers/
│   ├── users.py        # GET /users/{user_id}
│   ├── sessions.py     # CRUD for /users/{user_id}/sessions
│   ├── conditions.py   # Conditions & allergies per user
│   ├── images.py       # Image upload to Blob Storage
│   └── plant_knowledge.py  # Plant search (placeholder)
├── requirements.txt
├── startup.sh          # Gunicorn production startup
└── README.md           # This guide
```

---

## Prerequisites

- **Python 3.10+**
- **Azure Cosmos DB** account with database `airaware-db` and containers:
  - `users`
  - `sessions`
  - `conditions`
- **Azure Blob Storage** account (for plant images)
- Optional: `.env` file in project root for overrides

---

## Configuration

Configuration is loaded from `config.py`, which reads from environment variables or a `.env` file in the **parent directory** (`team1-AirAware/.env`).

| Variable | Description | Default |
|----------|-------------|---------|
| `COSMOS_URI` | Cosmos DB endpoint URL | `https://airaware-team1-cosmos.documents.azure.com:443/` |
| `COSMOS_KEY` | Cosmos DB primary key | (see `config.py`) |
| `COSMOS_DB_NAME` | Database name | `airaware-db` |
| `connection_string` | Azure Blob Storage connection string | (see `config.py`) |
| `BLOB_CONTAINER_NAME` | Blob container for images | `plant-images` |
| `JWT_SECRET` | Secret for JWT tokens | `airaware-dev-secret-change-in-production` |
| `JWT_ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token TTL | `60` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL | `7` |

**Example `.env`** (in `team1-AirAware/.env`):

```env
COSMOS_URI=https://your-cosmos.documents.azure.com:443/
COSMOS_KEY=your-primary-key
COSMOS_DB_NAME=airaware-db
connection_string=DefaultEndpointsProtocol=https;AccountName=...
BLOB_CONTAINER_NAME=plant-images
JWT_SECRET=your-secure-secret
```

---

## Installation & Running

### 1. Install dependencies

```bash
cd cosmosDB
pip install -r requirements.txt
```

### 2. Local development (Uvicorn)

From the `cosmosDB` directory:

```bash
uvicorn app:app --reload
```

Or from the project root:

```bash
uvicorn cosmosDB.app:app --reload
```

The API will be available at **http://127.0.0.1:8000**.

### 3. Production (Gunicorn + Uvicorn workers)

On Linux/macOS or WSL:

```bash
cd cosmosDB
chmod +x startup.sh
./startup.sh
```

This binds to `0.0.0.0:8000` with 2 workers and a 120-second timeout.

### 4. Verify

```bash
curl http://127.0.0.1:8000/
# {"message":"AirAware API is running"}
```

---

## API Endpoints

### Root

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Health check; returns `{"message": "AirAware API is running"}` |

---

### Users

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/users/{user_id}` | Get user profile by ID |

**Response** (`UserResponse`):

```json
{
  "user_id": "string",
  "email": "string",
  "name": "string | null",
  "created_at": "string",
  "updated_at": "string | null"
}
```

**Errors:** `404` — User not found

---

### Sessions (Chat History)

All session endpoints are scoped by `user_id`.

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/users/{user_id}/sessions` | List sessions (paginated) |
| `GET` | `/users/{user_id}/sessions/{session_id}` | Get a single session with messages |
| `POST` | `/users/{user_id}/sessions` | Create a new session |
| `PATCH` | `/users/{user_id}/sessions/{session_id}` | Update session (title, messages) |
| `DELETE` | `/users/{user_id}/sessions/{session_id}` | Delete a session |

#### List sessions

**Query parameters:**

- `limit` (default: 20, range: 1–100)
- `offset` (default: 0)

**Response:**

```json
{
  "sessions": [
    {
      "session_id": "session_abc123",
      "user_id": "user123",
      "title": "New chat",
      "created_at": "2024-01-15T10:00:00.000Z",
      "updated_at": "2024-01-15T10:30:00.000Z",
      "message_count": 12
    }
  ]
}
```

#### Create session

**Request body** (`SessionCreate`):

```json
{
  "title": "New chat"
}
```

#### Update session

**Request body** (`SessionUpdate`):

```json
{
  "messages": [
    { "role": "human", "content": "What plant is this?" },
    { "role": "assistant", "content": "This appears to be a Monstera..." }
  ],
  "title": "Plant identification chat"
}
```

---

### Conditions & Allergies

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/users/{user_id}/conditions` | Get all conditions and allergies |
| `POST` | `/users/{user_id}/conditions` | Add a health condition |
| `POST` | `/users/{user_id}/conditions/allergies` | Add or update a plant allergy |

#### Add condition

**Request body** (`ConditionCreate`):

```json
{
  "type": "asthma",
  "description": "Mild, controlled",
  "severity": "mild",
  "notes": "Uses inhaler as needed"
}
```

#### Add allergy

**Request body** (`AllergyCreate`):

```json
{
  "plant_identification": "poison ivy",
  "symptoms_reported": ["itching", "rash"],
  "severity": "moderate",
  "notes": "Avoid contact",
  "image_id": "abc123"
}
```

If an allergy for the same `plant_identification` already exists, it is updated (symptoms merged, severity/notes overwritten).

---

### Images

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/users/{user_id}/images` | Upload a plant image |

**Request:** `multipart/form-data` with `file` (JPEG, PNG, or WebP)

**Response:**

```json
{
  "image_id": "a1b2c3d4e5f6",
  "url": "https://...blob.core.windows.net/plant-images/user123/a1b2c3d4e5f6.jpg",
  "created_at": "2024-01-15T10:00:00.000Z"
}
```

**Errors:** `400` — Unsupported file type (only JPEG, PNG, WebP allowed)

Images are stored in Azure Blob Storage under `{user_id}/{image_id}.{ext}`.

---

### Plant Knowledge

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/plant-knowledge/search` | Semantic search (placeholder) |

**Request body** (`PlantSearchRequest`):

```json
{
  "query": "toxic plants for cats",
  "top_k": 3
}
```

**Response (current):**

```json
{
  "results": []
}
```

This endpoint is a **placeholder** for future Azure AI Search RAG integration. It currently returns an empty result set.

---

## Data Models

### UserResponse

| Field | Type | Description |
|-------|------|-------------|
| `user_id` | `str` | User identifier |
| `email` | `str` | Email address |
| `name` | `str \| null` | Display name |
| `created_at` | `str` | ISO 8601 timestamp |
| `updated_at` | `str \| null` | Last update timestamp |

### ConditionCreate

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `type` | `str` | — | Condition type (e.g. asthma) |
| `description` | `str \| null` | `null` | Description |
| `severity` | `str \| null` | `"mild"` | Severity level |
| `notes` | `str \| null` | `""` | Additional notes |

### AllergyCreate

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `plant_identification` | `str` | — | Plant name or ID |
| `symptoms_reported` | `list[str]` | `[]` | Reported symptoms |
| `severity` | `str \| null` | `"mild"` | Severity |
| `notes` | `str \| null` | `""` | Notes |
| `image_id` | `str \| null` | `null` | Optional linked image ID |

### MessageItem

| Field | Type | Description |
|-------|------|-------------|
| `role` | `str` | `"human"` or `"assistant"` |
| `content` | `str` | Message text |

### SessionCreate / SessionUpdate

- **SessionCreate:** `title` (optional, default `"New chat"`)
- **SessionUpdate:** `messages` (optional), `title` (optional)

### PlantSearchRequest

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `query` | `str` | — | Search query |
| `top_k` | `int` | `3` | Max number of results |

---

## Database Structure

### Cosmos DB Containers

| Container | Partition Key | Purpose |
|-----------|---------------|---------|
| `users` | (varies) | User profiles |
| `sessions` | `user_id` | Chat sessions per user |
| `conditions` | `user_id` | Conditions and allergies per user |

### Document Shapes

**Users** — Documents keyed by `user_id` with `email`, `name`, `created_at`, `updated_at`.

**Sessions** — Each document has:

- `id`, `session_id` — Same value (e.g. `session_abc123`)
- `user_id` — Partition key
- `title` — Session title
- `created_at`, `updated_at` — ISO 8601 timestamps
- `messages` — Array of `{role, content}` objects

**Conditions** — One document per user (`id` = `user_id`):

- `conditions` — Array of condition entries
- `allergies` — Array of allergy entries (keyed by `plant_identification`)

---

## Azure Blob Storage

- **Container:** `plant-images` (or `BLOB_CONTAINER_NAME`)
- **Path pattern:** `{user_id}/{image_id}.{ext}`
- **Supported formats:** JPEG, PNG, WebP

The container is created automatically on first upload if it does not exist.

---

## Security Notes

1. **JWT** — `JWT_SECRET`, `COSMOS_KEY`, and `connection_string` are sensitive. Do not commit them; use `.env` or secure secret management.
2. **CORS** — The API allows all origins (`allow_origins=["*"]`). Restrict this in production.
3. **Authentication** — The current API does not enforce authentication on endpoints. JWT configuration exists for future use; consider adding dependency injection for protected routes.
4. **Defaults** — `config.py` contains fallback credentials for development. Override them in production.

---

## Quick Reference

| Resource | URL |
|----------|-----|
| API root | `http://127.0.0.1:8000/` |
| Swagger UI | `http://127.0.0.1:8000/docs` |
| ReDoc | `http://127.0.0.1:8000/redoc` |

*Swagger UI and ReDoc are enabled by default in FastAPI.*
