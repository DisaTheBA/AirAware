"""
Service layer for weather data.
Reads pre-ingested weather parquet blobs from Azure Blob Storage
(container: "weather") instead of calling the Open-Meteo API at runtime.

Blob layout (written by pipeline/ingest_to_azure.py):
    weather/locality={name}/current.parquet
    weather/locality={name}/forecast.parquet
"""

import io
import os
from functools import lru_cache

import pandas as pd
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()

WEATHER_CONTAINER = "weather"

CITIES: dict[str, dict] = {
    "london":    {"lat": 51.51,  "lon": -0.13,  "country": "GB"},
    "cape_town": {"lat": -33.93, "lon": 18.42,  "country": "ZA"},
    "zagreb":    {"lat": 45.81,  "lon": 15.98,  "country": "HR"},
    "berlin":    {"lat": 52.52,  "lon": 13.41,  "country": "DE"},
    "madrid":    {"lat": 40.42,  "lon": -3.70,  "country": "ES"},
}

_blob_service: BlobServiceClient | None = None


def _get_blob_service() -> BlobServiceClient:
    global _blob_service
    if _blob_service is None:
        conn_str = os.getenv("connection_string")
        if not conn_str:
            raise RuntimeError(
                "Missing 'connection_string' environment variable. "
                "Check your .env file."
            )
        _blob_service = BlobServiceClient.from_connection_string(conn_str)
    return _blob_service


@lru_cache(maxsize=64)
def _download_parquet_bytes(blob_path: str) -> bytes:
    """Download a weather parquet blob and cache the raw bytes in-memory."""
    blob_client = _get_blob_service().get_blob_client(WEATHER_CONTAINER, blob_path)
    try:
        data = blob_client.download_blob().readall()
    except ResourceNotFoundError as exc:
        raise FileNotFoundError(f"Weather blob not found: {blob_path}") from exc

    if len(data) == 0:
        raise FileNotFoundError(f"Weather blob is empty: {blob_path}")

    return data


def _read_parquet(blob_path: str) -> pd.DataFrame:
    """Read a weather parquet blob. Raises FileNotFoundError if missing."""
    data = _download_parquet_bytes(blob_path)
    return pd.read_parquet(io.BytesIO(data))


def _resolve_city(locality: str) -> dict:

    city = CITIES.get(locality.lower())
    if not city:
        raise ValueError(
            f"Unsupported locality '{locality}'. "
            f"Supported: {', '.join(sorted(CITIES))}"
        )
    return city


def get_supported_cities() -> list[dict]:
    """Return metadata for every supported city."""
    return [
        {"locality": name, "country": info["country"], "lat": info["lat"], "lon": info["lon"]}
        for name, info in CITIES.items()
    ]


def get_current_weather(locality: str) -> dict:
    """Read current weather for a supported city from blob storage."""
    _resolve_city(locality)

    if locality == "city_of_cape_town":
        locality = "cape_town"

    blob_path = f"weather/locality={locality.lower()}/current.parquet"
    df = _read_parquet(blob_path)

    if df.empty:
        raise FileNotFoundError(f"No current weather data for '{locality}'")

    row = df.iloc[0]
    return {
        "date": str(row.get("date", "")),
        "temp_c": row.get("temp_c"),
        "humidity_pct": row.get("humidity_pct"),
        "wind_kph": row.get("wind_kph"),
        "rain_mm": row.get("rain_mm"),
        "condition": row.get("condition", "Unknown"),
    }


def get_daily_forecast(locality: str, days: int = 7) -> list[dict]:
    """Read 1-7 day daily forecast for a supported city from blob storage."""
    _resolve_city(locality)
    days = max(1, min(days, 7))

    blob_path = f"weather/locality={locality.lower()}/forecast.parquet"
    df = _read_parquet(blob_path)

    if df.empty:
        raise FileNotFoundError(f"No forecast data for '{locality}'")

    df = df.head(days)

    forecast = []
    for _, row in df.iterrows():
        forecast.append({
            "date": str(row.get("date", "")),
            "temp_c": row.get("temp_c"),
            "temp_max_c": row.get("temp_max_c"),
            "temp_min_c": row.get("temp_min_c"),
            "wind_kph": row.get("wind_kph"),
            "rain_mm": row.get("rain_mm"),
            "condition": row.get("condition", "Unknown"),
        })

    return forecast
