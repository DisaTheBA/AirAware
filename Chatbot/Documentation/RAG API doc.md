# Plant Knowledge API — Spec for Backend Teammate

This document describes the API endpoints needed for plant knowledge (RAG search + Cosmos DB updates). The chatbot will call these instead of using Azure AI Search and Cosmos DB directly.

---

## Table of Contents

1. [Overview](#overview)
2. [Azure Resources Required](#azure-resources-required)
3. [Endpoint 1: RAG Search](#endpoint-1-rag-search)
4. [Endpoint 2: Add/Update Plant in Cosmos](#endpoint-2-addupdate-plant-in-cosmos)
5. [How the Chatbot Calls These](#how-the-chatbot-calls-these)
6. [Reference: Current Implementation](#reference-current-implementation)

---

## Overview

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/plant-knowledge/search` | POST | Search plant allergy info via Azure AI Search (RAG) |
| `/plant-knowledge` | POST | Add or update a plant document in Cosmos DB |

The chatbot flow:
1. User asks about a plant (e.g. "Am I allergic to yucca?")
2. Chatbot calls **POST /plant-knowledge/search** with the plant name
3. If no results → chatbot uses LLM to generate plant info → calls **POST /plant-knowledge** to save it
4. Cosmos DB is the source of truth; an indexer syncs it to Azure AI Search for future searches

---

## Azure Resources Required

### 1. Azure AI Search

| Resource | Value | Notes |
|----------|-------|------|
| **Service** | Azure AI Search (e.g. `ai-search-academy`) | Create in Azure Portal |
| **Index** | `plantknowledgerag` | RAG index with vector + keyword search |
| **Index fields** | `chunk_id`, `parent_id`, `chunk`, `id`, `allergy_relevance`, `peak_season`, `symptoms`, `text_vector` | Must include these for chatbot |
| **Indexer** | Syncs from Cosmos DB → Search | Runs on schedule or on-demand |

**Index schema (RAG):** The index is populated by an indexer that reads from Cosmos DB `plant_knowledge` container. Documents are chunked; each chunk has `id`, `chunk` (plant name), `allergy_relevance`, `peak_season`, `symptoms`. The chatbot uses **keyword search** (not semantic) — `search_text` with `select` for the fields above.

**Env vars for Search:**
- `AZURE_SEARCH_ENDPOINT` — e.g. `https://YOUR-SERVICE.search.windows.net`
- `AZURE_SEARCH_KEY` — Admin key from Keys blade
- `AZURE_SEARCH_INDEX` — `plantknowledgerag`

### 2. Cosmos DB

| Resource | Value | Notes |
|----------|-------|------|
| **Database** | `airaware-db` | Same as existing API |
| **Container** | `plant_knowledge` | Partition key: `/id` or as configured |
| **Document shape** | See below | One document per plant (or per id) |

**Document shape (plant_knowledge container):**

```json
{
  "id": "ragweed",
  "plant_identification": "Ragweed (Ambrosia)",
  "allergy_relevance": "Major allergen. One of the most common causes of hay fever.",
  "peak_season": "Late summer to fall (August–October).",
  "symptoms": "sneezing, runny nose, itchy eyes, congestion, fatigue, itchy throat"
}
```

- `id` — Short slug (e.g. `ragweed`, `japanese-cherry`). Unique per document.
- `plant_identification` — "Common Name (Latin name)" format
- `allergy_relevance` — 1–2 sentences
- `peak_season` — When it triggers allergies
- `symptoms` — Comma-separated string

**Indexer:** Cosmos DB → Azure AI Search indexer must be configured so new/updated documents in `plant_knowledge` are indexed. The indexer may need to run after a POST to `/plant-knowledge` before the new plant appears in search (or use on-demand indexing if supported).

---

## Endpoint 1: RAG Search

### `POST /plant-knowledge/search`

**Purpose:** Search plant allergy knowledge via Azure AI Search. Returns matching plants with allergy info.

**Request body:**

```json
{
  "query": "ragweed",
  "top_k": 5
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `query` | string | — | Plant name or search term (e.g. "ragweed", "Tulip (Tulipa)") |
| `top_k` | int | 5 | Max number of results to return |

**Response (success):**

```json
{
  "results": [
    {
      "plant_identification": "Ragweed (Ambrosia)",
      "allergy_relevance": "Major allergen. One of the most common causes of hay fever.",
      "peak_season": "Late summer to fall (August–October).",
      "symptoms": "sneezing, runny nose, itchy eyes, congestion, fatigue, itchy throat"
    }
  ]
}
```

**Response (no results):**

```json
{
  "results": []
}
```

**Implementation notes:**
- Use Azure AI Search SDK: `SearchClient.search(search_text=query, select=["id", "chunk", "allergy_relevance", "peak_season", "symptoms"], top=top_k)`
- Map `chunk` → `plant_identification` (chunk contains the plant name)
- Deduplicate by `id` if multiple chunks per plant
- Use **keyword search** (simple/full), not semantic — our index uses `plantknowledgerag` without semantic config

---

## Endpoint 2: Add/Update Plant in Cosmos

### `POST /plant-knowledge`

**Purpose:** Add or upsert a plant document in Cosmos DB `plant_knowledge` container. Used when the chatbot's LLM generates info for a plant not in the index.

**Request body:**

```json
{
  "id": "yucca",
  "plant_identification": "Yucca (Yucca)",
  "allergy_relevance": "Low to moderate allergen. Pollen can trigger reactions in sensitive individuals.",
  "peak_season": "Summer (June–August).",
  "symptoms": "sneezing, irritation"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `id` | string | Yes | Short slug (e.g. `yucca`, `japanese-cherry`) |
| `plant_identification` | string | Yes | "Common Name (Latin name)" |
| `allergy_relevance` | string | Yes | 1–2 sentences on allergy potential |
| `peak_season` | string | Yes | When it triggers allergies |
| `symptoms` | string | No | Comma-separated symptoms |

**Response (success):**

```json
{
  "status": "ok",
  "id": "yucca"
}
```

**Response (error):**

```json
{
  "status": "error",
  "message": "Document has no id"
}
```

**Implementation notes:**
- Upsert to Cosmos DB `plant_knowledge` container
- Use `container.upsert_item(doc)`
- After upsert, the indexer will sync to Azure AI Search (may be delayed)

---

## How the Chatbot Calls These

### RAG Search

**Current (direct):** Chatbot calls `search_plant_knowledge(plant_name)` which uses Azure Search SDK directly.

**After API:** Chatbot will call:

```http
POST http://127.0.0.1:8000/plant-knowledge/search
Content-Type: application/json

{"query": "ragweed", "top_k": 5}
```

And use `response.results` — first result is the top match.

### Add Plant

**Current (direct):** Chatbot calls `_add_plant_to_cosmos(doc)` which uses Cosmos SDK directly.

**After API:** Chatbot will call:

```http
POST http://127.0.0.1:8000/plant-knowledge
Content-Type: application/json

{
  "id": "yucca",
  "plant_identification": "Yucca (Yucca)",
  "allergy_relevance": "...",
  "peak_season": "...",
  "symptoms": "..."
}
```

---

## Reference: Current Implementation

### RAG Search (Python — for reference)

```python
# scripts/search_plant_knowledge.py
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential

client = SearchClient(endpoint, "plantknowledgerag", AzureKeyCredential(key))
results = client.search(
    search_text=plant_name,
    select=["id", "chunk", "allergy_relevance", "peak_season", "symptoms"],
    top=5,
)
# Map: chunk → plant_identification, dedupe by id
```

### Add to Cosmos (Python — for reference)

```python
# plant_analysis.py _add_plant_to_cosmos
from azure.cosmos import CosmosClient

client = CosmosClient(endpoint, key)
container = client.get_database_client("AirAware").get_container_client("plant_knowledge")
container.upsert_item({
    "id": doc["id"],
    "plant_identification": doc["plant_identification"],
    "allergy_relevance": doc["allergy_relevance"],
    "peak_season": doc["peak_season"],
    "symptoms": doc["symptoms"],
})
```

---

## Summary Checklist for Teammate

- [ ] **Azure AI Search:** Index `plantknowledgerag` with fields `id`, `chunk`, `allergy_relevance`, `peak_season`, `symptoms`
- [ ] **Cosmos DB:** Container `plant_knowledge` with document shape above
- [ ] **Indexer:** Cosmos DB `plant_knowledge` → Azure AI Search `plantknowledgerag`
- [ ] **POST /plant-knowledge/search:** Implement using Search SDK, return `{ results: [...] }`
- [ ] **POST /plant-knowledge:** Implement using Cosmos upsert, return `{ status: "ok", id: "..." }`
- [ ] **Config:** Add `AZURE_SEARCH_*` and `COSMOS_*` (or reuse existing) to API config
