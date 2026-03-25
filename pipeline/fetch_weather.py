"""
Fetch current weather and 7-day daily forecast from Open-Meteo.
Free API, no key required.

Docs: https://open-meteo.com/en/docs
"""

import requests
from datetime import date

CITIES: dict[str, dict] = {
    "london":    {"lat": 51.51,  "lon": -0.13,  "country": "GB"},
    "cape_town": {"lat": -33.93, "lon": 18.42,  "country": "ZA"},
    "zagreb":    {"lat": 45.81,  "lon": 15.98,  "country": "HR"},
    "berlin":    {"lat": 52.52,  "lon": 13.41,  "country": "DE"},
    "madrid":    {"lat": 40.42,  "lon": -3.70,  "country": "ES"},
}

BASE_URL = "https://api.open-meteo.com/v1/forecast"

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
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
}


def _wmo_to_condition(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WMO_DESCRIPTIONS.get(code, f"WMO code {code}")


def fetch_current_weather(locality: str) -> dict:
    """Return current weather for a supported city."""
    city = CITIES.get(locality.lower())
    if not city:
        raise ValueError(
            f"Unsupported locality '{locality}'. "
            f"Supported: {', '.join(CITIES)}"
        )

    params = {
        "latitude": city["lat"],
        "longitude": city["lon"],
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code",
        "timezone": "UTC",
    }
    resp = requests.get(BASE_URL, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    current = data["current"]
    return {
        "locality": locality.lower(),
        "country": city["country"],
        "date": current["time"][:10],
        "temp_c": current["temperature_2m"],
        "humidity_pct": current["relative_humidity_2m"],
        "wind_kph": current["wind_speed_10m"],
        "rain_mm": current["precipitation"],
        "condition": _wmo_to_condition(current.get("weather_code")),
    }


def fetch_daily_forecast(locality: str, days: int = 7) -> list[dict]:
    """Return daily forecast for a supported city (1-7 days)."""
    city = CITIES.get(locality.lower())
    if not city:
        raise ValueError(
            f"Unsupported locality '{locality}'. "
            f"Supported: {', '.join(CITIES)}"
        )

    days = max(1, min(days, 7))

    params = {
        "latitude": city["lat"],
        "longitude": city["lon"],
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,weather_code",
        "timezone": "UTC",
        "forecast_days": days,
    }
    resp = requests.get(BASE_URL, params=params, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    daily = data["daily"]
    forecast = []
    for i in range(len(daily["time"])):
        temp_max = daily["temperature_2m_max"][i]
        temp_min = daily["temperature_2m_min"][i]
        forecast.append({
            "date": daily["time"][i],
            "temp_c": round((temp_max + temp_min) / 2, 1) if temp_max is not None and temp_min is not None else None,
            "temp_max_c": temp_max,
            "temp_min_c": temp_min,
            "wind_kph": daily["wind_speed_10m_max"][i],
            "rain_mm": daily["precipitation_sum"][i],
            "condition": _wmo_to_condition(daily["weather_code"][i]),
        })

    return forecast


if __name__ == "__main__":
    import json

    for city_name in CITIES:
        print(f"\n=== {city_name.upper()} ===")
        current = fetch_current_weather(city_name)
        print("Current:", json.dumps(current, indent=2))
        forecast = fetch_daily_forecast(city_name, days=3)
        print("Forecast:", json.dumps(forecast, indent=2))
