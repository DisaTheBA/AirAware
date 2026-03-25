"""fallback live air quality tool — calls Open-Meteo Air Quality API directly.

used when the primary live AQ tool (get_current_airquality / get_recent_airquality)
fails or the api server is unreachable. no api key required.

supported pollutants: PM2.5, PM10, NO2, O3, SO2, CO
supported cities: london, cape_town, berlin, madrid, zagreb
"""

import json
import logging

import pandas as pd
import requests

logger = logging.getLogger("airaware.tools.openmeteo_live")

_BASE_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

_CITY_COORDS: dict[str, dict] = {
    "london":     {"latitude": 51.5074,  "longitude": -0.1278,  "label": "London"},
    "cape_town":  {"latitude": -33.9249, "longitude": 18.4241,  "label": "Cape Town"},
    "berlin":     {"latitude": 52.5200,  "longitude": 13.4050,  "label": "Berlin"},
    "madrid":     {"latitude": 40.4168,  "longitude": -3.7038,  "label": "Madrid"},
    "zagreb":     {"latitude": 45.8100,  "longitude": 15.9800,  "label": "Zagreb"},
}

_PARAM_MAP = {
    "pm2_5":            {"label": "PM2.5", "unit": "µg/m³", "who_daily": 15.0},
    "pm10":             {"label": "PM10",  "unit": "µg/m³", "who_daily": 45.0},
    "nitrogen_dioxide": {"label": "NO2",   "unit": "µg/m³", "who_daily": 25.0},
    "ozone":            {"label": "O3",    "unit": "µg/m³", "who_daily": 100.0},
    "sulphur_dioxide":  {"label": "SO2",   "unit": "µg/m³", "who_daily": 40.0},
    "carbon_monoxide":  {"label": "CO",    "unit": "µg/m³", "who_daily": 4000.0},
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_openmeteo_current_airquality",
            "description": (
                "fallback: get current air quality readings for a city directly "
                "from Open-Meteo. use ONLY when get_current_airquality fails or "
                "returns an error. returns the most recent hourly PM2.5, PM10, "
                "NO2, O3, SO2, CO with WHO guideline comparisons."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "city name, lowercase, e.g. 'london', 'cape_town'",
                    },
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_openmeteo_recent_airquality",
            "description": (
                "fallback: get recent daily air quality averages for a city "
                "directly from Open-Meteo. use ONLY when get_recent_airquality "
                "fails or returns an error. returns daily avg/min/max per "
                "pollutant for the last N days."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "city name, lowercase",
                    },
                    "days": {
                        "type": "integer",
                        "description": "number of recent days, 1-14 (default 7)",
                    },
                },
                "required": ["city"],
            },
        },
    },
]


def _fetch(city: str, past_days: int = 1, forecast_days: int = 0) -> dict:
    """fetch hourly AQ data from Open-Meteo."""
    city = city.lower().strip()
    coords = _CITY_COORDS.get(city)
    if not coords:
        return {"error": f"unsupported city: {city}. supported: {', '.join(_CITY_COORDS)}"}

    params = {
        "latitude": coords["latitude"],
        "longitude": coords["longitude"],
        "hourly": ",".join(_PARAM_MAP.keys()),
        "past_days": past_days,
        "forecast_days": forecast_days,
        "timezone": "UTC",
    }
    try:
        r = requests.get(_BASE_URL, params=params, timeout=15)
        if r.status_code != 200:
            return {"error": f"open-meteo returned http {r.status_code}"}
        return r.json()
    except requests.ConnectionError:
        return {"error": "open-meteo is not reachable. check internet connection."}


def _who_status(param: str, value: float) -> str:
    who = _PARAM_MAP.get(param, {}).get("who_daily")
    if who is None or value is None:
        return "Unknown"
    return "Within guideline" if value <= who else "Exceeds guideline"


def _get_openmeteo_current_airquality(city: str) -> dict:
    """return the most recent hourly reading per pollutant."""
    data = _fetch(city, past_days=1, forecast_days=0)
    if "error" in data:
        return data

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {"error": "no hourly data returned from open-meteo"}

    pollutants = []
    for raw_key, meta in _PARAM_MAP.items():
        values = hourly.get(raw_key, [])
        non_null = [(t, v) for t, v in zip(times, values) if v is not None]
        if not non_null:
            continue
        latest_time, latest_val = non_null[-1]
        latest_val = round(float(latest_val), 2)
        pollutants.append({
            "parameter": meta["label"],
            "value": latest_val,
            "unit": meta["unit"],
            "who_guideline": meta["who_daily"],
            "who_status": _who_status(raw_key, latest_val),
            "reading_time_utc": latest_time,
        })

    coords = _CITY_COORDS[city.lower().strip()]
    return {
        "source": "Open-Meteo Air Quality API (fallback)",
        "city": coords["label"],
        "note": "fallback data — primary api server was unreachable.",
        "pollutants": pollutants,
    }


def _get_openmeteo_recent_airquality(city: str, days: int = 7) -> dict:
    """return daily avg/min/max AQ for the last N days."""
    days = max(1, min(days, 14))
    data = _fetch(city, past_days=days, forecast_days=0)
    if "error" in data:
        return data

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {"error": "no data returned from open-meteo"}

    df = pd.DataFrame({"time": pd.to_datetime(times, utc=True)})
    df["date"] = df["time"].dt.date
    for raw_key in _PARAM_MAP:
        if raw_key in hourly:
            df[raw_key] = hourly[raw_key]

    available = [k for k in _PARAM_MAP if k in df.columns]
    daily_rows = []
    for date, group in df.groupby("date"):
        row = {"date": str(date), "pollutants": []}
        for raw_key in available:
            vals = group[raw_key].dropna()
            if vals.empty:
                continue
            meta = _PARAM_MAP[raw_key]
            avg = round(float(vals.mean()), 2)
            row["pollutants"].append({
                "parameter": meta["label"],
                "avg": avg,
                "min": round(float(vals.min()), 2),
                "max": round(float(vals.max()), 2),
                "unit": meta["unit"],
                "who_status": _who_status(raw_key, avg),
            })
        daily_rows.append(row)

    coords = _CITY_COORDS[city.lower().strip()]
    return {
        "source": "Open-Meteo Air Quality API (fallback)",
        "city": coords["label"],
        "note": "fallback data — primary api server was unreachable.",
        "days": len(daily_rows),
        "data": daily_rows,
    }


_HANDLERS = {
    "get_openmeteo_current_airquality": lambda args: _get_openmeteo_current_airquality(
        args["city"]
    ),
    "get_openmeteo_recent_airquality": lambda args: _get_openmeteo_recent_airquality(
        args["city"], args.get("days", 7)
    ),
}


def execute(name: str, arguments: str) -> str:
    """dispatch a tool call by name. returns json string."""
    args = json.loads(arguments) if arguments else {}
    if name not in _HANDLERS:
        return json.dumps({"error": f"unknown tool: {name}"})
    try:
        result = _HANDLERS[name](args)
        return json.dumps(result)
    except Exception as exc:
        logger.error("tool %s failed: %s", name, exc)
        return json.dumps({"error": str(exc)})
