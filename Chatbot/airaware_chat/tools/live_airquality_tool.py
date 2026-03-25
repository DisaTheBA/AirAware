"""live air quality tool — calls the AirAware API for current air quality data.

the api serves live AQ data from Open-Meteo's Air Quality API (no key needed).
this tool gives the live agent current pollutant readings and recent daily trends.
"""

import json
import logging

import requests

from airaware_chat.config import API_BASE_URL

logger = logging.getLogger("airaware.tools.live_aq")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_airquality",
            "description": (
                "get current air quality readings for a city. returns all "
                "pollutants (PM2.5, PM10, NO2, O3, SO2, CO) with values, "
                "units, and WHO guideline comparisons. use for questions "
                "about current pollution levels."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "city name, lowercase, e.g. 'london', 'cape_town'",
                    },
                    "country": {
                        "type": "string",
                        "description": "country name, uppercase, e.g. 'GB', 'ZA'",
                    },
                },
                "required": ["city", "country"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_airquality",
            "description": (
                "get recent daily air quality averages for a city over the "
                "last N days. each day includes avg, min, max for all "
                "pollutants. useful for recent trends and context."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "city name, lowercase",
                    },
                    "country": {
                        "type": "string",
                        "description": "country name, uppercase, e.g. 'GB', 'ZA'",
                    },
                    "parameter": {
                        "type": "string",
                        "description": "pollutant name, e.g. 'pm25', 'pm10', 'no2', 'o3', 'so2', 'co'",
                    },
                    "days": {
                        "type": "integer",
                        "description": "number of recent days, 1-14 (default 7)",
                    },
                },
                "required": ["city", "country", "parameter"],
            },
        },
    },
]


def _get(url: str, params: dict | None = None) -> dict:
    """make a get request to the airaware api."""
    try:
        r = requests.get(url, params=params, timeout=15)
        if r.status_code != 200:
            try:
                detail = r.json().get("detail", f"http {r.status_code}")
            except (ValueError, AttributeError):
                detail = f"http {r.status_code} (empty response)"
            return {"error": detail}
        if not r.text.strip():
            return {"error": "api returned empty response"}
        return r.json()
    except requests.ConnectionError:
        return {"error": "api is not reachable. is the server running? (uvicorn main:app)"}


def _get_current_airquality(country: str, city: str) -> dict:
    return _get(f"{API_BASE_URL}/air-quality/{country}/{city}/summary")


def _get_recent_airquality(country: str,city: str, parameter: str, days: int = 7) -> dict:
    return _get(f"{API_BASE_URL}/air-quality/{country}/{city}/{parameter}/daily/latest", {"days": days})


_HANDLERS = {
    "get_current_airquality": lambda args: _get_current_airquality(args["country"], args["city"]),
    "get_recent_airquality": lambda args: _get_recent_airquality(
        args["country"],
        args["city"], args["parameter"], args.get("days", 7)),
}


def execute(name: str, arguments: str) -> str:
    """dispatch a tool call by name. returns json string."""
    args = json.loads(arguments) if arguments else {}
    if name not in _HANDLERS:
        return json.dumps({"error": f"unknown tool: {name}"})
    try:
        result = _HANDLERS[name](args)
        return json.dumps(result)
    except Exception as e:
        logger.error("tool %s failed: %s", name, e)
        return json.dumps({"error": str(e)})
