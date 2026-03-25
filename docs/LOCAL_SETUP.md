# AirAware — Local Setup Guide

This guide explains how to run the two AirAware APIs locally, either **together** or **separately**.

| API | Directory | Entry point | Default port | Purpose |
|-----|-----------|-------------|--------------|---------|
| Air Quality & Weather | `api/` | `main:app` | **8000** | Historical & daily air quality (Azure Blob), live weather (Open-Meteo) |
| CosmosDB (Users) | `cosmosDB/` | `app:app` | **8001** | Users, sessions, conditions, allergies, plant images (Azure Cosmos DB) |

---

## Prerequisites

- **Python 3.11+** installed and available on your PATH
- A `.env` file in the project root with the required keys (see [Environment Variables](#environment-variables))

---

## Environment Variables

The root `.env` is loaded by both APIs. Required keys:

| Variable | Used by | Description |
|----------|---------|-------------|
| `connection_string` | Both | Azure Blob Storage connection string |
| `COSMOS_URI` | CosmosDB API | Cosmos DB account URI (falls back to a default in `cosmosDB/config.py`) |
| `COSMOS_KEY` | CosmosDB API | Cosmos DB primary key (falls back to a default in `cosmosDB/config.py`) |
| `COSMOS_DB_NAME` | CosmosDB API | Cosmos DB database name (defaults to `airaware-db`) |
| `OpenAQ_API_Key` | Pipeline | OpenAQ API key (not needed to run the APIs) |

> If you don't have a `.env` file, the CosmosDB API will still start using the defaults in `cosmosDB/config.py`.

---

## 1 — Running Both APIs Together

The simplest way. From the **project root**:

```bash
# Install dependencies (first time only)
pip install -r requirements.txt

# Start both APIs
python run.py
```

This launches:

| Service | URL | Docs |
|---------|-----|------|
| Air Quality & Weather API | http://localhost:8000 | http://localhost:8000/docs |
| CosmosDB API | http://localhost:8001 | http://localhost:8001/docs |

Press **Ctrl+C** to stop both servers.

---

## 2 — Running the Air Quality & Weather API Only

```bash
cd api

# Install dependencies (first time only)
pip install -r requirements.txt

# Start the server
uvicorn main:app --port 8000 --reload
```

| | |
|---|---|
| Base URL | http://localhost:8000 |
| Swagger docs | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| Health check | `GET /health` |

### Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Health check |
| `GET` | `/air-quality/localities` | Discover available country/locality/parameter combos |
| `GET` | `/air-quality/{country}/{locality}/summary` | All pollutants at a location with WHO comparison |
| `GET` | `/air-quality/{country}/{locality}/{parameter}/latest?months=3` | Latest N months of data (with WHO enrichment) |
| `GET` | `/air-quality/{country}/{locality}/{parameter}/daily/latest?days=14` | Latest N days of daily data |
| `GET` | `/air-quality/{country}/{locality}/{parameter}/{year}` | All months for a year |
| `GET` | `/air-quality/{country}/{locality}/{parameter}/range?start_year=X&end_year=Y` | Data across a year range |
| `GET` | `/analytics/{country}/{locality}/v0_airaware_forecast?days=7` | UI/chatbot-ready daily pollutant forecast package |
| `GET` | `/weather/cities` | List supported weather cities |
| `GET` | `/weather/{city}/current` | Current weather conditions |
| `GET` | `/weather/{city}/forecast?days=7` | 1-7 day daily forecast |

---

## 3 — Running the CosmosDB API Only

```bash
cd cosmosDB

# Install dependencies (first time only)
pip install -r requirements.txt

# Start the server
uvicorn app:app --port 8001 --reload
```

| | |
|---|---|
| Base URL | http://localhost:8001 |
| Swagger docs | http://localhost:8001/docs |
| Health check | `GET /` |

### Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Root health check |
| `GET` | `/users/{user_id}` | Get user by ID |
| `GET` | `/users/{user_id}/conditions` | Get conditions & allergies |
| `POST` | `/users/{user_id}/conditions` | Add a condition |
| `POST` | `/users/{user_id}/conditions/allergies` | Add an allergy |
| `GET` | `/users/{user_id}/sessions` | List chat sessions |
| `POST` | `/users/{user_id}/sessions` | Create a chat session |
| `POST` | `/users/{user_id}/sessions/{session_id}/messages` | Append a single message to a session |
| `GET` | `/users/{user_id}/context?locality=london&country=GB` | All-in-one: health + air quality + weather |
| `POST` | `/users/{user_id}/images` | Upload a plant image |
| `POST` | `/plant-knowledge/search` | Search plant knowledge base |

---

## Using a Virtual Environment (Recommended)

To keep dependencies isolated:

```bash
# From the project root
python -m venv .venv

# Activate (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Activate (macOS / Linux)
source .venv/bin/activate

# Then install and run as described above
pip install -r requirements.txt
python run.py
```

---

## Shared Python Client

A ready-made client is available at the project root for any team to import:

```python
from airaware_client import AirAwareClient

client = AirAwareClient()  # defaults to localhost:8000 + localhost:8001

# Air quality
summary = client.air_quality_summary("GB", "london")
latest  = client.air_quality_latest("GB", "london", "pm25", months=6)
v0_fc   = client.v0_airaware_forecast("GB", "london", days=7)
locs    = client.localities()

# Weather
weather  = client.current_weather("london")
forecast = client.weather_forecast("london", days=3)

# User data
conditions = client.get_conditions("user-1")
client.append_message("user-1", "session_abc", "human", "Hello!")

# All-in-one context (health + air quality + weather)
context = client.get_context("user-1", "london", "GB")
```

## Chatbot Tool Definitions

The chatbot team can import pre-built OpenAI function-calling tool definitions from `chatbot_test/chatbot/tools.py`. This includes tools for air quality, weather, `v0_airaware_forecast`, user conditions, the context snapshot, and locality discovery.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError` | Make sure you installed dependencies with the correct `requirements.txt` for the API you're running |
| CosmosDB API returns 500 errors | Check that `COSMOS_URI` and `COSMOS_KEY` are set correctly in `.env` or `cosmosDB/config.py` |
| Port already in use | Change the port with `--port <number>`, e.g. `uvicorn main:app --port 9000 --reload` |
| Both APIs needed but only one starting | Use `python run.py` from the root instead of running them individually |
