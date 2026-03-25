import io
import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()

CONTAINER_NAME = "air-quality"

POLLUTANTS = ["pm25", "pm10", "no2", "o3", "so2", "co"]

WHO_GUIDELINES: dict[str, dict] = {
    "pm25": {"limit": 5.0,  "unit": "µg/m³", "name": "PM2.5",  "period": "annual mean"},
    "pm10": {"limit": 15.0, "unit": "µg/m³", "name": "PM10",   "period": "annual mean"},
    "no2":  {"limit": 10.0, "unit": "µg/m³", "name": "NO₂",    "period": "annual mean"},
    "o3":   {"limit": 60.0, "unit": "µg/m³", "name": "O₃",     "period": "peak season"},
    "so2":  {"limit": 40.0, "unit": "µg/m³", "name": "SO₂",    "period": "24-hour mean"},
    "co":   {"limit": 4.0,  "unit": "mg/m³", "name": "CO",     "period": "24-hour mean"},
}

_blob_service: BlobServiceClient | None = None
_container = None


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


def _get_container():
    global _container
    if _container is None:
        _container = _get_blob_service().get_container_client(CONTAINER_NAME)
    return _container


@lru_cache(maxsize=256)
def _download_parquet_bytes(blob_path: str) -> bytes:
    """Download a parquet blob and cache the raw bytes in-memory.

    This keeps repeated reads of the same year/location/parameter combination
    fast for chatbot and analytics requests while avoiding DataFrame mutation
    issues in cached objects.
    """
    blob_client = _get_blob_service().get_blob_client(CONTAINER_NAME, blob_path)
    try:
        data = blob_client.download_blob().readall()
    except ResourceNotFoundError as exc:
        raise FileNotFoundError(f"Blob not found: {blob_path}") from exc

    if len(data) == 0:
        raise FileNotFoundError(f"Blob is empty: {blob_path}")

    return data


def build_blob_path(country: str, locality: str, parameter: str, year: int) -> str:
    return (
        f"air_quality/"
        f"country={country}/"
        f"locality={locality}/"
        f"parameter={parameter}/"
        f"year={year}/"
        f"data.parquet"
    )


def build_daily_blob_path(
    country: str, locality: str, parameter: str, year: int, month: int
) -> str:
    return (
        f"air_quality/"
        f"country={country}/"
        f"locality={locality}/"
        f"parameter={parameter}/"
        f"year={year}/"
        f"month={month:02d}/"
        f"daily.parquet"
    )


def read_parquet(blob_path: str) -> pd.DataFrame:
    """Read a parquet blob. Raises FileNotFoundError if missing or empty."""
    data = _download_parquet_bytes(blob_path)
    return pd.read_parquet(io.BytesIO(data))


def try_read_parquet(blob_path: str) -> pd.DataFrame:
    """Like read_parquet but returns empty DataFrame on missing blob."""
    try:
        return read_parquet(blob_path)
    except FileNotFoundError:
        return pd.DataFrame()


def list_blobs(prefix: str = "air_quality/") -> list[dict]:
    """List blobs under a prefix, cached for repeated lookups.

    The underlying air quality archive is relatively static, so an in‑process
    cache keeps locality/parameter discovery and analytics endpoints fast
    without hitting Azure Blob Storage on every request.
    """
    return _list_blobs_cached(prefix)


@lru_cache(maxsize=64)
def _list_blobs_cached(prefix: str) -> list[dict]:
    blobs = _get_container().list_blobs(name_starts_with=prefix)
    return [{"name": b.name, "size": b.size} for b in blobs]


def get_yearly(country: str, locality: str, parameter: str, year: int) -> pd.DataFrame:
    blob_path = build_blob_path(country, locality, parameter, year)
    return read_parquet(blob_path)


def get_monthly(
    country: str, locality: str, parameter: str, year: int, month: int
) -> pd.DataFrame:
    df = get_yearly(country, locality, parameter, year)
    filtered = df[df["month"] == month]
    if filtered.empty:
        raise FileNotFoundError(
            f"No data for month {month} in {country}/{locality}/{parameter}/{year}"
        )
    return filtered


def get_latest(
    country: str,
    locality: str,
    parameter: str,
    months: int = 3,
    lookback_years: int = 5,
) -> pd.DataFrame:
    """Return the most recent N months of data, spanning year boundaries."""
    current_year = datetime.now(timezone.utc).year
    frames: list[pd.DataFrame] = []

    for year in range(current_year, current_year - lookback_years, -1):
        blob_path = build_blob_path(country, locality, parameter, year)
        df = try_read_parquet(blob_path)
        if not df.empty:
            frames.append(df)
            if sum(len(f) for f in frames) >= months:
                break

    if not frames:
        raise FileNotFoundError(
            f"No data found for {country}/{locality}/{parameter}"
        )

    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    latest = (
        combined.sort_values("datetime_from", ascending=False)
        .head(months)
        .reset_index(drop=True)
    )
    latest["datetime_from"] = latest["datetime_from"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return latest


def get_daily(
    country: str,
    locality: str,
    parameter: str,
    year: int,
    month: int,
) -> pd.DataFrame:
    """Return daily data for a specific month."""
    blob_path = build_daily_blob_path(country, locality, parameter, year, month)
    return read_parquet(blob_path)


def get_latest_daily(
    country: str,
    locality: str,
    parameter: str,
    days: int = 14,
    lookback_months: int = 3,
) -> pd.DataFrame:
    """Return the most recent N days of daily data, scanning backwards through months."""
    now = datetime.now(timezone.utc)
    frames: list[pd.DataFrame] = []

    for offset in range(lookback_months):
        dt = now - timedelta(days=30 * offset)
        blob_path = build_daily_blob_path(
            country, locality, parameter, dt.year, dt.month
        )
        df = try_read_parquet(blob_path)
        if not df.empty:
            frames.append(df)
            if sum(len(f) for f in frames) >= days:
                break

    if not frames:
        raise FileNotFoundError(
            f"No daily data found for {country}/{locality}/{parameter}"
        )

    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    latest = (
        combined.sort_values("datetime_from", ascending=False)
        .head(days)
        .reset_index(drop=True)
    )
    latest["datetime_from"] = latest["datetime_from"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return latest


def get_year_range(
    country: str,
    locality: str,
    parameter: str,
    start_year: int,
    end_year: int,
) -> pd.DataFrame:
    """Return all data across a range of years."""
    frames: list[pd.DataFrame] = []
    for year in range(start_year, end_year + 1):
        df = try_read_parquet(build_blob_path(country, locality, parameter, year))
        if not df.empty:
            frames.append(df)

    if not frames:
        raise FileNotFoundError(
            f"No data found for {country}/{locality}/{parameter} "
            f"between {start_year} and {end_year}"
        )

    return (
        pd.concat(frames, ignore_index=True)
        .sort_values("datetime_from")
        .reset_index(drop=True)
    )


def enrich_with_who(records: list[dict], parameter: str) -> list[dict]:
    """Add WHO guideline comparison fields to each record."""
    guideline = WHO_GUIDELINES.get(parameter)
    if not guideline:
        return records
    for rec in records:
        val = rec.get("value") or rec.get("avg")
        if val is not None:
            rec["who_guideline"] = guideline["limit"]
            rec["who_unit"] = guideline["unit"]
            rec["exceeds_who"] = val > guideline["limit"]
            rec["who_ratio"] = round(val / guideline["limit"], 2)
    return records


def get_summary(
    country: str,
    locality: str,
    months: int = 1,
) -> list[dict]:
    """Return the latest reading for every pollutant at a location."""
    results = []
    for param in POLLUTANTS:
        try:
            df = get_latest(country, locality, param, months)
            latest_row = df.iloc[0].to_dict()
            guideline = WHO_GUIDELINES.get(param, {})
            val = latest_row.get("value") or latest_row.get("avg")
            entry = {
                "parameter": param,
                "value": val,
                "avg": latest_row.get("avg"),
                "min": latest_row.get("min"),
                "max": latest_row.get("max"),
                "datetime_from": latest_row.get("datetime_from"),
                "who_guideline": guideline.get("limit"),
                "who_unit": guideline.get("unit"),
                "exceeds_who": val > guideline["limit"] if val and guideline.get("limit") else None,
                "who_ratio": round(val / guideline["limit"], 2) if val and guideline.get("limit") else None,
            }
            results.append(entry)
        except (FileNotFoundError, IndexError):
            results.append({"parameter": param, "value": None, "available": False})
    return results


def discover_localities() -> list[dict]:
    """Scan blob storage to discover all available country/locality/parameter combinations."""
    blobs = list_blobs("air_quality/")
    pattern = re.compile(
        r"air_quality/country=(?P<country>[^/]+)/locality=(?P<locality>[^/]+)/parameter=(?P<parameter>[^/]+)/"
    )
    combos: set[tuple[str, str, str]] = set()
    for blob in blobs:
        m = pattern.match(blob["name"])
        if m:
            combos.add((m.group("country"), m.group("locality"), m.group("parameter")))

    grouped: dict[tuple[str, str], list[str]] = {}
    for country, locality, parameter in sorted(combos):
        key = (country, locality)
        grouped.setdefault(key, []).append(parameter)

    return [
        {"country": k[0], "locality": k[1], "parameters": sorted(v)}
        for k, v in sorted(grouped.items())
    ]
