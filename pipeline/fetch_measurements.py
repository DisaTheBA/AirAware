import requests
import json
import time
import calendar
import numpy as np
from collections import defaultdict
from datetime import datetime, date, timedelta, timezone
import os
from dotenv import load_dotenv
load_dotenv()

HEADERS = {
    "X-API-Key": os.getenv("OPENAQ_API_KEY")
}

CITIES = {
    "london": {"lat": 51.51, "lon": -0.13, "country": "GB"},
    "cape_town": {"lat": -33.93, "lon": 18.42, "country": "ZA"},
    "berlin": {"lat": 52.52, "lon": 13.41, "country": "DE"},
    "madrid": {"lat": 40.42, "lon": -3.70, "country": "ES"},
    "zagreb": {"lat": 45.81, "lon": 15.98, "country": "HR"}
}

OPENWEATHER_API_KEY = os.getenv("OPEN_WEATHER_API_KEY")

POLLUTANT_PARAMS = ["co", "no", "no2", "o3", "so2", "pm2_5", "pm10", "nh3"]
PARAM_RENAME = {"pm2_5": "pm25"}
PARAM_DISPLAY = {
    "co": "CO",
    "no": "NO",
    "no2": "NO₂",
    "o3": "O₃",
    "so2": "SO₂",
    "pm25": "PM₂.₅",
    "pm10": "PM₁₀",
    "nh3": "NH₃",
}

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
REQUEST_TIMEOUT = 120
MAX_RETRIES = 5
BASE_DELAY = 2.0
CALL_SPACING = 0.35

# OpenWeather history starts 2020-11-27; we use 2020-01-01 as a safe start
OW_START_UNIX = 1577836800


def _request_with_retry(url: str, headers: dict | None = None) -> dict:
    """GET with exponential backoff on 429 / 5xx errors."""
    for attempt in range(MAX_RETRIES):
        resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)

        if resp.status_code == 429 or resp.status_code >= 500:
            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after else BASE_DELAY * (2 ** attempt)
            print(f"      ⏳ {resp.status_code} — retrying in {delay:.1f}s (attempt {attempt + 1}/{MAX_RETRIES})")
            time.sleep(delay)
            continue

        resp.raise_for_status()
        time.sleep(CALL_SPACING)
        return resp.json()

    resp.raise_for_status()
    return {}


def _year_unix_ranges(start_year: int, end_year: int) -> list[tuple[int, int, int]]:
    """Return (year, start_unix, end_unix) tuples, one per calendar year."""
    ranges = []
    for y in range(start_year, end_year + 1):
        s = int(datetime(y, 1, 1, tzinfo=timezone.utc).timestamp())
        if y == end_year:
            e = int(datetime.now(timezone.utc).timestamp())
        else:
            e = int(datetime(y + 1, 1, 1, tzinfo=timezone.utc).timestamp())
        ranges.append((y, s, e))
    return ranges


# ── OpenWeather Air Pollution API ────────────────────────────────

def fetch_airquality_history(lat: float, lon: float, start_unix: int, end_unix: int) -> dict:
    """Fetch hourly air pollution data from OpenWeather for a unix-time range."""
    url = (
        f"http://api.openweathermap.org/data/2.5/air_pollution/history"
        f"?lat={lat}&lon={lon}&start={start_unix}&end={end_unix}"
        f"&appid={OPENWEATHER_API_KEY}"
    )
    return _request_with_retry(url)


def _aggregate_hourly_to_periods(
    records: list[dict],
    group_fn,
    dt_range_fn,
) -> dict[str, list[dict]]:
    """
    Aggregate hourly OpenWeather records into time-period buckets.

    Parameters
    ----------
    records : list[dict]
        Raw items from the API ``list`` array, each with ``dt`` and ``components``.
    group_fn : callable(datetime) -> hashable key
        Determines the bucket for each record (e.g. (year, month) or (year, month, day)).
    dt_range_fn : callable(key) -> (datetime_from_str, datetime_to_str)
        Produces ISO-format boundary strings for each bucket key.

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
    _, last_day = calendar.monthrange(year, month)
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


def convert_hourly_to_monthly(records: list[dict]) -> dict[str, list[dict]]:
    """Convert hourly OpenWeather pollution records to monthly aggregates per parameter."""
    return _aggregate_hourly_to_periods(records, _monthly_group, _monthly_dt_range)


def convert_hourly_to_daily(records: list[dict]) -> dict[str, list[dict]]:
    """Convert hourly OpenWeather pollution records to daily aggregates per parameter."""
    return _aggregate_hourly_to_periods(records, _daily_group, _daily_dt_range)


def fetch_city_monthly(city_name: str, start_year: int = 2020) -> dict[str, list[dict]]:
    """
    Fetch all air-quality history for a city from start_year to now,
    aggregate hourly data into monthly averages, and return per-parameter rows.
    """
    city = CITIES[city_name]
    end_year = datetime.now(timezone.utc).year
    all_records: list[dict] = []

    for year, s, e in _year_unix_ranges(start_year, end_year):
        print(f"    Fetching {city_name} {year} ({s} → {e}) ...")
        data = fetch_airquality_history(city["lat"], city["lon"], s, e)
        hourly = data.get("list", [])
        print(f"      Got {len(hourly)} hourly records")
        all_records.extend(hourly)

    return convert_hourly_to_monthly(all_records)


def fetch_city_daily_recent(city_name: str, days: int = 14) -> dict[str, list[dict]]:
    """
    Fetch the last N days of hourly air-quality data for a city and
    aggregate into daily averages per parameter.
    """
    city = CITIES[city_name]
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=days)
    start_unix = int(start.timestamp())
    end_unix = int(now.timestamp())

    print(f"    Fetching {city_name} last {days} days ({start_unix} → {end_unix}) ...")
    data = fetch_airquality_history(city["lat"], city["lon"], start_unix, end_unix)
    hourly = data.get("list", [])
    print(f"      Got {len(hourly)} hourly records")

    return convert_hourly_to_daily(hourly)


def fetch_all_openweather_monthly(start_year: int = 2020) -> dict:
    """
    Fetch monthly air-quality data for every city.

    Returns dict: city_name -> param_name -> list[flat_row].
    Also saves to DATA_DIR as JSON grouped by city/param/year.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    all_data = {}

    for city_name in CITIES:
        print(f"\n{'='*50}")
        print(f"  {city_name.upper()} — monthly air quality")
        print(f"{'='*50}")

        by_param = fetch_city_monthly(city_name, start_year)
        all_data[city_name] = by_param

        for param, rows in by_param.items():
            by_year = defaultdict(list)
            for row in rows:
                by_year[row["year"]].append(row)

            for year, year_rows in sorted(by_year.items()):
                filepath = os.path.join(
                    DATA_DIR, f"ow_{city_name}_{param}_{year}.json"
                )
                payload = {
                    "meta": {
                        "city": city_name,
                        "country": CITIES[city_name]["country"],
                        "parameter": param,
                        "year": year,
                        "months": len(year_rows),
                    },
                    "results": year_rows,
                }
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(payload, f, indent=2, ensure_ascii=False)
                print(f"    Saved {param}/{year}: {len(year_rows)} months → {filepath}")

    return all_data


def fetch_all_openweather_daily(days: int = 14) -> dict:
    """
    Fetch the last N days of daily air-quality data for every city.

    Returns dict: city_name -> param_name -> list[flat_row].
    Also saves to DATA_DIR as JSON.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    all_data = {}

    for city_name in CITIES:
        print(f"\n{'='*50}")
        print(f"  {city_name.upper()} — daily air quality (last {days} days)")
        print(f"{'='*50}")

        by_param = fetch_city_daily_recent(city_name, days)
        all_data[city_name] = by_param

        for param, rows in by_param.items():
            filepath = os.path.join(
                DATA_DIR, f"ow_{city_name}_{param}_daily.json"
            )
            payload = {
                "meta": {
                    "city": city_name,
                    "country": CITIES[city_name]["country"],
                    "parameter": param,
                    "days": len(rows),
                },
                "results": rows,
            }
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            print(f"    Saved {param} daily: {len(rows)} days → {filepath}")

    return all_data


# ── Legacy OpenAQ helpers (kept for backwards compat) ────────────

def build_date_ranges(start_year, end_year):
    """Split a year span into chunks of CHUNK_YEARS (10 years)."""
    chunk_years = 10
    ranges = []
    y = start_year
    while y <= end_year:
        chunk_end = min(y + chunk_years - 1, end_year)
        date_from = f"{y}-01-01"
        date_to = f"{chunk_end}-12-31" if chunk_end < end_year else date.today().isoformat()
        ranges.append((date_from, date_to))
        y = chunk_end + 1
    return ranges


def fetch_sensor_monthly(sensor_id, date_from, date_to):
    """Fetch monthly aggregated data for a sensor within a date range."""
    url = (
        f"https://api.openaq.org/v3/sensors/{sensor_id}/days/monthly"
        f"?date_from={date_from}&date_to={date_to}"
    )
    return _request_with_retry(url, headers=HEADERS)


def fetch_sensor_daily(sensor_id, date_from, date_to):
    """Fetch daily aggregated data for a sensor within a date range."""
    url = (
        f"https://api.openaq.org/v3/sensors/{sensor_id}/days"
        f"?date_from={date_from}&date_to={date_to}"
    )
    return _request_with_retry(url, headers=HEADERS)


if __name__ == "__main__":
    print("Fetching monthly air quality from OpenWeather...")
    fetch_all_openweather_monthly(start_year=2020)
    print("\nFetching daily air quality (last 14 days) from OpenWeather...")
    fetch_all_openweather_daily(days=14)
    print("\nDone.")
