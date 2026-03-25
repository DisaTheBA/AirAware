# Backend Overview (API, CosmosDB, Pipeline, Data Flow)

This document explains how the backend stack works end-to-end: authentication, data storage (Azure Blob + CosmosDB), scheduled ingestion, analytics, and how the chatbot uses persisted user “memory” (conditions + allergies).

## 1. High-level architecture

There are three major subsystems:

1. **AirAware API** (FastAPI, `api/`)
   - Serves air quality + weather + analytics endpoints for the UI and chatbot.
   - Serves the quiz game page and generates quiz questions.
   - Reads curated datasets stored in **Azure Blob Storage** as partitioned parquet.

2. **CosmosDB API** (FastAPI, `cosmosDB/`)
   - Stores per-user “memory”: `conditions` and `allergies`, plus user sessions and images.
   - Uses JWT verification to ensure users can only read/write their own documents.

3. **Data ingestion pipeline** (Azure Function Timer, `pipeline/`)
   - Periodically fetches upstream data (OpenWeather air pollution history + Open-Meteo weather).
   - Transforms into analytics-ready parquet.
   - Writes parquet into Azure Blob Storage for the AirAware API to serve.

The chatbot and UI do not talk to upstream providers directly. Instead they call your internal APIs.

## 2. Authentication and verification (CosmosDB API)

### 2.1 Token-based authentication

CosmosDB authentication is implemented in `cosmosDB/routers/auth.py`.

1. `POST /auth/register`
   - Creates a user document with a bcrypt password hash.
   - Issues an access token (short TTL) and a refresh token (long TTL).

2. `POST /auth/login`
   - Validates email + password.
   - Issues access + refresh tokens.

3. `POST /auth/refresh`
   - Validates refresh token claims and re-issues new tokens.

### 2.2 Authorization: user_id path verification

Every protected endpoint includes authorization verification via `verify_user_access` in:
- `cosmosDB/auth_utils.py`

`verify_user_access(user_id)` enforces:
- the JWT `sub` (subject) equals the `user_id` in the request path.
- otherwise the endpoint raises `403 Access denied`.

This is what prevents “write another user’s health data” attacks.

### 2.3 Request payload verification

CosmosDB routes accept typed request bodies using Pydantic models defined in:
- `cosmosDB/models.py`

For example:
- `ConditionCreate` for health conditions
- `AllergyCreate` for plant allergies

FastAPI validates the payload before the route runs, so your storage code receives structured, validated data.

## 3. CosmosDB schema and routes (per-user health memory)

CosmosDB uses a single “conditions document” per user in the `conditions` container.

### 3.1 Data model

In `cosmosDB/routers/conditions.py`, helper functions manage the per-user document:
- `_find_doc(user_id)` queries by `c.user_id`
- `_get_or_create_doc(user_id)` creates:
  - `id`: user_id
  - `user_id`: user_id
  - `conditions`: []
  - `allergies`: []

### 3.2 Health conditions endpoint

Prefix: `/users/{user_id}/conditions`

Routes in `cosmosDB/routers/conditions.py`:

1. `GET /users/{user_id}/conditions`
   - Returns:
     - `{"conditions": [...], "allergies": [...]}`.

2. `POST /users/{user_id}/conditions`
   - Appends a new entry into `doc["conditions"]`.
   - Each entry includes:
     - `type`
     - `description`
     - `severity`
     - `notes`
     - `recorded_at` (UTC ISO timestamp)

Request body shape is validated by `cosmosDB/models.py::ConditionCreate`:
```json
{
  "type": "string",
  "description": "string | null",
  "severity": "string (default: mild)",
  "notes": "string (default: '')"
}
```

### 3.3 Plant allergies endpoint

Prefix: `/users/{user_id}/conditions/allergies`

`POST /users/{user_id}/conditions/allergies` in `cosmosDB/routers/conditions.py`:
- Adds or updates an allergy entry keyed by `plant_identification`.
- Merges:
  - `symptoms_reported` (deduplicated)
  - `severity`, `notes`
- Updates `recorded_at`
- Optionally stores `image_id`

`AllergyCreate` in `cosmosDB/models.py` defines the validated payload.

### 3.4 Context endpoint (join health + environment context)

`GET /users/{user_id}/context` in `cosmosDB/routers/context.py` returns:
- user health profile (`conditions` + `allergies`) from CosmosDB
- air quality summary for the chosen locality from AirAware API
- current weather from AirAware API

This “single context call” is important for chatbot latency and simplifies agent prompts.

## 4. AirAware API: serving data from Blob Storage

The AirAware API is implemented in `api/` using FastAPI.

### 4.1 Storage layout: Hive-partitioned parquet

`api/main.py` documents the blob layout that the API expects:

- Monthly:
  - `air_quality/country={code}/locality={name}/parameter={pollutant}/year={YYYY}/data.parquet`
- Daily:
  - `air_quality/country={code}/locality={name}/parameter={pollutant}/year={YYYY}/month={MM}/daily.parquet`

The partition keys enable efficient reads and reduce scan cost.

### 4.2 Parquet reading helpers

Parquet IO and caching is centralized in `api/services/services.py`.

Key implementation points:
- `read_parquet(blob_path)` downloads parquet bytes and reads them with pandas.
- `try_read_parquet(blob_path)` returns an empty DataFrame when missing blobs occur.
- caching via:
  - `_download_parquet_bytes` (LRU cached parquet bytes)
  - blob listing (`list_blobs`)

### 4.3 Analytics computations

Analytics logic is organized as pure computations in:
- `api/analytics_services/analytics_services.py`

These services:
- label air quality status (Good / Moderate / Poor) using WHO guideline thresholds (`STATUS_THRESHOLDS`)
- compute trends/labels
- return plain JSON payloads for the UI and chatbot.

## 5. Ingestion pipeline: turning upstream data into parquet

Your ingestion pipeline lives in `pipeline/` and is designed to run on a schedule (Azure Function Timer).

### 5.1 Timer entry point

The Azure Function wrapper is in:
- `pipeline/function_app/function_app.py`

It calls ingestion functions like:
- `ingest_daily_incremental`
- `ingest_monthly_incremental`
- `ingest_weather`

### 5.2 Air quality ingestion

In `pipeline/ingest_to_azure.py`, the pipeline:
- fetches OpenWeather air pollution history (hourly)
- aggregates into monthly and daily summaries
- flattens into parquet rows that match the API’s expected schema
- uploads parquet to Azure Blob Storage using `upload_parquet()`

The raw fetching + aggregation helpers are in `pipeline/fetch_measurements.py`:
- `fetch_airquality_history(...)`
- conversions to monthly/daily aggregates

### 5.3 Weather ingestion

Weather ingestion is handled by:
- `pipeline/fetch_weather.py` (Open-Meteo current + forecast)
- `pipeline/ingest_to_azure.py` which uploads weather parquet snapshots

## 6. Chatbot memory and persistence integration

The chatbot (agent layer) persists user health memory via CosmosDB.

### 6.1 Conditions storage

Health conditions are stored by calling:
- `POST /users/{user_id}/conditions`

The route implementation lives in:
- `cosmosDB/routers/conditions.py`

and the payload is validated by:
- `cosmosDB/models.py::ConditionCreate`

### 6.2 Allergy storage

Plant allergy persistence is stored by calling:
- `POST /users/{user_id}/conditions/allergies`

The router upserts plant allergy entries keyed by `plant_identification`.

### 6.3 “Memory updated” UX

The chatbot layer returns consistent “success markers” (e.g., `Memory updated`) so the Streamlit frontend can show a notification badge.

The backend owner takeaway: persistence calls should reliably return a success text, and errors should be caught so the chat still returns a user-friendly response.

## 7. Game endpoints and integration

The quiz game is served by:
- AirAware API static mount at `/game` (see `api/main.py`)
- dynamic question generation at `GET /api/game/questions`

CosmosDB handles game scores in dedicated routers (see `cosmosDB/routers/game_scores.py`).

## 8. Debugging and verification checklist (backend-first)

When something doesn’t persist (conditions/allergies), verify:

1. **Router routing**
   - Does the chatbot send the message to the correct agent?

2. **Tool call availability**
   - Is the tool bound and invoked (LLM tool call)?

3. **HTTP request**
   - Confirm the server receives:
     - `POST /users/{user_id}/conditions`
     - or `POST /users/{user_id}/conditions/allergies`

4. **Auth**
   - Look for `401` (token expired) or `403` (user mismatch).

5. **Payload validation**
   - Look for `422` validation errors from Pydantic/FastAPI.

6. **Cosmos write**
   - Ensure the `conditions` container exists and the upsert/append executes without exceptions.

## 9. Where to look in the codebase (quick map)

### Authentication / verification
- `cosmosDB/routers/auth.py`
- `cosmosDB/auth_utils.py`

### Health memory (conditions/allergies)
- `cosmosDB/routers/conditions.py`
- `cosmosDB/models.py`

### Air data storage + API reads
- `pipeline/ingest_to_azure.py`
- `pipeline/fetch_measurements.py`
- `api/main.py` (blob layout documentation)
- `api/services/services.py` (parquet IO + caching)

### Analytics
- `api/analytics_services/analytics_services.py`

### Chatbot persistence endpoints usage
- `Chatbot/core.py` (helpers that call CosmosDB endpoints)
- `Chatbot/agents/plant_allergy.py` (tooling that triggers those writes)

