"""weather forecast tool — calls the AirAware API for weather data."""

import json
import logging

import requests

from airaware_chat.config import API_BASE_URL

logger = logging.getLogger("airaware.tools.weather")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather_forecast",
            "description": "get daily weather forecast for 1-7 days ahead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "city name, lowercase"},
                    "days": {"type": "integer", "description": "forecast days, 1-7 (default 7)"},
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_weather",
            "description": "get current weather conditions for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string", "description": "city name, lowercase"}},
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_supported_cities",
            "description": "list all cities supported by the weather endpoints.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


def _get(url: str, params: dict | None = None) -> dict:
    try:
        r = requests.get(url, params=params, timeout=10)
        if r.status_code != 200:
            return {"error": r.json().get("detail", f"http {r.status_code}")}
        return r.json()
    except requests.ConnectionError:
        return {"error": "api is not reachable. is the server running? (uvicorn main:app)"}


_HANDLERS = {
    "get_weather_forecast": lambda args: _get(f"{API_BASE_URL}/weather/{args['city']}/forecast", {"days": args.get("days", 7)}),
    "get_current_weather": lambda args: _get(f"{API_BASE_URL}/weather/{args['city']}/current"),
    "get_supported_cities": lambda args: _get(f"{API_BASE_URL}/weather/cities"),
}


def execute(name: str, arguments: str) -> str:
    args = json.loads(arguments) if arguments else {}
    if name not in _HANDLERS:
        return json.dumps({"error": f"unknown tool: {name}"})
    try:
        result = _HANDLERS[name](args)
        return json.dumps(result)
    except Exception as e:
        logger.error(f"tool {name} failed: {e}")
        return json.dumps({"error": str(e)})
