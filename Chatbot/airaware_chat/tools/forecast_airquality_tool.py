"""forecast air quality tool — calls the analytics API endpoints for pre-calculated forecasts.

all predictions are produced by the analytics team's pipeline and served via
analytics_routes.py under the /analytics/ prefix. supports any location available
in the analytics API by accepting country and city as tool parameters.

endpoints consumed:
  GET /analytics/{country}/{locality}/v0_airaware_forecast   — 7-day daily forecast
  GET /analytics/{country}/{locality}/{parameter}/forecast   — 6-month forecast
  GET /analytics/{country}/{locality}/user-summary           — current status + trend
  GET /analytics/{country}/{locality}/long-term-trends       — historical direction
  GET /analytics/{country}/{locality}/{parameter}/temporal-patterns — seasonal patterns
  GET /analytics/{country}/{locality}/exceedances            — WHO breach history
"""

import json
import logging

import requests

from airaware_chat.config import API_BASE_URL

logger = logging.getLogger("airaware.tools.forecast_aq")

_LOCATION_PARAMS = {
    "country": {
        "type": "string",
        "description": "ISO 3166-1 alpha-2 country code, e.g. 'GB', 'ZA'",
    },
    "city": {
        "type": "string",
        "description": "locality name, lowercase with underscores, e.g. 'london', 'cape_town'",
    },
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_airquality_forecast",
            "description": (
                "get a daily air quality forecast for a city for the next 1-7 days. "
                "returns predictions for PM2.5, PM10, NO2, and O3 with 95% confidence "
                "intervals, tomorrow's overall status, and a ready-made chatbot summary. "
                "use this first for any question about what air quality will be like "
                "in the coming days."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    **_LOCATION_PARAMS,
                    "days": {
                        "type": "integer",
                        "description": "number of forecast days, 1-7 (default 7)",
                    },
                },
                "required": ["country", "city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_monthly_forecast",
            "description": (
                "get a 6-month ahead forecast for a single pollutant in a city. "
                "uses linear trend and seasonal decomposition. returns forecast values "
                "with 95% confidence intervals and the long-term trend direction. "
                "use for questions about months ahead or whether conditions will improve."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    **_LOCATION_PARAMS,
                    "parameter": {
                        "type": "string",
                        "enum": ["pm25", "pm10", "no2", "o3", "so2", "co"],
                        "description": "pollutant to forecast",
                    },
                    "periods": {
                        "type": "integer",
                        "description": "number of months to forecast, 1-6 (default 6)",
                    },
                },
                "required": ["country", "city", "parameter"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_summary",
            "description": (
                "get a plain-language current status and trend summary for all "
                "pollutants in a city. includes status label (Good / Moderate / Poor), "
                "recent trend (Improving / Stable / Worsening), health message, "
                "baseline comparison (above / below normal), and stability. "
                "use to give context before or alongside a forecast."
            ),
            "parameters": {
                "type": "object",
                "properties": {**_LOCATION_PARAMS},
                "required": ["country", "city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_long_term_trends",
            "description": (
                "get the long-term trend direction (Improving / Stable / Worsening) "
                "for each pollutant in a city based on full historical data. "
                "use for questions like 'is the air getting cleaner over time?' "
                "or 'has NO2 been improving year on year?'"
            ),
            "parameters": {
                "type": "object",
                "properties": {**_LOCATION_PARAMS},
                "required": ["country", "city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_seasonal_patterns",
            "description": (
                "get seasonal and weekday pollution patterns for a single pollutant "
                "in a city. returns the worst and best month, worst and best weekday, "
                "and a full monthly profile. use for questions about the best time of "
                "year to visit, which season is worst, or why pollution spikes in winter."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    **_LOCATION_PARAMS,
                    "parameter": {
                        "type": "string",
                        "enum": ["pm25", "pm10", "no2", "o3", "so2", "co"],
                        "description": "pollutant to analyse",
                    },
                },
                "required": ["country", "city", "parameter"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_exceedance_report",
            "description": (
                "get a WHO guideline exceedance report for all pollutants in a city. "
                "returns how many days each pollutant has exceeded safe limits, "
                "the current exceedance streak, and the longest streak on record. "
                "use for questions about how often a city's air is unsafe or whether "
                "it meets WHO standards."
            ),
            "parameters": {
                "type": "object",
                "properties": {**_LOCATION_PARAMS},
                "required": ["country", "city"],
            },
        },
    },
]


def _base(country: str, city: str) -> str:
    return f"{API_BASE_URL}/analytics/{country}/{city}"


def _get(url: str, params: dict | None = None) -> dict:
    """make a get request to the analytics api."""
    try:
        r = requests.get(url, params=params, timeout=30)
        if r.status_code != 200:
            try:
                detail = r.json().get("detail", f"http {r.status_code}")
            except (ValueError, AttributeError):
                detail = f"http {r.status_code}"
            return {"error": detail}
        return r.json()
    except requests.ConnectionError:
        return {"error": "analytics api is not reachable. is the server running?"}


def _get_airquality_forecast(country: str, city: str, days: int = 7) -> dict:
    return _get(f"{_base(country, city)}/v0_airaware_forecast", {"days": days})


def _get_monthly_forecast(country: str, city: str, parameter: str, periods: int = 6) -> dict:
    return _get(f"{_base(country, city)}/{parameter}/forecast", {"periods": periods})


def _get_current_summary(country: str, city: str) -> dict:
    return _get(f"{_base(country, city)}/user-summary")


def _get_long_term_trends(country: str, city: str) -> dict:
    return _get(f"{_base(country, city)}/long-term-trends")


def _get_seasonal_patterns(country: str, city: str, parameter: str) -> dict:
    return _get(f"{_base(country, city)}/{parameter}/temporal-patterns")


def _get_exceedance_report(country: str, city: str) -> dict:
    return _get(f"{_base(country, city)}/exceedances")


_HANDLERS = {
    "get_airquality_forecast": lambda args: _get_airquality_forecast(
        args["country"], args["city"], args.get("days", 7)
    ),
    "get_monthly_forecast": lambda args: _get_monthly_forecast(
        args["country"], args["city"], args["parameter"], args.get("periods", 6)
    ),
    "get_current_summary": lambda args: _get_current_summary(args["country"], args["city"]),
    "get_long_term_trends": lambda args: _get_long_term_trends(args["country"], args["city"]),
    "get_seasonal_patterns": lambda args: _get_seasonal_patterns(
        args["country"], args["city"], args["parameter"]
    ),
    "get_exceedance_report": lambda args: _get_exceedance_report(args["country"], args["city"]),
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
