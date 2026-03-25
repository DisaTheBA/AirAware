"""
Analytics services — pure data functions extracted from the analytics notebooks.

All functions return dicts/lists ready for JSON serialization.
No matplotlib, no file I/O, no blob writes.
"""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from typing import Any, Hashable

import numpy as np
import pandas as pd

from services.services import (
    POLLUTANTS,
    WHO_GUIDELINES,
    get_latest_daily,
    try_read_parquet,
    build_blob_path,
    _get_container,
)

PARAMETER_LABELS = {
    "pm25": "PM2.5", "pm10": "PM10", "no2": "NO2",
    "o3": "O3", "so2": "SO2", "co": "CO",
}

STATUS_THRESHOLDS: dict[str, dict] = {
    "pm25": {"good": 15, "moderate": 25, "unit": "µg/m³", "source": "WHO 24h mean"},
    "pm10": {"good": 45, "moderate": 75, "unit": "µg/m³", "source": "WHO 24h mean"},
    "no2":  {"good": 25, "moderate": 50, "unit": "µg/m³", "source": "WHO 24h mean"},
    "o3":   {"good": 100, "moderate": 140, "unit": "µg/m³", "source": "WHO 8h mean"},
    "so2":  {"good": 40, "moderate": 80, "unit": "µg/m³", "source": "WHO 24h mean"},
    "co":   {"good": 4000, "moderate": 8000, "unit": "µg/m³", "source": "WHO 24h mean"},
}

FORECAST_TARGET_PARAMS = ("pm25", "pm10", "no2", "o3")


# Lightweight in‑process cache for expensive analytics computations.
#
# Many chatbot/UI calls hit the same country/locality combinations repeatedly
# within short windows. Caching final JSON‑serialisable results (rather than
# raw DataFrames) keeps things fast without risking mutation of shared objects.
_ANALYTICS_CACHE: dict[tuple[Hashable, ...], tuple[float, Any]] = {}
_ANALYTICS_CACHE_TTL_SECONDS = 120.0


def _cache_get(key: tuple[Hashable, ...]) -> Any | None:
    now = time.time()
    entry = _ANALYTICS_CACHE.get(key)
    if not entry:
        return None
    ts, value = entry
    if now - ts > _ANALYTICS_CACHE_TTL_SECONDS:
        _ANALYTICS_CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: tuple[Hashable, ...], value: Any) -> Any:
    _ANALYTICS_CACHE[key] = (time.time(), value)
    return value


# ---------------------------------------------------------------------------
# Data loading helpers
# ---------------------------------------------------------------------------

def _discover_params(country: str, locality: str) -> list[str]:
    """Return sorted list of available parameter names for a location."""
    container = _get_container()
    prefix = f"air_quality/country={country}/locality={locality}/"
    params = set()
    for b in container.list_blobs(name_starts_with=prefix):
        for seg in b.name.split("/"):
            if seg.startswith("parameter="):
                params.add(seg.split("=", 1)[1])
    return sorted(params)


def _load_historical(country: str, locality: str, parameter: str,
                     start_year: int = 2016) -> pd.DataFrame:
    end_year = datetime.now(timezone.utc).year
    frames = []
    for year in range(start_year, end_year + 1):
        df = try_read_parquet(build_blob_path(country, locality, parameter, year))
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    return combined.sort_values("datetime_from").reset_index(drop=True)


def _load_daily(country: str, locality: str, parameter: str) -> pd.DataFrame:
    container = _get_container()
    prefix = (
        f"air_quality/country={country}/locality={locality}/"
        f"parameter={parameter}/"
    )
    daily_blobs = [
        b.name for b in container.list_blobs(name_starts_with=prefix)
        if "daily.parquet" in b.name
    ]
    if not daily_blobs:
        return pd.DataFrame()
    frames = [try_read_parquet(p) for p in daily_blobs]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    return combined.sort_values("datetime_from").reset_index(drop=True)


def _best_data(daily: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    """Prefer daily data when available, otherwise fall back to monthly."""
    return daily if not daily.empty else monthly


# ---------------------------------------------------------------------------
# Status / trend / health labelling
# ---------------------------------------------------------------------------

def _status_label(parameter: str, value: float) -> str:
    t = STATUS_THRESHOLDS.get(parameter)
    if t is None:
        return "Unknown"
    if value <= t["good"]:
        return "Good"
    if value <= t["moderate"]:
        return "Moderate"
    return "Poor"


def _trend_label(week_change: float | None, tolerance: float = 0.5) -> str:
    if week_change is None or pd.isna(week_change):
        return "Stable"
    if week_change > tolerance:
        return "Worsening"
    if week_change < -tolerance:
        return "Improving"
    return "Stable"


def _health_message(status: str) -> str:
    return {
        "Good": "Air quality is generally okay for most people.",
        "Moderate": (
            "Air quality is acceptable, but sensitive groups "
            "should be a little careful."
        ),
        "Poor": (
            "Air pollution is high today. People with breathing "
            "conditions should limit outdoor activity."
        ),
    }.get(status, "Air quality information is unavailable.")


def _baseline_label(z: float | None) -> str:
    if z is None or pd.isna(z):
        return "no baseline available"
    if z <= -1.5:
        return "well below normal"
    if z <= -0.5:
        return "below normal"
    if z <= 0.5:
        return "within usual range"
    if z <= 1.5:
        return "above normal"
    return "much higher than normal"


def _stability_label(volatility: float | None) -> str:
    if volatility is None or pd.isna(volatility):
        return "Unknown"
    if volatility < 5:
        return "Stable"
    if volatility < 10:
        return "Moderately variable"
    return "Unstable"


def _safe_float(value: float | int | None, digits: int = 2) -> float:
    if value is None or pd.isna(value):
        return 0.0
    return round(float(value), digits)


def _load_recent_daily(
    country: str,
    locality: str,
    parameter: str,
    history_days: int,
) -> pd.DataFrame:
    """Load a bounded recent daily window to keep endpoint reads lightweight."""
    lookback_months = max(1, math.ceil(history_days / 28) + 1)
    try:
        daily = get_latest_daily(
            country=country,
            locality=locality,
            parameter=parameter,
            days=history_days,
            lookback_months=lookback_months,
        )
    except FileNotFoundError:
        return pd.DataFrame()

    if daily.empty:
        return pd.DataFrame()

    df = daily.copy()
    df["datetime_from"] = pd.to_datetime(df["datetime_from"], utc=True, errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return (
        df.dropna(subset=["datetime_from", "value"])
        .sort_values("datetime_from")
        .reset_index(drop=True)
    )


def _forecast_message(parameter: str, today_val: float, tomorrow_val: float) -> str:
    label = PARAMETER_LABELS.get(parameter, parameter).upper()
    status = _status_label(parameter, tomorrow_val)
    delta = tomorrow_val - today_val
    if abs(delta) < 0.25:
        trend = "about the same"
    elif delta > 0:
        trend = "higher"
    else:
        trend = "lower"
    return (
        f"{label} is expected to be {tomorrow_val:.1f} tomorrow ({status}), "
        f"{trend} than today ({today_val:.1f})."
    )


# ---------------------------------------------------------------------------
# Core metric computation (operates on a single-parameter DataFrame)
# ---------------------------------------------------------------------------

def _compute_metrics(df: pd.DataFrame, parameter: str) -> pd.DataFrame:
    """Add rolling averages, deltas, and exceedance flags."""
    result = df.copy()
    result["value"] = pd.to_numeric(result["value"], errors="coerce")
    result["rolling_7d"] = result["value"].rolling(7, min_periods=1).mean()
    result["rolling_14d"] = result["value"].rolling(14, min_periods=1).mean()
    result["rolling_30d"] = result["value"].rolling(30, min_periods=1).mean()
    result["day_over_day_change"] = result["value"].diff()
    result["week_over_week_change"] = result["value"].diff(7)

    t = STATUS_THRESHOLDS.get(parameter)
    if t is not None:
        result["exceeds_guideline"] = result["value"] > t["good"]
        result["guideline_limit"] = t["good"]

    return result


# ---------------------------------------------------------------------------
# Exceedance streaks
# ---------------------------------------------------------------------------

def _exceedance_streaks(df: pd.DataFrame, parameter: str) -> dict:
    t = STATUS_THRESHOLDS.get(parameter)
    limit = t["good"] if t else None
    if limit is None or "value" not in df.columns or df.empty:
        return {
            "parameter": parameter,
            "guideline_limit": None,
            "current_streak": 0,
            "longest_streak": 0,
            "total_exceedance_days": 0,
            "exceedance_pct": 0.0,
        }

    exceeds = (df["value"] > limit).astype(int)
    total_exceedance = int(exceeds.sum())

    groups = exceeds.ne(exceeds.shift()).cumsum()
    streaks = exceeds.groupby(groups).agg(["sum", "count"])
    exc_streaks = streaks[streaks["sum"] > 0]["count"]
    longest = int(exc_streaks.max()) if not exc_streaks.empty else 0

    current = 0
    if exceeds.iloc[-1] == 1:
        for v in reversed(exceeds.values):
            if v == 1:
                current += 1
            else:
                break

    return {
        "parameter": parameter,
        "guideline_limit": limit,
        "current_streak": current,
        "longest_streak": longest,
        "total_exceedance_days": total_exceedance,
        "exceedance_pct": round(total_exceedance / len(df) * 100, 1) if len(df) > 0 else 0.0,
    }


# ---------------------------------------------------------------------------
# Linear trend analysis
# ---------------------------------------------------------------------------

def _trend_analysis(df: pd.DataFrame, parameter: str) -> dict:
    s = df[["datetime_from", "value"]].dropna().sort_values("datetime_from").reset_index(drop=True)
    if len(s) < 3:
        return {
            "parameter": parameter,
            "slope_per_period": None,
            "direction": "Unknown",
            "data_points": len(s),
            "earliest": None,
            "latest": None,
        }

    t = np.arange(len(s), dtype=float)
    y = s["value"].values.astype(float)
    coeffs = np.polyfit(t, y, deg=1)
    slope = float(coeffs[0])

    if abs(slope) < 0.01:
        direction = "Stable"
    elif slope > 0:
        direction = "Worsening"
    else:
        direction = "Improving"

    return {
        "parameter": parameter,
        "slope_per_period": round(slope, 4),
        "direction": direction,
        "data_points": len(s),
        "earliest": str(s["datetime_from"].iloc[0].date()),
        "latest": str(s["datetime_from"].iloc[-1].date()),
    }


# ---------------------------------------------------------------------------
# Forecast (linear trend + seasonal decomposition)
# ---------------------------------------------------------------------------

def _forecast(df: pd.DataFrame, parameter: str, periods: int = 6) -> list[dict]:
    s = df[["datetime_from", "value"]].dropna().sort_values("datetime_from").reset_index(drop=True)
    if len(s) < 6:
        return []

    t = np.arange(len(s), dtype=float)
    y = s["value"].values.astype(float)
    coeffs = np.polyfit(t, y, deg=1)
    trend = np.polyval(coeffs, t)
    residuals = y - trend

    seasonal = np.zeros(12)
    months = s["datetime_from"].dt.month.values
    for m in range(1, 13):
        mask = months == m
        if mask.any():
            seasonal[m - 1] = residuals[mask].mean()

    final_res = residuals - np.array([seasonal[m - 1] for m in months])
    residual_std = float(np.std(final_res))

    n = len(s)
    last_date = s["datetime_from"].iloc[-1]
    future_t = np.arange(n, n + periods, dtype=float)
    trend_future = np.polyval(coeffs, future_t)
    last_m = last_date.month
    future_months = [(last_m + i) % 12 or 12 for i in range(1, periods + 1)]
    seasonal_future = np.array([seasonal[m - 1] for m in future_months])
    forecast_vals = trend_future + seasonal_future

    dates = pd.date_range(last_date + pd.DateOffset(months=1), periods=periods, freq="MS")
    return [
        {
            "date": str(dates[i].date()),
            "forecast": round(float(forecast_vals[i]), 2),
            "lower_95ci": round(float(forecast_vals[i] - 1.96 * residual_std), 2),
            "upper_95ci": round(float(forecast_vals[i] + 1.96 * residual_std), 2),
        }
        for i in range(periods)
    ]


# ---------------------------------------------------------------------------
# Temporal patterns
# ---------------------------------------------------------------------------

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _temporal_patterns(daily_df: pd.DataFrame, monthly_df: pd.DataFrame,
                       parameter: str) -> dict:
    result: dict = {"parameter": parameter}

    if not daily_df.empty and len(daily_df) >= 7:
        df = daily_df.copy()
        df["weekday"] = df["datetime_from"].dt.dayofweek
        profile = df.groupby("weekday")["value"].mean()
        result["weekday_profile"] = {
            WEEKDAY_NAMES[int(k)]: round(float(v), 2)
            for k, v in profile.items()
        }
        result["worst_weekday"] = WEEKDAY_NAMES[int(profile.idxmax())]
        result["best_weekday"] = WEEKDAY_NAMES[int(profile.idxmin())]

    if not monthly_df.empty:
        df = monthly_df.copy()
        df["month_num"] = df["datetime_from"].dt.month
        profile = df.groupby("month_num")["value"].mean()
        result["seasonal_profile"] = {
            MONTH_NAMES[int(k) - 1]: round(float(v), 2)
            for k, v in profile.items()
        }
        result["worst_month"] = MONTH_NAMES[int(profile.idxmax()) - 1]
        result["best_month"] = MONTH_NAMES[int(profile.idxmin()) - 1]

    if not daily_df.empty and "min" in daily_df.columns and "max" in daily_df.columns:
        daily_df = daily_df.copy()
        daily_df["min"] = pd.to_numeric(daily_df["min"], errors="coerce")
        daily_df["max"] = pd.to_numeric(daily_df["max"], errors="coerce")
        daily_range = daily_df["max"] - daily_df["min"]
        result["avg_daily_min"] = round(float(daily_df["min"].mean()), 1)
        result["avg_daily_max"] = round(float(daily_df["max"].mean()), 1)
        result["avg_daily_range"] = round(float(daily_range.mean()), 1)

    return result


# ---------------------------------------------------------------------------
# Data coverage
# ---------------------------------------------------------------------------

def _data_coverage(df: pd.DataFrame, parameter: str) -> dict:
    if df.empty:
        return {
            "parameter": parameter,
            "total_records": 0,
            "date_from": None,
            "date_to": None,
            "year_span": 0,
            "years_with_data": 0,
            "gap_years": [],
        }
    date_min = df["datetime_from"].min()
    date_max = df["datetime_from"].max()
    all_years = set(range(date_min.year, date_max.year + 1))
    present = set(df["datetime_from"].dt.year.unique())
    gaps = sorted(all_years - present)
    return {
        "parameter": parameter,
        "total_records": len(df),
        "date_from": str(date_min.date()),
        "date_to": str(date_max.date()),
        "year_span": len(all_years),
        "years_with_data": len(present),
        "gap_years": gaps,
    }


# ===================================================================
# PUBLIC API — called by analytics_routes
# ===================================================================

def get_daily_metrics(country: str, locality: str, parameter: str,
                      days: int = 14) -> list[dict]:
    """Rolling averages, deltas, and exceedance flags for the last N days."""
    cache_key = ("daily_metrics", country, locality, parameter, int(days))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    daily = _load_daily(country, locality, parameter)
    monthly = _load_historical(country, locality, parameter)
    df = _best_data(daily, monthly)
    if df.empty:
        return []

    metrics = _compute_metrics(df, parameter)
    recent = metrics.tail(days)

    cols = [
        "datetime_from", "value", "rolling_7d", "rolling_14d", "rolling_30d",
        "day_over_day_change", "week_over_week_change",
        "exceeds_guideline", "guideline_limit",
    ]
    available = [c for c in cols if c in recent.columns]
    result = recent[available].copy()
    result["datetime_from"] = result["datetime_from"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    data = result.replace({np.nan: None}).to_dict(orient="records")
    return _cache_set(cache_key, data)


def get_trend_summary(country: str, locality: str) -> list[dict]:
    """One row per pollutant: latest value, rolling averages, deltas."""
    cache_key = ("trend_summary", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = _discover_params(country, locality)
    rows = []
    for param in params:
        daily = _load_daily(country, locality, param)
        monthly = _load_historical(country, locality, param)
        df = _best_data(daily, monthly)
        if df.empty:
            continue
        m = _compute_metrics(df, param)
        latest = m.iloc[-1]
        wk = float(latest["week_over_week_change"]) if pd.notna(latest.get("week_over_week_change")) else None
        rows.append({
            "parameter": param,
            "latest_value": round(float(latest["value"]), 2),
            "rolling_7d": round(float(latest["rolling_7d"]), 2),
            "rolling_14d": round(float(latest["rolling_14d"]), 2) if pd.notna(latest.get("rolling_14d")) else None,
            "rolling_30d": round(float(latest["rolling_30d"]), 2) if pd.notna(latest.get("rolling_30d")) else None,
            "day_over_day_change": round(float(latest["day_over_day_change"]), 2) if pd.notna(latest.get("day_over_day_change")) else None,
            "week_over_week_change": round(wk, 2) if wk is not None else None,
        })
    return _cache_set(cache_key, rows)


def get_user_summary(country: str, locality: str) -> list[dict]:
    """Plain-language summary per pollutant: status, trend, health, baseline."""
    cache_key = ("user_summary", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = _discover_params(country, locality)
    rows = []

    for param in params:
        daily = _load_daily(country, locality, param)
        monthly = _load_historical(country, locality, param)
        df = _best_data(daily, monthly)
        if df.empty:
            continue

        m = _compute_metrics(df, param)
        latest = m.iloc[-1]
        val = float(latest["value"])
        status = _status_label(param, val)
        wk = float(latest["week_over_week_change"]) if pd.notna(latest.get("week_over_week_change")) else None
        trend = _trend_label(wk)
        health = _health_message(status)

        m["rolling_30d_std"] = m["value"].rolling(30, min_periods=7).std()
        mean_30d = float(latest["rolling_30d"]) if pd.notna(latest.get("rolling_30d")) else None
        std_30d = float(m.iloc[-1]["rolling_30d_std"]) if pd.notna(m.iloc[-1].get("rolling_30d_std")) else None
        z = None
        if mean_30d and std_30d and std_30d > 0.01:
            z = (val - mean_30d) / std_30d
        bl = _baseline_label(z)

        m["volatility_7d"] = m["value"].rolling(7, min_periods=3).std()
        vol = float(m.iloc[-1]["volatility_7d"]) if pd.notna(m.iloc[-1].get("volatility_7d")) else None
        stab = _stability_label(vol)

        label = PARAMETER_LABELS.get(param, param)
        loc_title = locality.replace("_", " ").title()
        bl_ctx = f" and {bl}" if bl and bl != "no baseline available" else ""
        stab_note = f" Air has been {stab.lower()} this week." if stab and stab != "Unknown" else ""
        short = (
            f"{label} is {status.lower()}{bl_ctx} today in {loc_title}. "
            f"The recent trend is {trend.lower()}. {health}{stab_note}"
        )

        rows.append({
            "parameter": param,
            "date": str(latest["datetime_from"].date()) if hasattr(latest["datetime_from"], "date") else str(latest["datetime_from"]),
            "current_value": round(val, 1),
            "status_label": status,
            "trend_label": trend,
            "health_message": health,
            "baseline_label": bl,
            "z_score": round(z, 2) if z is not None else None,
            "stability_label": stab,
            "volatility_7d": round(vol, 2) if vol is not None else None,
            "short_summary": short,
        })

    return _cache_set(cache_key, rows)


def get_forecast_data(country: str, locality: str, parameter: str,
                      periods: int = 6) -> dict:
    """6-month forecast with confidence intervals for a single pollutant."""
    cache_key = ("forecast_data", country, locality, parameter, int(periods))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    monthly = _load_historical(country, locality, parameter)
    
    print("monthly", monthly)
    if monthly.empty or len(monthly) < 6:
        data = {"parameter": parameter, "periods": 0, "forecast": []}
        return _cache_set(cache_key, data)

    ta = _trend_analysis(monthly, parameter)
    fc = _forecast(monthly, parameter, periods)

    data = {
        "parameter": parameter,
        "slope_per_period": ta["slope_per_period"],
        "long_term_direction": ta["direction"],
        "data_points": ta["data_points"],
        "periods": len(fc),
        "forecast": fc,
    }
    return _cache_set(cache_key, data)


def get_exceedance_data(country: str, locality: str) -> list[dict]:
    """Guideline exceedance streaks per pollutant."""
    cache_key = ("exceedance_data", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = _discover_params(country, locality)
    results = []
    for param in params:
        daily = _load_daily(country, locality, param)
        monthly = _load_historical(country, locality, param)
        df = _best_data(daily, monthly)
        if df.empty:
            continue
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        results.append(_exceedance_streaks(df, param))
    return _cache_set(cache_key, results)


def get_long_term_trends(country: str, locality: str) -> list[dict]:
    """Linear slope analysis for each pollutant's full history."""
    cache_key = ("long_term_trends", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = _discover_params(country, locality)
    results = []
    for param in params:
        monthly = _load_historical(country, locality, param)
        if monthly.empty:
            continue
        monthly["value"] = pd.to_numeric(monthly["value"], errors="coerce")
        results.append(_trend_analysis(monthly, param))
    return _cache_set(cache_key, results)


def get_temporal_patterns(country: str, locality: str,
                          parameter: str) -> dict:
    """Weekday, seasonal, and intra-day range patterns."""
    cache_key = ("temporal_patterns", country, locality, parameter)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    daily = _load_daily(country, locality, parameter)
    monthly = _load_historical(country, locality, parameter)

    if not daily.empty:
        daily["value"] = pd.to_numeric(daily["value"], errors="coerce")
    if not monthly.empty:
        monthly["value"] = pd.to_numeric(monthly["value"], errors="coerce")

    data = _temporal_patterns(daily, monthly, parameter)
    return _cache_set(cache_key, data)


def get_coverage(country: str, locality: str) -> list[dict]:
    """Data availability report per pollutant."""
    cache_key = ("coverage", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    params = _discover_params(country, locality)
    results = []
    for param in params:
        monthly = _load_historical(country, locality, param)
        results.append(_data_coverage(monthly, param))
    return _cache_set(cache_key, results)


def get_pollutant_cards(country: str, locality: str) -> list[dict]:
    """UI-ready card data: value, status icon, trend, tip, streak."""
    cache_key = ("pollutant_cards", country, locality)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    user_rows = get_user_summary(country, locality)
    exceedances = {e["parameter"]: e for e in get_exceedance_data(country, locality)}
    t = STATUS_THRESHOLDS

    cards = []
    for row in user_rows:
        param = row["parameter"]
        streak = exceedances.get(param, {})
        th = t.get(param, {})
        cards.append({
            "pollutant": PARAMETER_LABELS.get(param, param),
            "parameter": param,
            "value": row["current_value"],
            "unit": th.get("unit", "µg/m³"),
            "status": row["status_label"],
            "trend": row["trend_label"],
            "health_tip": row["health_message"],
            "baseline": row["baseline_label"],
            "stability": row["stability_label"],
            "exceedance_streak": streak.get("current_streak", 0),
            "short_summary": row["short_summary"],
        })
    return _cache_set(cache_key, cards)


def get_v0_airaware_forecast(
    country: str,
    locality: str,
    days: int = 7,
    history_days: int = 120,
) -> dict:
    """Daily forecast payload tuned for UI cards and chatbot narration."""
    cache_key = (
        "v0_airaware_forecast",
        country,
        locality,
        int(days),
        int(history_days),
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    forecasts: list[dict] = []

    available = set(_discover_params(country, locality))
    target_params = [p for p in FORECAST_TARGET_PARAMS if p in available]
    if not target_params:
        target_params = list(FORECAST_TARGET_PARAMS)

    severity_rank = {"Good": 0, "Moderate": 1, "Poor": 2}
    overall_tomorrow_status = "Unknown"
    highest_rank = -1

    for param in target_params:
        df = _load_recent_daily(country, locality, param, history_days)
        if len(df) < 14:
            continue

        series = (
            df.set_index("datetime_from")["value"]
            .resample("D")
            .mean()
            .interpolate(method="time")
            .dropna()
        )
        if len(series) < 14:
            continue

        t = np.arange(len(series), dtype=float)
        y = series.values.astype(float)
        coeffs = np.polyfit(t, y, deg=1)
        trend = np.polyval(coeffs, t)
        residuals = y - trend

        weekday_idx = series.index.dayofweek.values
        weekday_seasonal = np.zeros(7)
        for wd in range(7):
            mask = weekday_idx == wd
            if mask.any():
                weekday_seasonal[wd] = float(residuals[mask].mean())

        n = len(series)
        future_t = np.arange(n, n + days, dtype=float)
        future_dates = pd.date_range(
            series.index[-1] + pd.Timedelta(days=1),
            periods=days,
            freq="D",
        )
        future_trend = np.polyval(coeffs, future_t)
        future_seasonal = np.array([weekday_seasonal[d.dayofweek] for d in future_dates])
        pred = np.clip(future_trend + future_seasonal, a_min=0, a_max=None)

        residual_std = float(np.std(residuals)) if len(residuals) else 0.0
        low = np.clip(pred - (1.96 * residual_std), a_min=0, a_max=None)
        high = np.clip(pred + (1.96 * residual_std), a_min=0, a_max=None)

        today_val = float(series.iloc[-1])
        tomorrow_val = float(pred[0])
        tomorrow_status = _status_label(param, tomorrow_val)
        msg = _forecast_message(param, today_val, tomorrow_val)

        rank = severity_rank.get(tomorrow_status, -1)
        if rank > highest_rank:
            highest_rank = rank
            overall_tomorrow_status = tomorrow_status

        unit = STATUS_THRESHOLDS.get(param, {}).get("unit", "µg/m³")
        points = []
        for i, d in enumerate(future_dates):
            val = float(pred[i])
            points.append(
                {
                    "date": str(d.date()),
                    "forecast": _safe_float(val, 2),
                    "lower_95ci": _safe_float(float(low[i]), 2),
                    "upper_95ci": _safe_float(float(high[i]), 2),
                    "status": _status_label(param, val),
                }
            )

        forecasts.append(
            {
                "parameter": param,
                "pollutant": PARAMETER_LABELS.get(param, param),
                "unit": unit,
                "today_value": _safe_float(today_val, 1),
                "tomorrow_forecast": _safe_float(tomorrow_val, 1),
                "tomorrow_status": tomorrow_status,
                "forecast_message": msg,
                "forecast": points,
            }
        )

    if not forecasts:
        data = {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "days": days,
            "pollutants": 0,
            "overall_tomorrow_status": "Unknown",
            "chatbot_summary": "",
            "forecasts": [],
        }
        return _cache_set(cache_key, data)

    loc_name = locality.replace("_", " ").title()
    lines = [f"Air quality forecast for {loc_name} tomorrow: {overall_tomorrow_status}."]
    lines.extend(item["forecast_message"] for item in forecasts)
    summary = "\n".join(lines)

    data = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days": days,
        "pollutants": len(forecasts),
        "overall_tomorrow_status": overall_tomorrow_status,
        "chatbot_summary": summary,
        "forecasts": forecasts,
    }
    return _cache_set(cache_key, data)
