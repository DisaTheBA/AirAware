"""fallback air quality forecast tool — calls Open-Meteo Air Quality API directly.

used when the primary analytics forecast (get_airquality_forecast) is unavailable.
open-meteo provides free hourly AQ forecasts up to 7 days with no api key required.
hourly values are aggregated to daily means before being returned.

supported pollutants: PM2.5, PM10, NO2, O3
supported cities: london, cape_town, berlin, madrid, zagreb
"""

import json
import logging

import pandas as pd
import requests

logger = logging.getLogger("airaware.tools.openmeteo_forecast")

_BASE_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

_CITY_COORDS: dict[str, dict] = {
    "london":     {"latitude": 51.5074,  "longitude": -0.1278,   "label": "London"},
    "cape_town":  {"latitude": -33.9249, "longitude": 18.4241,   "label": "Cape Town"},
    "berlin":     {"latitude": 52.5200,  "longitude": 13.4050,   "label": "Berlin"},
    "madrid":     {"latitude": 40.4168,  "longitude": -3.7038,   "label": "Madrid"},
    "zagreb":     {"latitude": 45.8100,  "longitude": 15.9800,   "label": "Zagreb"},
}

_PARAM_MAP = {
    "pm2_5":            {"label": "PM2.5", "unit": "µg/m³", "who_daily": 15.0},
    "pm10":             {"label": "PM10",  "unit": "µg/m³", "who_daily": 45.0},
    "nitrogen_dioxide": {"label": "NO2",   "unit": "µg/m³", "who_daily": 25.0},
    "ozone":            {"label": "O3",    "unit": "µg/m³", "who_daily": 100.0},
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_openmeteo_aq_forecast",
            "description": (
                "fallback: get a daily air quality forecast for a city for the next "
                "1-7 days directly from Open-Meteo. use ONLY when get_airquality_forecast "
                "fails or returns an error. returns daily mean PM2.5, PM10, NO2, and O3 "
                "with WHO guideline status. data source: Open-Meteo Air Quality API "
                "(free, no api key, near-real-time CAMS model)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": (
                            "city name, lowercase with underscores. "
                            "supported: london, cape_town, berlin, madrid, zagreb"
                        ),
                    },
                    "days": {
                        "type": "integer",
                        "description": "forecast horizon in days, 1-7 (default 7)",
                    },
                },
                "required": ["city"],
            },
        },
    },
]


def _status_label(param: str, value: float) -> str:
    """map a daily mean value to a simple AQI status label."""
    who = _PARAM_MAP.get(param, {}).get("who_daily")
    if who is None or value is None:
        return "Unknown"
    if value <= who:
        return "Good"
    if value <= who * 1.67:
        return "Moderate"
    return "Poor"


def _get_openmeteo_aq_forecast(city: str, days: int = 7) -> dict:
    """fetch and aggregate Open-Meteo hourly AQ forecast to daily means."""
    city = city.lower().strip()
    coords = _CITY_COORDS.get(city)
    if not coords:
        return {"error": f"unsupported city: {city}. supported: {', '.join(_CITY_COORDS)}"}

    days = max(1, min(days, 7))
    params = {
        "latitude": coords["latitude"],
        "longitude": coords["longitude"],
        "hourly": "pm2_5,pm10,nitrogen_dioxide,ozone",
        "forecast_days": days,
        "timezone": "UTC",
    }

    try:
        r = requests.get(_BASE_URL, params=params, timeout=15)
        if r.status_code != 200:
            return {"error": f"open-meteo returned http {r.status_code}"}
        data = r.json()
    except requests.ConnectionError:
        return {"error": "open-meteo is not reachable. check internet connection."}

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return {"error": "open-meteo returned no forecast data"}

    df = pd.DataFrame({"time": pd.to_datetime(times, utc=True)})
    df["date"] = df["time"].dt.date

    for raw_key in _PARAM_MAP:
        if raw_key in hourly:
            df[raw_key] = hourly[raw_key]

    available_params = [k for k in _PARAM_MAP if k in df.columns]
    daily = df.groupby("date")[available_params].mean().reset_index()

    forecast_rows = []
    for _, row in daily.iterrows():
        day_data = {"date": str(row["date"]), "pollutants": []}
        for raw_key in available_params:
            val = round(float(row[raw_key]), 2) if pd.notna(row[raw_key]) else None
            meta = _PARAM_MAP[raw_key]
            day_data["pollutants"].append({
                "parameter": meta["label"],
                "value": val,
                "unit": meta["unit"],
                "status": _status_label(raw_key, val) if val is not None else "Unknown",
                "who_daily_guideline": meta["who_daily"],
            })
        forecast_rows.append(day_data)

    return {
        "source": "Open-Meteo Air Quality API (CAMS model)",
        "city": coords["label"],
        "days": len(forecast_rows),
        "note": "fallback forecast — daily means aggregated from hourly Open-Meteo data.",
        "forecast": forecast_rows,
    }


_HANDLERS = {
    "get_openmeteo_aq_forecast": lambda args: _get_openmeteo_aq_forecast(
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
