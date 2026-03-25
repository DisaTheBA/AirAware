"""
Fetch OpenAQ monitoring locations for target cities and save to localities.json.

Target cities:
  - London        (GB, country_id=79)
  - City of Cape Town (ZA, country_id=37)
  - Zagreb        (HR, country_id=103)
  - Berlin        (DE, country_id=50)
  - Madrid        (ES, country_id=67)

Usage:
    python fetch_localities.py
"""

import json
import os
import random
import time

import requests
from dotenv import load_dotenv

load_dotenv()

HEADERS = {"X-API-Key": os.getenv("OPENAQ_API_KEY") or os.getenv("OpenAQ_API_Key")}

TARGETS = [
    {"country_id": 79,  "locality_names": ["London"],             "label": "London (GB)"},
    {"country_id": 37, "locality_names": ["City of Cape Town", "Cape Town"], "label": "Cape Town (ZA)"},
    {"country_id": 103,  "locality_names": ["Zagreb"],             "label": "Zagreb (HR)"},
    {"country_id": 50,  "locality_names": ["Berlin"],             "label": "Berlin (DE)"},
    {"country_id": 67,  "locality_names": ["Madrid"],             "label": "Madrid (ES)"},
]

BASE_URL = "https://api.openaq.org/v3/locations"
MAX_STATIONS_PER_LOCALITY = 4


def fetch_country_locations(country_id: int, page: int = 1, limit: int = 100) -> dict:
    resp = requests.get(
        BASE_URL,
        headers=HEADERS,
        params={"countries_id": country_id, "page": page, "limit": limit},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_all_for_country(country_id: int) -> list[dict]:
    """Paginate through all locations for a country."""
    all_locations = []
    page = 1
    while True:
        data = fetch_country_locations(country_id, page=page)
        results = data.get("results", [])
        if not results:
            break
        all_locations.extend(results)
        if len(results) < 100:
            break
        page += 1
        time.sleep(0.5)
    return all_locations


def main():
    all_localities = []

    for target in TARGETS:
        print(f"\nFetching locations for {target['label']} (country_id={target['country_id']})...")
        locations = fetch_all_for_country(target["country_id"])
        print(f"  Total locations in country: {len(locations)}")

        matched = [
            loc for loc in locations
            if loc.get("locality") in target["locality_names"]
            and loc.get("isMonitor", False)
            and not loc.get("isMobile", True)
        ]
        print(f"  Matched monitor stations: {len(matched)}")

        if len(matched) > MAX_STATIONS_PER_LOCALITY:
            matched = random.sample(matched, MAX_STATIONS_PER_LOCALITY)
            print(f"  Sampled down to {MAX_STATIONS_PER_LOCALITY} station(s)")

        for loc in matched:
            sensors = loc.get("sensors", [])
            param_names = [s["parameter"]["name"] for s in sensors]
            print(f"    - {loc['name']} (id={loc['id']}) — sensors: {', '.join(param_names)}")

        all_localities.extend(matched)

    data_dir = os.path.join(os.path.dirname(__file__), "data")
    os.makedirs(data_dir, exist_ok=True)
    out_path = os.path.join(data_dir, "localities.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_localities, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(all_localities)} location(s) to {out_path}")

    fn_data_dir = os.path.join(os.path.dirname(__file__), "function_app", "data")
    os.makedirs(fn_data_dir, exist_ok=True)
    fn_path = os.path.join(fn_data_dir, "localities.json")
    with open(fn_path, "w", encoding="utf-8") as f:
        json.dump(all_localities, f, indent=2, ensure_ascii=False)
    print(f"Copied to {fn_path}")


if __name__ == "__main__":
    main()
