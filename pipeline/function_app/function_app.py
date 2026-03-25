"""
Azure Timer Function — Incremental Air Quality & Weather Ingestion
===================================================================
Runs on a schedule (default: every 6 hours) and:
  1. Fetches the CURRENT year's monthly air quality data from
     OpenWeather Air Pollution API + the last 14 days as daily data.
  2. Fetches current weather + 7-day forecast from Open-Meteo for all
     supported cities and stores daily weather snapshots as parquet in
     the ``weather/`` partition of Azure Blob Storage.

Deployment:
    1. Create an Azure Function App (Python 3.10+, Consumption plan).
    2. Set Application Settings:
         - connection_string       (Azure Blob Storage)
         - OPEN_WEATHER_API_KEY    (OpenWeather API key)
    3. Deploy the pipeline/function_app/ folder as a zip package.
    4. The default CRON is "0 0 */6 * * *" (every 6 hours).
"""

import io
import logging
import os
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import azure.functions as func
import numpy as np
import pandas as pd
import requests
from azure.storage.blob import BlobServiceClient

app = func.FunctionApp()
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
CONNECTION_STRING = os.getenv("connection_string")
OPENWEATHER_API_KEY = os.getenv("OPEN_WEATHER_API_KEY")
CONTAINER_NAME = "air-quality"

DAILY_LOOKBACK_DAYS = 14
CURRENT_YEAR = 2026

CITIES: dict[str, dict] = {
    "london":    {"lat": 51.51,  "lon": -0.13,  "country": "GB"},
    "cape_town": {"lat": -33.93, "lon": 18.42,  "country": "ZA"},
    "zagreb":    {"lat": 45.81,  "lon": 15.98,  "country": "HR"},
    "berlin":    {"lat": 52.52,  "lon": 13.41,  "country": "DE"},
    "madrid":    {"lat": 40.42,  "lon": -3.70,  "country": "ES"},
}

POLLUTANT_PARAMS = ["co", "no", "no2", "o3", "so2", "pm2_5", "pm10", "nh3"]
PARAM_RENAME = {"pm2_5": "pm25"}

# Open-Meteo (free, no API key)
OPEN_METEO_BASE = "https://api.open-meteo.com/v1/forecast"
WMO_DESCRIPTIONS = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Foggy", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    56: "Light freezing drizzle", 57: "Dense freezing drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    66: "Light freezing rain", 67: "Heavy freezing rain",
    71: "Slight snowfall", 73: "Moderate snowfall", 75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


# ---------------------------------------------------------------------------
# OpenWeather Air Pollution API helpers
# ---------------------------------------------------------------------------
MAX_RETRIES = 5
BASE_DELAY = 2.0
CALL_SPACING = 0.35


def _request_with_retry(url: str) -> dict:
    """GET with exponential backoff on 429 / 5xx errors."""
    for attempt in range(MAX_RETRIES):
        resp = requests.get(url, timeout=120)

        if resp.status_code == 429 or resp.status_code >= 500:
            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after else BASE_DELAY * (2 ** attempt)
            logger.warning("  %d — retrying in %.1fs (attempt %d/%d)",
                           resp.status_code, delay, attempt + 1, MAX_RETRIES)
            time.sleep(delay)
            continue

        resp.raise_for_status()
        time.sleep(CALL_SPACING)
        return resp.json()

    resp.raise_for_status()
    return {}


def fetch_airquality_history(lat: float, lon: float, start_unix: int, end_unix: int) -> dict:
    """Fetch hourly air pollution data from OpenWeather for a unix-time range."""
    url = (
        f"http://api.openweathermap.org/data/2.5/air_pollution/history"
        f"?lat={lat}&lon={lon}&start={start_unix}&end={end_unix}"
        f"&appid={OPENWEATHER_API_KEY}"
    )
    return _request_with_retry(url)


# ---------------------------------------------------------------------------
# Hourly → period aggregation
# ---------------------------------------------------------------------------
def _aggregate_hourly_to_periods(
    records: list[dict],
    group_fn,
    dt_range_fn,
) -> dict[str, list[dict]]:
    """
    Aggregate hourly OpenWeather records into time-period buckets.

    Returns per-parameter dict mapping param_name -> list[flat_row].
    """
    buckets: dict[tuple, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    for rec in records:
        dt = datetime.fromtimestamp(rec["dt"], tz=timezone.utc)
        key = group_fn(dt)
        for param in POLLUTANT_PARAMS:
            val = rec.get("components", {}).get(param)
            if val is not None:
                buckets[key][param].append(val)

    by_param: dict[str, list[dict]] = defaultdict(list)

    for key in sorted(buckets):
        dt_from, dt_to = dt_range_fn(key)
        for param, values in buckets[key].items():
            arr = np.array(values)
            row = {
                "value": round(float(np.mean(arr)), 4),
                "datetime_from": dt_from,
                "datetime_to": dt_to,
                "year": key[0],
                "month": key[1],
                "min": round(float(np.min(arr)), 4),
                "q02": round(float(np.percentile(arr, 2)), 4),
                "q25": round(float(np.percentile(arr, 25)), 4),
                "median": round(float(np.median(arr)), 4),
                "q75": round(float(np.percentile(arr, 75)), 4),
                "q98": round(float(np.percentile(arr, 98)), 4),
                "max": round(float(np.max(arr)), 4),
                "avg": round(float(np.mean(arr)), 4),
                "sd": round(float(np.std(arr, ddof=1)), 4) if len(arr) > 1 else 0.0,
                "expected_count": None,
                "observed_count": len(arr),
                "percent_complete": None,
                "percent_coverage": None,
            }
            if len(key) == 3:
                row["day"] = key[2]
            output_name = PARAM_RENAME.get(param, param)
            by_param[output_name].append(row)

    return dict(by_param)


def _monthly_group(dt: datetime):
    return (dt.year, dt.month)


def _monthly_dt_range(key: tuple[int, int]) -> tuple[str, str]:
    year, month = key
    dt_from = f"{year}-{month:02d}-01T00:00:00Z"
    if month == 12:
        dt_to = f"{year + 1}-01-01T00:00:00Z"
    else:
        dt_to = f"{year}-{month + 1:02d}-01T00:00:00Z"
    return dt_from, dt_to


def _daily_group(dt: datetime):
    return (dt.year, dt.month, dt.day)


def _daily_dt_range(key: tuple[int, int, int]) -> tuple[str, str]:
    year, month, day = key
    dt_from = f"{year}-{month:02d}-{day:02d}T00:00:00Z"
    next_day = datetime(year, month, day, tzinfo=timezone.utc) + timedelta(days=1)
    dt_to = next_day.strftime("%Y-%m-%dT00:00:00Z")
    return dt_from, dt_to


# ---------------------------------------------------------------------------
# Blob helpers
# ---------------------------------------------------------------------------
def sanitize(name: str) -> str:
    return name.lower().replace(" ", "_")


def upload_parquet(blob_service: BlobServiceClient, blob_path: str, df: pd.DataFrame):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    buf.seek(0)
    blob_client = blob_service.get_blob_client(container=CONTAINER_NAME, blob=blob_path)
    blob_client.upload_blob(buf.getvalue(), overwrite=True)
    logger.info("Uploaded %s (%d rows)", blob_path, len(df))


def download_parquet(blob_service: BlobServiceClient, blob_path: str) -> pd.DataFrame | None:
    """Download an existing parquet blob. Returns None if it doesn't exist."""
    blob_client = blob_service.get_blob_client(container=CONTAINER_NAME, blob=blob_path)
    try:
        data = blob_client.download_blob().readall()
        if len(data) == 0:
            return None
        return pd.read_parquet(io.BytesIO(data))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Incremental monthly ingestion (current year, from OpenWeather)
# ---------------------------------------------------------------------------
def ingest_monthly_incremental(blob_service: BlobServiceClient):
    """
    Fetch the CURRENT YEAR's hourly air pollution data from OpenWeather
    for every city, aggregate to monthly averages, merge with existing
    blob, and upload.
    """
    now = datetime.now(timezone.utc)
    current_year = now.year
    start_unix = int(datetime(current_year, 1, 1, tzinfo=timezone.utc).timestamp())
    end_unix = int(now.timestamp())

    for city_name, city_info in CITIES.items():
        country_code = city_info["country"]
        locality = sanitize(city_name)

        logger.info("[monthly] %s (%s) — %d → %d", city_name, country_code, start_unix, end_unix)
        data = fetch_airquality_history(city_info["lat"], city_info["lon"], start_unix, end_unix)
        hourly = data.get("list", [])
        logger.info("  Got %d hourly records", len(hourly))

        if not hourly:
            continue

        by_param = _aggregate_hourly_to_periods(hourly, _monthly_group, _monthly_dt_range)

        for param, rows in by_param.items():
            new_df = pd.DataFrame(rows)
            new_df["country_code"] = country_code
            new_df["locality"] = locality
            new_df["parameter"] = param

            blob_path = (
                f"air_quality/"
                f"country={country_code}/"
                f"locality={locality}/"
                f"parameter={param}/"
                f"year={current_year}/"
                f"data.parquet"
            )

            existing_df = download_parquet(blob_service, blob_path)
            if existing_df is not None and not existing_df.empty:
                combined = pd.concat([existing_df, new_df], ignore_index=True)
                combined = combined.drop_duplicates(subset=["month"], keep="last")
            else:
                combined = new_df

            combined = combined.sort_values("month").reset_index(drop=True)
            upload_parquet(blob_service, blob_path, combined)


# ---------------------------------------------------------------------------
# Incremental daily ingestion (last 14 days, from OpenWeather)
# ---------------------------------------------------------------------------
def ingest_daily_incremental(blob_service: BlobServiceClient):
    """
    Fetch the last DAILY_LOOKBACK_DAYS of hourly air pollution data from
    OpenWeather for every city, aggregate to daily averages, and upload.
    """
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=DAILY_LOOKBACK_DAYS)
    start_unix = int(start.timestamp())
    end_unix = int(now.timestamp())

    for city_name, city_info in CITIES.items():
        country_code = city_info["country"]
        locality = sanitize(city_name)

        logger.info("[daily] %s (%s) — last %d days", city_name, country_code, DAILY_LOOKBACK_DAYS)
        data = fetch_airquality_history(city_info["lat"], city_info["lon"], start_unix, end_unix)
        hourly = data.get("list", [])
        logger.info("  Got %d hourly records", len(hourly))

        if not hourly:
            continue

        by_param = _aggregate_hourly_to_periods(hourly, _daily_group, _daily_dt_range)

        for param, rows in by_param.items():
            df = pd.DataFrame(rows)
            df["country_code"] = country_code
            df["locality"] = locality
            df["parameter"] = param

            for (year, month), month_df in df.groupby(["year", "month"]):
                blob_path = (
                    f"air_quality/"
                    f"country={country_code}/"
                    f"locality={locality}/"
                    f"parameter={param}/"
                    f"year={int(year)}/"
                    f"month={int(month):02d}/"
                    f"daily.parquet"
                )

                existing_df = download_parquet(blob_service, blob_path)
                if existing_df is not None and not existing_df.empty:
                    combined = pd.concat([existing_df, month_df], ignore_index=True)
                    combined = combined.drop_duplicates(subset=["day"], keep="last")
                else:
                    combined = month_df

                combined = combined.sort_values("day").reset_index(drop=True)
                upload_parquet(blob_service, blob_path, combined)


# ---------------------------------------------------------------------------
# Weather ingestion helpers (Open-Meteo)
# ---------------------------------------------------------------------------
def _wmo_to_condition(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WMO_DESCRIPTIONS.get(code, f"WMO code {code}")


def fetch_weather_snapshot(city_name: str, city_info: dict) -> list[dict]:
    """Fetch current weather + 7-day forecast from Open-Meteo and return daily rows."""
    resp = requests.get(
        OPEN_METEO_BASE,
        params={
            "latitude": city_info["lat"],
            "longitude": city_info["lon"],
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,weather_code",
            "timezone": "UTC",
            "forecast_days": 7,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    rows: list[dict] = []

    current = data.get("current", {})
    if current:
        rows.append({
            "locality": city_name,
            "country": city_info["country"],
            "date": current.get("time", "")[:10],
            "record_type": "current",
            "temp_c": current.get("temperature_2m"),
            "temp_max_c": None,
            "temp_min_c": None,
            "humidity_pct": current.get("relative_humidity_2m"),
            "wind_kph": current.get("wind_speed_10m"),
            "rain_mm": current.get("precipitation"),
            "condition": _wmo_to_condition(current.get("weather_code")),
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        })

    daily = data.get("daily", {})
    times = daily.get("time", [])
    for i in range(len(times)):
        t_max = daily["temperature_2m_max"][i]
        t_min = daily["temperature_2m_min"][i]
        rows.append({
            "locality": city_name,
            "country": city_info["country"],
            "date": times[i],
            "record_type": "forecast",
            "temp_c": round((t_max + t_min) / 2, 1) if t_max is not None and t_min is not None else None,
            "temp_max_c": t_max,
            "temp_min_c": t_min,
            "humidity_pct": None,
            "wind_kph": daily["wind_speed_10m_max"][i],
            "rain_mm": daily["precipitation_sum"][i],
            "condition": _wmo_to_condition(daily["weather_code"][i]),
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        })

    return rows


def ingest_weather(blob_service: BlobServiceClient):
    """Fetch weather for all cities and store as daily parquet snapshots."""
    now = datetime.now(timezone.utc)
    year = now.year
    month = now.month

    for city_name, city_info in CITIES.items():
        logger.info("[weather] Fetching %s", city_name)
        try:
            rows = fetch_weather_snapshot(city_name, city_info)
        except Exception as exc:
            logger.warning("[weather] Failed to fetch %s: %s", city_name, exc)
            continue

        if not rows:
            continue

        new_df = pd.DataFrame(rows)

        blob_path = (
            f"weather/"
            f"locality={city_name}/"
            f"year={year}/"
            f"month={month:02d}/"
            f"weather.parquet"
        )

        existing_df = download_parquet(blob_service, blob_path)
        if existing_df is not None and not existing_df.empty:
            combined = pd.concat([existing_df, new_df], ignore_index=True)
            combined = combined.drop_duplicates(
                subset=["locality", "date", "record_type"], keep="last"
            )
        else:
            combined = new_df

        combined = combined.sort_values("date").reset_index(drop=True)
        upload_parquet(blob_service, blob_path, combined)
        logger.info("[weather] Stored %d rows for %s", len(combined), city_name)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------
def run_incremental_ingestion():
    """Entry-point called by the Azure Timer trigger."""
    global CONNECTION_STRING, OPENWEATHER_API_KEY
    CONNECTION_STRING = os.getenv("connection_string")
    OPENWEATHER_API_KEY = os.getenv("OPEN_WEATHER_API_KEY")

    blob_service = BlobServiceClient.from_connection_string(CONNECTION_STRING)

    try:
        blob_service.create_container(CONTAINER_NAME)
        logger.info("Created container '%s'", CONTAINER_NAME)
    except Exception:
        pass

    logger.info("Starting OpenWeather air quality ingestion for %d cities", len(CITIES))

    ingest_monthly_incremental(blob_service)
    ingest_daily_incremental(blob_service)

    # Weather ingestion
    ingest_weather(blob_service)

    logger.info("Incremental ingestion complete.")


# ---------------------------------------------------------------------------
# Azure Function Timer Trigger — runs every 6 hours
# ---------------------------------------------------------------------------
@app.timer_trigger(
    schedule="0 0 0 * * *",
    arg_name="timer",
    run_on_startup=False,
)
def timer_ingest(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logger.warning("Timer is past due — running anyway.")
    logger.info("Timer trigger fired at %s", datetime.now(timezone.utc).isoformat())
    run_incremental_ingestion()
