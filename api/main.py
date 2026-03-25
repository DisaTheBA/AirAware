from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from models.schemas import HealthResponse
from routes.routes import router
from routes.weather_routes import weather_router
from analytics_routes.analytics_routes import router as analytics_router
import json
import os
from pathlib import Path
from fastapi.responses import JSONResponse
import requests as _requests
try:
    import langfuse as _langfuse
except ImportError:
    _langfuse = None  # Langfuse is optional
from fastapi.staticfiles import StaticFiles

DESCRIPTION = """
## AirAware API

Query historical and recent air quality data stored in Azure Blob Storage.

### Data structure

All data is Hive-partitioned as parquet files:

```
air_quality/country={code}/locality={name}/parameter={pollutant}/year={YYYY}/data.parquet
```

Daily (last 14 days) data is stored at:

```
air_quality/country={code}/locality={name}/parameter={pollutant}/year={YYYY}/month={MM}/daily.parquet
```

### Available pollutants

| Parameter | Description | WHO annual guideline |
|-----------|-------------|---------------------|
| `pm25` | Fine particulate matter (PM2.5) | < 5 µg/m³ |
| `pm10` | Coarse particulate matter (PM10) | < 15 µg/m³ |
| `no2` | Nitrogen dioxide | < 10 µg/m³ |
| `o3` | Ozone | < 60 µg/m³ |
| `so2` | Sulfur dioxide | < 40 µg/m³ |
| `co` | Carbon monoxide | < 4 mg/m³ |

### Supported regions

- **GB** — United Kingdom (localities: `london`)
- **ZA** — South Africa (localities: `cape_town`)
- **HR** — Croatia (localities: `zagreb`)
- **DE** — Germany (localities: `berlin`)
- **ES** — Spain (localities: `madrid`)

Use `GET /air-quality/localities` to discover all available data dynamically.

### Weather (Open-Meteo)

Live current conditions and 7-day daily forecast. No API key required.

Supported cities: `london`, `cape_town`, `zagreb`, `berlin`, `madrid`

### Analytics

Computed metrics, trend analysis, forecasts, and plain-language summaries
derived from the stored air quality data. All endpoints return raw JSON — no
charts — so the UI can render its own visualisations.

Use `GET /analytics/{country}/{locality}/cards` for a dashboard-ready overview.
Use `GET /analytics/{country}/{locality}/v0_airaware_forecast` for
UI/chatbot-ready daily forecast payloads.
"""

tags_metadata = [
    {
        "name": "Health",
        "description": "Server health check.",
    },
    {
        "name": "Air Quality",
        "description": "Query monthly and daily air quality measurements by country, locality, pollutant, and time range.",
    },
    {
        "name": "Weather",
        "description": "Current conditions and daily forecast from Open-Meteo (free, no API key).",
    },
    {
        "name": "Analytics",
        "description": "Computed metrics, trends, forecasts, and plain-language summaries for air quality data.",
    },
    {
        "name": "Blobs",
        "description": "Inspect raw parquet blobs in Azure Blob Storage.",
    },
]

app = FastAPI(
    title="AirAware API",
    version="1.0.0",
    description=DESCRIPTION,
    openapi_tags=tags_metadata,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.include_router(weather_router)
app.include_router(analytics_router)


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Health check",
)
def health() -> HealthResponse:
    """Returns `{\"status\": \"ok\"}` when the API is running."""
    return HealthResponse(status="ok")

# ---------------------------------------------------------------------------
# Game questions endpoint — called by the React Beat the Clock game
# ---------------------------------------------------------------------------

_GAME_FALLBACK = [
    {"q": "What does AQI stand for?", "options": ["Air Quality Index", "Atmospheric Quality Indicator", "Air Quantity Index", "Ambient Quality Index"], "answer": 0},
    {"q": "What AQI range is considered 'Good'?", "options": ["0–50", "51–100", "101–150", "0–25"], "answer": 0},
    {"q": "What does PM stand for in PM2.5?", "options": ["Pressure Measurement", "Particulate Matter", "Pollution Metric", "Particle Mass"], "answer": 1},
    {"q": "Which gas is the primary component of smog?", "options": ["CO2", "SO2", "O3 (Ozone)", "CH4"], "answer": 2},
    {"q": "What color represents 'Hazardous' on the US AQI scale?", "options": ["Orange", "Red", "Purple", "Maroon"], "answer": 3},
    {"q": "At which AQI level should sensitive groups reduce outdoor activity?", "options": ["0–50", "51–100", "101–150", "151–200"], "answer": 2},
    {"q": "What is the WHO annual guideline for PM2.5?", "options": ["10 µg/m³", "25 µg/m³", "5 µg/m³", "15 µg/m³"], "answer": 2},
    {"q": "How much smaller is PM2.5 than the width of a human hair?", "options": ["3×", "10×", "30×", "100×"], "answer": 2},
    {"q": "Which pollutant is mainly produced by vehicle exhaust?", "options": ["O3", "NO2", "SO2", "CO2"], "answer": 1},
    {"q": "What AQI range is 'Unhealthy for Sensitive Groups'?", "options": ["51–100", "101–150", "151–200", "201–300"], "answer": 1},
    {"q": "Which indoor activity BEST protects you on a high-AQI day?", "options": ["Open windows", "HEPA air purifier", "Use a fan", "Light candles"], "answer": 1},
    {"q": "What does ozone (O3) protect us from in the upper atmosphere?", "options": ["Acid rain", "UV radiation", "Greenhouse gases", "Wind erosion"], "answer": 1},
    {"q": "Which group is MOST vulnerable to poor air quality?", "options": ["Athletes", "Adults 30–40", "Children and elderly", "Outdoor workers"], "answer": 2},
    {"q": "PM10 particles can penetrate which part of the human body?", "options": ["Skin", "Eyes", "Lungs", "Stomach"], "answer": 2},
    {"q": "Which season typically has the worst urban air quality?", "options": ["Spring", "Summer", "Winter", "Autumn"], "answer": 2},
]

_GAME_PROMPT = (
    "Generate exactly 15 multiple-choice quiz questions about air quality, the AQI scale, "
    "pollutants (PM2.5, PM10, NO2, O3, SO2, CO), and their health effects.\n\n"
    "Return ONLY a valid JSON array — no markdown, no explanation. Each item:\n"
    "{\"q\": \"question text\", \"options\": [\"A\", \"B\", \"C\", \"D\"], \"answer\": 0}\n\n"
    "Rules:\n"
    "- \"answer\" is the 0-based index of the correct option\n"
    "- Mix easy, medium, and hard questions\n"
    "- Include factual, scenario-based, and health-focused questions\n"
    "- Do NOT repeat questions from a standard set — make them fresh and varied\n"
    "- All 4 options must be plausible"
)


@app.get("/api/game/questions", tags=["Game"], summary="Generate AQI quiz questions")
def game_questions() -> JSONResponse:
    """Call Azure OpenAI to generate fresh quiz questions; falls back to hardcoded set on any error."""
    endpoint   = os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
    api_key    = os.getenv("AZURE_OPENAI_API_KEY", "")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
    api_ver    = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")

    if endpoint and api_key:
        generation = None
        if _langfuse and hasattr(_langfuse, "generation"):
            generation = _langfuse.generation(
                name="game-questions",
                model=deployment,
                input=[{"role": "user", "content": _GAME_PROMPT}],
                model_parameters={"max_tokens": 2000, "temperature": 1.0},
            )
        try:
            url = f"{endpoint}/openai/deployments/{deployment}/chat/completions?api-version={api_ver}"
            resp = _requests.post(
                url,
                headers={"api-key": api_key, "Content-Type": "application/json"},
                json={"messages": [{"role": "user", "content": _GAME_PROMPT}], "max_tokens": 2000, "temperature": 1.0},
                timeout=20,
            )
            raw = resp.json()["choices"][0]["message"]["content"].strip()
            usage = resp.json().get("usage", {})
            if generation:
                generation.end(
                    output=raw,
                    usage={"input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens")},
                )
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            questions = json.loads(raw)
            valid = [
                q for q in questions
                if isinstance(q, dict)
                and all(k in q for k in ("q", "options", "answer"))
                and len(q["options"]) == 4
                and isinstance(q["answer"], int)
                and 0 <= q["answer"] <= 3
            ]
            if len(valid) >= 10:
                return JSONResponse({"questions": valid})
        except Exception:
            if generation:
                generation.end(level="ERROR")
            pass

    return JSONResponse({"questions": _GAME_FALLBACK})


# Serve the React game as static files — must be mounted after all routes
_game_dir = Path(__file__).parent.parent / "frontend-UI" / "game"
if _game_dir.exists():
    app.mount("/game", StaticFiles(directory=str(_game_dir), html=True), name="game")
