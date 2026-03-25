# Additional Data Sources — What the Chatbot Needs

## Why We Need These

The chatbot currently has historical AQ data from Azure Blob (past), but needs
weather data (present + future) and live AQ readings (present) to power the
AQ Forecast Agent's predictions.

```
                    PAST                    NOW                 FUTURE
                     │                       │                    │
Azure Blob      ████████████████             │                    │
(monthly AQ)    2020 ──────── 2025           │                    │
                                             │                    │
OpenAQ                                  █████│                    │
(live AQ)                          "PM2.5 is 85 right now"        │
                                             │                    │
Open-Meteo                              █████│████████████████████│
(weather)                       "12°C, rain" │ "7-day forecast"   │
                                             │                    │
Forecast Agent                               └── weather + seasonal baselines
                                                  = predicted AQ for coming days
```

---

## 1. Open-Meteo (Weather) — free, no API key

**Docs:** https://open-meteo.com/en/docs

**What the chatbot needs:**

- **Current weather** for a city: temperature (°C), humidity (%), wind speed (kph), rainfall (mm), condition description
- **Daily forecast** for a city: same fields, for the next 1–7 days

**JSON shape the chatbot expects per day:**

```json
{
  "date": "2026-03-10",
  "temp_c": 12.5,
  "humidity_pct": 78,
  "wind_kph": 14.2,
  "rain_mm": 2.1,
  "condition": "Light rain"
}
```

**Cities we support:**

| City | Latitude | Longitude |
|------|----------|-----------|
| London | 51.51 | -0.13 |
| Cape Town | -33.93 | 18.42 |
| Delhi | 28.61 | 77.21 |
| Beijing | 39.91 | 116.40 |
| New York | 40.71 | -74.01 |
| Tokyo | 35.68 | 139.69 |

---

## 2. OpenAQ (Live Air Quality) — free with registration

**Docs:** https://docs.openaq.org/

**What the chatbot needs:**

- **Current pollutant readings** for a city: PM2.5, PM10, NO2, O3, SO2, CO
- All in µg/m³ with a timestamp

**JSON shape the chatbot expects:**

```json
{
  "city": "delhi",
  "country_code": "IN",
  "timestamp": "2026-03-09T14:00:00Z",
  "readings": {
    "pm25": 85.2,
    "pm10": 142.0,
    "no2": 38.5,
    "o3": 22.1,
    "so2": 12.0,
    "co": 1.2
  },
  "unit": "ug/m3"
}
```

Same 6 cities as above.

---

## Priority

1. **Open-Meteo weather** first — the Forecast Agent needs this most (currently runs on dummy data)
2. **OpenAQ realtime** second — enhances the Air Quality Agent with live readings
