# Plant Classifier and Allergy Consultant – Data Structure

This document describes the data layout the LangGraph agent (plant classification, allergy and condition guidance) expects for user data persistence. It covers both plant-specific allergies and general conditions (e.g. asthma, respiratory issues).

## Directory Structure

Images are stored in **Blob Storage** (see API_SPEC_draft.md). Cosmos DB holds:

```
root/
└── users/
    └── user_01/
        ├── user_01.json
        ├── conditions.json
        └── sessions/
            └── session_01.json
```

---

## Schema

### `users/<user_id>/user_<user_id>.json`

User profile and preferences.

> **Note:** This schema is a draft. User preferences are not yet defined and may change (e.g. notification settings, units, language).

| Field | Type | Description |
|-------|------|-------------|
| `user_id` | string | Unique user identifier (e.g. `user_01`) |
| `name` | string | Display name (e.g. from "my name is Ivan") |
| `created_at` | string (ISO 8601) | Account creation timestamp |
| `updated_at` | string (ISO 8601) | Last profile update |

**Example:**
```json
{
  "user_id": "user_01",
  "name": "Ivan",
  "created_at": "2025-03-06T10:00:00Z",
  "updated_at": "2025-03-06T12:30:00Z"
}
```

---

### `users/<user_id>/conditions.json`

User's health conditions and allergies. Covers both plant-specific allergies and general conditions (e.g. asthma, respiratory issues). Used when the user reports symptoms or shares health info.

**Structure:** Object with two arrays.

| Section | Description |
|---------|-------------|
| `conditions` | General conditions (asthma, COPD, etc.) — not tied to a specific plant |
| `allergies` | Plant-specific allergy records (trigger + symptoms) |

**`conditions`** — general health conditions:

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | Condition type (e.g. `"asthma"`, `"respiratory"`, `"hay_fever"`) |
| `description` | string | Brief description or user's wording |
| `severity` | string | `"mild"` \| `"moderate"` \| `"severe"` |
| `notes` | string | Optional notes |
| `recorded_at` | string (ISO 8601) | When recorded |

**`allergies`** — plant-triggered allergies:

| Field | Type | Description |
|-------|------|-------------|
| `plant_identification` | string | Plant name (common and/or scientific) |
| `symptoms_reported` | string[] | Symptoms (e.g. `["sneezing", "temperature"]`) |
| `severity` | string | `"mild"` \| `"moderate"` \| `"severe"` |
| `notes` | string | Optional interpretation (non-medical) |
| `recorded_at` | string (ISO 8601) | When the record was created |
| `image_id` | string (optional) | Reference to image in Blob Storage if applicable |

**Example:**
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
      "notes": "User reports sneezing and temperature after exposure.",
      "recorded_at": "2025-03-06T11:15:00Z"
    },
    {
      "plant_identification": "tulip",
      "symptoms_reported": ["sneezing", "itching"],
      "severity": "mild",
      "notes": "",
      "recorded_at": "2025-03-06T11:20:00Z"
    }
  ]
}
```

---

### `users/<user_id>/sessions/session_<id>.json`

Per-session conversation state. Used for:

- Chat history

| Field | Type | Description |
|-------|------|-------------|
| `session_id` | string | Unique session identifier |
| `user_id` | string | Owner of the session |
| `title` | string | Session title (e.g. from first message) |
| `created_at` | string (ISO 8601) | Session start |
| `updated_at` | string (ISO 8601) | Last activity |
| `messages` | array | Chat history (HumanMessage, AIMessage) |

**Example:**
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

---

## Agent Usage

| Component | Used by |
|-----------|---------|
| `user_01.json` | User context (name, preferences) — *draft schema* |
| `conditions.json` | `get_conditions` (or `get_allergy_records`), `classify_allergy_feedback`, `record_condition` — lists all conditions and allergies |
| `sessions/session_*.json` | Chat history |
| Images | Blob Storage (see API_SPEC_draft.md) — `save_picture`, image upload |


---

