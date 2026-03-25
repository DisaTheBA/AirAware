"""Static data, constants, and configuration for the AirAware frontend."""

from pathlib import Path

# API base URLs
COSMOSDB_API_URL = "http://127.0.0.1:8001"
AIR_QUALITY_API_URL = "http://127.0.0.1:8000"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# When an API call fails: show error (True) to debug, or suppress (False).
SHOW_ERROR_ON_API_FAIL = True

# Auth token cache (persists refresh_token across session-state loss)
AUTH_CACHE_PATH = Path(__file__).resolve().parent / ".auth_tokens.json"

# Project root (for Chatbot imports)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHATBOT_DIR = PROJECT_ROOT / "Chatbot"

# City name -> (lat, lon) for Open-Meteo weather
WEATHER_COORDS = {
    "London": (51.51, -0.13),
    "Cape Town": (-33.93, 18.42),
    "Zagreb": (45.81, 15.98),
    "Berlin": (52.52, 13.41),
    "Madrid": (40.42, -3.70),
}

# City display name -> (country code, locality) for the air quality API
CITY_TO_API = {
    "Cape Town": ("ZA", "cape_town"),
    "London": ("GB", "london"),
    "Zagreb": ("HR", "zagreb"),
    "Berlin": ("DE", "berlin"),
    "Madrid": ("ES", "madrid"),
}

# Display name -> API parameter name
PARAM_TO_API = {
    "PM2.5": "pm25",
    "PM10": "pm10",
    "NO2": "no2",
    "O3": "o3",
    "SO2": "so2",
    "CO": "co",
}

CITIES = ["Cape Town", "London", "Zagreb", "Berlin", "Madrid"]
PARAMETERS = ["PM2.5", "PM10", "NO2", "O3", "SO2", "CO"]

POLLUTANT_INFO = {
    "PM2.5": "Fine particles small enough to travel deep into the lungs when inhaled. They are commonly produced by vehicle exhaust, smoke, and industrial emissions. To reduce exposure, limit outdoor activity during high pollution levels and avoid areas with heavy traffic or smoke.",

    "PM10": "Larger airborne particles such as dust, pollen, and construction debris that can irritate the nose, throat, and lungs. They often come from construction sites, roads, and windy conditions. Reduce exposure by avoiding dusty areas and keeping windows closed during dust storms or heavy pollution.",

    "NO2": "A gas mainly produced by vehicle engines and industrial combustion. High levels can irritate the lungs and worsen respiratory conditions. Reduce exposure by avoiding busy roads during peak traffic and spending less time in areas with heavy vehicle emissions.",

    "O3": "A harmful gas formed when sunlight reacts with pollutants from vehicles and industry. It can irritate the lungs and make breathing difficult, especially during hot sunny days. Reduce exposure by limiting outdoor activity during high ozone alerts, particularly in the afternoon.",

    "SO2": "A gas released mainly from burning fossil fuels in power plants and industrial facilities. It can irritate the airways and trigger breathing problems. Reduce exposure by staying indoors when pollution levels are high and avoiding areas near heavy industrial emissions.",

    "CO": "A colorless, odorless gas produced when fuels such as petrol, gas, or wood burn without enough oxygen. High exposure can reduce oxygen delivery in the body and be dangerous in enclosed spaces. Reduce risk by ensuring good ventilation and avoiding running vehicles or fuel-burning equipment in closed areas.",
}

SHORT_INFO = {
    "PM2.5": "Very fine particles",
    "PM10": "Dust and pollen particles",
    "NO2": "Traffic-related gas",
    "O3": "Ground-level ozone",
    "SO2": "Combustion-related gas",
    "CO": "Toxic combustion gas",
}

UNITS = {
    "PM2.5": "ug/m3",
    "PM10": "ug/m3",
    "NO2": "ug/m3",
    "O3": "ug/m3",
    "SO2": "ug/m3",
    "CO": "mg/m3",
}

WHO_GUIDELINES = {
    "PM2.5": 5,
    "PM10": 15,
    "NO2": 10,
    "O3": 60,
    "SO2": 40,
    "CO": 4,
}

NEW_GUIDELINES = {
    "PM2.5": 15,
    "PM10": 45,
    "NO2": 25,
    "O3": 60,
    "SO2": 20,
    "CO": 1,
}

POLLUTANT_IMAGES = {
    "PM2.5": "images/urban_smog.webp",
    "PM10": "images/construction_dust.jpg",
    "NO2": "images/traffic_congestion.jpg",
    "O3": "images/sunlight_pollution.webp",
    "SO2": "images/fossil_fuels.jpg",
    "CO": "images/car_fume.webp",
}

STATUS_THRESHOLDS = {
    "PM2.5": [(15, "Good"), (35, "Moderate"), (999, "High")],
    "PM10": [(45, "Good"), (75, "Moderate"), (999, "High")],
    "NO2": [(25, "Good"), (40, "Moderate"), (999, "High")],
    "O3": [(60, "Good"), (100, "Moderate"), (999, "High")],
    "SO2": [(20, "Good"), (35, "Moderate"), (999, "High")],
    "CO": [(1.0, "Good"), (2.0, "Moderate"), (999, "High")],
}
