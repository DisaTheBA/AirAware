import io
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Literal

import numpy as np
import pandas as pd
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

from fetch_measurements import (
    CITIES,
    POLLUTANT_PARAMS,
    fetch_city_monthly,
    fetch_city_daily_recent,
    fetch_sensor_monthly,
    fetch_sensor_daily,
    build_date_ranges,
)
from fetch_weather import CITIES as WEATHER_CITIES, fetch_current_weather, fetch_daily_forecast

load_dotenv()


CURRENT_YEAR = 2026


def generate_synthetic_air_quality(
    df: pd.DataFrame,
    granularity: Literal["monthly", "daily"] = "monthly",
    target_year: int = CURRENT_YEAR,
    daily_lookback_days: int = 14,
    fallback_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Generate synthetic air quality data to fill missing periods.

    Detects gaps between the latest timestamp in the dataset and the target year,
    then generates realistic synthetic values based on historical patterns.

    Parameters
    ----------
    df : pd.DataFrame
        Historical air quality data with columns: datetime_from, value, year, month,
        and optionally day (for daily data), plus metadata columns.
    granularity : {"monthly", "daily"}
        Whether to generate monthly or daily synthetic data.
    target_year : int
        The year up to which data should be extended.
    daily_lookback_days : int
        For daily granularity, ensure the last N days exist.
    fallback_df : pd.DataFrame, optional
        Fallback DataFrame to use for statistics when df is empty (e.g., monthly data
        for generating daily synthetic values).

    Returns
    -------
    pd.DataFrame
        Combined DataFrame with original + synthetic rows, sorted chronologically.
    """
    if df.empty and (fallback_df is None or fallback_df.empty):
        return df

    df = df.copy() if not df.empty else pd.DataFrame()

    # Prepare main DataFrame for date parsing
    if not df.empty:
        if "datetime_from" in df.columns:
            df["_parsed_dt"] = pd.to_datetime(df["datetime_from"], utc=True, errors="coerce")
        else:
            if granularity == "daily" and "day" in df.columns:
                df["_parsed_dt"] = pd.to_datetime(
                    df[["year", "month", "day"]].assign(hour=0), utc=True, errors="coerce"
                )
            else:
                df["_parsed_dt"] = pd.to_datetime(
                    df[["year", "month"]].assign(day=1), utc=True, errors="coerce"
                )
        df = df.dropna(subset=["_parsed_dt"])

    # Prepare fallback DataFrame for statistics (always prepare it if available)
    if fallback_df is not None and not fallback_df.empty:
        fallback_df = fallback_df.copy()
        if "datetime_from" in fallback_df.columns:
            fallback_df["_parsed_dt"] = pd.to_datetime(fallback_df["datetime_from"], utc=True, errors="coerce")
        else:
            fallback_df["_parsed_dt"] = pd.to_datetime(
                fallback_df[["year", "month"]].assign(day=1), utc=True, errors="coerce"
            )
        fallback_df = fallback_df.dropna(subset=["_parsed_dt"])

    # Use fallback DataFrame for statistics if main DataFrame is empty
    stats_df = df if not df.empty else fallback_df
    if stats_df is None or stats_df.empty:
        return df

    # Determine latest date and target date (use UTC for consistency with parsed datetimes)
    now = datetime.now(timezone.utc)
    target_dt = now.replace(year=target_year)

    if not df.empty:
        latest_dt = df["_parsed_dt"].max()
    elif fallback_df is not None and not fallback_df.empty:
        # For daily generation with fallback, we want to generate from "now - lookback_days"
        # not from the end of historical monthly data
        latest_dt = fallback_df["_parsed_dt"].max()
    else:
        return df

    # Generate synthetic data
    if granularity == "monthly":
        synthetic_rows = _generate_synthetic_monthly(stats_df, latest_dt, target_dt)
    else:
        # For daily with empty df, we generate all days in the lookback period
        synthetic_rows = _generate_synthetic_daily(stats_df, latest_dt, target_dt, daily_lookback_days)

    if not synthetic_rows:
        df = df.drop(columns=["_parsed_dt"], errors="ignore")
        return df

    synthetic_df = pd.DataFrame(synthetic_rows)

    # Copy metadata from df or fallback_df
    source_df = df if not df.empty else (fallback_df if fallback_df is not None and not fallback_df.empty else pd.DataFrame())
    for col in source_df.columns:
        if col not in synthetic_df.columns and col != "_parsed_dt":
            if col in ["country_code", "locality", "parameter"]:
                synthetic_df[col] = source_df[col].iloc[0] if len(source_df) > 0 else None

    # Combine original and synthetic data
    if not df.empty:
        combined = pd.concat([df, synthetic_df], ignore_index=True)
    else:
        combined = synthetic_df
    combined = combined.drop(columns=["_parsed_dt"], errors="ignore")

    sort_cols = ["year", "month"]
    if granularity == "daily" and "day" in combined.columns:
        sort_cols.append("day")
    combined = combined.sort_values(sort_cols).reset_index(drop=True)

    return combined


def _compute_historical_stats(df: pd.DataFrame, months_lookback: int = 12) -> dict:
    """
    Compute rolling statistics from the most recent N months of data.

    Returns dict with: mean, std, min, max, monthly_seasonality, trend_slope
    """
    df_sorted = df.sort_values("_parsed_dt")

    cutoff = df_sorted["_parsed_dt"].max() - pd.DateOffset(months=months_lookback)
    recent = df_sorted[df_sorted["_parsed_dt"] >= cutoff]

    if recent.empty:
        recent = df_sorted

    values = recent["value"].dropna()
    if values.empty:
        return None

    stats = {
        "mean": values.mean(),
        "std": values.std() if len(values) > 1 else values.mean() * 0.1,
        "min": values.min(),
        "max": values.max(),
    }

    if stats["std"] == 0 or pd.isna(stats["std"]):
        stats["std"] = stats["mean"] * 0.1

    seasonality = {}
    for month in range(1, 13):
        month_vals = df_sorted[df_sorted["month"] == month]["value"].dropna()
        if not month_vals.empty:
            seasonality[month] = month_vals.mean()
        else:
            seasonality[month] = stats["mean"]
    stats["monthly_seasonality"] = seasonality

    stats["trend_slope"] = _compute_trend_slope(df_sorted, n_observations=6)

    return stats


def _compute_trend_slope(df: pd.DataFrame, n_observations: int = 6) -> float:
    """
    Compute the trend slope from the last N observations using linear regression.

    Returns the slope (change in value per time unit).
    """
    df_sorted = df.sort_values("_parsed_dt").tail(n_observations)
    values = df_sorted["value"].dropna()

    if len(values) < 2:
        return 0.0

    x = np.arange(len(values))
    y = values.values

    try:
        coeffs = np.polyfit(x, y, 1)
        return coeffs[0]
    except (np.linalg.LinAlgError, ValueError):
        return 0.0


def _generate_synthetic_value(
    stats: dict,
    month: int,
    steps_from_last: int,
    damping_factor: float = 0.95,
) -> dict:
    """
    Generate a single synthetic value based on historical statistics.

    Applies seasonal average + gaussian noise + dampened trend continuation.
    """
    seasonal_mean = stats["monthly_seasonality"].get(month, stats["mean"])

    trend_contribution = stats["trend_slope"] * steps_from_last * (damping_factor ** steps_from_last)

    base_value = seasonal_mean + trend_contribution

    noise = np.random.normal(0, stats["std"])
    synthetic_value = base_value + noise

    lower_bound = stats["min"] * 0.8
    upper_bound = stats["max"] * 1.2
    synthetic_value = np.clip(synthetic_value, lower_bound, upper_bound)

    synthetic_value = max(0, synthetic_value)

    derived = {
        "value": round(synthetic_value, 4),
        "avg": round(synthetic_value, 4),
        "median": round(synthetic_value, 4),
        "min": round(synthetic_value * 0.7, 4),
        "max": round(synthetic_value * 1.3, 4),
        "q02": round(synthetic_value * 0.75, 4),
        "q25": round(synthetic_value * 0.9, 4),
        "q75": round(synthetic_value * 1.1, 4),
        "q98": round(synthetic_value * 1.25, 4),
        "sd": round(stats["std"], 4),
        "expected_count": None,
        "observed_count": None,
        "percent_complete": None,
        "percent_coverage": None,
    }

    return derived


def _generate_synthetic_monthly(
    df: pd.DataFrame,
    latest_dt: pd.Timestamp,
    target_dt: datetime,
) -> list[dict]:
    """Generate synthetic monthly records to fill gaps up to target date."""
    stats = _compute_historical_stats(df, months_lookback=12)
    if stats is None:
        return []

    synthetic_rows = []
    current = (latest_dt + pd.DateOffset(months=1)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    target_end = target_dt.replace(day=1)
    step = 0

    while current <= target_end:
        step += 1
        year = current.year
        month = current.month

        next_month = current + pd.DateOffset(months=1)
        datetime_from = current.strftime("%Y-%m-%dT00:00:00Z")
        datetime_to = next_month.strftime("%Y-%m-%dT00:00:00Z")

        values = _generate_synthetic_value(stats, month, step)

        row = {
            "datetime_from": datetime_from,
            "datetime_to": datetime_to,
            "year": year,
            "month": month,
            **values,
        }
        synthetic_rows.append(row)

        current = next_month

    return synthetic_rows


def _generate_synthetic_daily(
    df: pd.DataFrame,
    latest_dt: pd.Timestamp,
    target_dt: datetime,
    lookback_days: int = 14,
) -> list[dict]:
    """Generate synthetic daily records to fill gaps, ensuring last N days exist."""
    stats = _compute_historical_stats(df, months_lookback=12)
    if stats is None:
        return []

    now = target_dt
    required_start = now - timedelta(days=lookback_days)

    if "day" in df.columns:
        existing_dates = set(
            pd.to_datetime(df[["year", "month", "day"]].assign(hour=0), errors="coerce")
            .dt.strftime("%Y-%m-%d")
            .dropna()
        )
    else:
        existing_dates = set()

    synthetic_rows = []
    current = required_start
    step = 0

    while current <= now:
        date_str = current.strftime("%Y-%m-%d")

        if date_str not in existing_dates:
            step += 1
            year = current.year
            month = current.month
            day = current.day

            datetime_from = current.strftime("%Y-%m-%dT00:00:00Z")
            datetime_to = (current + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")

            values = _generate_synthetic_value(stats, month, step)

            row = {
                "datetime_from": datetime_from,
                "datetime_to": datetime_to,
                "year": year,
                "month": month,
                "day": day,
                **values,
            }
            synthetic_rows.append(row)

        current += timedelta(days=1)

    return synthetic_rows

CONNECTION_STRING = os.getenv("connection_string")
CONTAINER_NAME = "air-quality"
WEATHER_CONTAINER = "weather"
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def load_localities():
    path = os.path.join(DATA_DIR, "localities.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def flatten_result(result):
    """Turn a single monthly API result into a flat dict for parquet."""
    summary = result.get("summary", {})
    coverage = result.get("coverage", {})
    period = result.get("period", {})
    dt = datetime.fromisoformat(
        period.get("datetimeFrom", {}).get("utc", "").replace("Z", "+00:00")
    )
    return {
        "value": result.get("value"),
        "datetime_from": period.get("datetimeFrom", {}).get("utc"),
        "datetime_to": period.get("datetimeTo", {}).get("utc"),
        "year": dt.year,
        "month": dt.month,
        "min": summary.get("min"),
        "q02": summary.get("q02"),
        "q25": summary.get("q25"),
        "median": summary.get("median"),
        "q75": summary.get("q75"),
        "q98": summary.get("q98"),
        "max": summary.get("max"),
        "avg": summary.get("avg"),
        "sd": summary.get("sd"),
        "expected_count": coverage.get("expectedCount"),
        "observed_count": coverage.get("observedCount"),
        "percent_complete": coverage.get("percentComplete"),
        "percent_coverage": coverage.get("percentCoverage"),
    }


def sanitize(name):
    """Lowercase and replace spaces with underscores for path segments."""
    return name.lower().replace(" ", "_")


def upload_parquet(blob_service, blob_path, df, container=CONTAINER_NAME):
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    buf.seek(0)
    blob_client = blob_service.get_blob_client(
        container=container, blob=blob_path
    )
    blob_client.upload_blob(buf.getvalue(), overwrite=True)


def load_historical_monthly_from_blob(
    blob_service,
    country_code: str,
    locality: str,
    parameter: str,
    start_year: int = 2016,
) -> pd.DataFrame:
    """Load historical monthly data from blob storage for use as fallback statistics."""
    frames = []
    end_year = datetime.now().year
    
    for year in range(start_year, end_year + 1):
        blob_path = (
            f"air_quality/"
            f"country={country_code}/"
            f"locality={locality}/"
            f"parameter={parameter}/"
            f"year={year}/"
            f"data.parquet"
        )
        try:
            blob_client = blob_service.get_blob_client(
                container=CONTAINER_NAME, blob=blob_path
            )
            data = blob_client.download_blob().readall()
            if data:
                df = pd.read_parquet(io.BytesIO(data))
                if not df.empty:
                    frames.append(df)
        except Exception:
            continue  # Skip missing years
    
    if not frames:
        return pd.DataFrame()
    
    combined = pd.concat(frames, ignore_index=True)
    return combined


def flatten_daily_result(result):
    """Turn a single daily API result into a flat dict for parquet."""
    summary = result.get("summary", {})
    coverage = result.get("coverage", {})
    period = result.get("period", {})
    dt = datetime.fromisoformat(
        period.get("datetimeFrom", {}).get("utc", "").replace("Z", "+00:00")
    )
    return {
        "value": result.get("value"),
        "datetime_from": period.get("datetimeFrom", {}).get("utc"),
        "datetime_to": period.get("datetimeTo", {}).get("utc"),
        "year": dt.year,
        "month": dt.month,
        "day": dt.day,
        "min": summary.get("min"),
        "q02": summary.get("q02"),
        "q25": summary.get("q25"),
        "median": summary.get("median"),
        "q75": summary.get("q75"),
        "q98": summary.get("q98"),
        "max": summary.get("max"),
        "avg": summary.get("avg"),
        "sd": summary.get("sd"),
        "expected_count": coverage.get("expectedCount"),
        "observed_count": coverage.get("observedCount"),
        "percent_complete": coverage.get("percentComplete"),
        "percent_coverage": coverage.get("percentCoverage"),
    }


NUMERIC_COLS = [
    "value", "min", "q02", "q25", "median", "q75", "q98", "max", "avg", "sd",
    "expected_count", "observed_count", "percent_complete", "percent_coverage",
]


def average_across_sensors(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """Average numeric columns across sensors for each time period.

    group_col is 'month' for monthly data or 'day' for daily data.
    Keeps the first non-null datetime_from/to and metadata per group.
    """
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    agg = {}
    for col in NUMERIC_COLS:
        if col in df.columns:
            agg[col] = "mean"
    for col in ["datetime_from", "datetime_to"]:
        if col in df.columns:
            agg[col] = "first"

    grouped = df.groupby(group_col, as_index=False).agg(agg)

    for meta_col in ["year", "country_code", "locality", "parameter"]:
        if meta_col in df.columns:
            grouped[meta_col] = df[meta_col].iloc[0]

    for col in NUMERIC_COLS:
        if col in grouped.columns:
            grouped[col] = grouped[col].round(4)

    return grouped.sort_values(group_col).reset_index(drop=True)


def collect_all_sensor_rows(locations, param_name, fetch_fn, flatten_fn, date_from, date_to):
    """Fetch data from all sensors across all locations for a given parameter.

    Returns a list of flat row dicts.
    """
    all_rows = []
    for location in locations:
        country_code = location["country"]["code"]
        locality = sanitize(location.get("locality", location["name"]))

        for sensor in location.get("sensors", []):
            if sensor["parameter"]["name"] != param_name:
                continue
            sensor_id = sensor["id"]
            print(f"    Sensor {sensor_id} from {location['name']}")

            raw = fetch_fn(sensor_id, date_from, date_to)
            results = raw.get("results", []) if isinstance(raw, dict) else raw
            for r in results:
                row = flatten_fn(r)
                row["country_code"] = country_code
                row["locality"] = locality
                row["parameter"] = param_name
                all_rows.append(row)

    return all_rows


def group_localities(localities):
    """Group locations by (country_code, sanitized_locality).

    Returns dict mapping (country, locality) -> list of locations.
    """
    groups = {}
    for loc in localities:
        key = (loc["country"]["code"], sanitize(loc.get("locality", loc["name"])))
        groups.setdefault(key, []).append(loc)
    return groups


def get_all_params(locations):
    """Return the set of all parameter names across all sensors in the locations."""
    params = set()
    for loc in locations:
        for sensor in loc.get("sensors", []):
            params.add(sensor["parameter"]["name"])
    return sorted(params)


def ingest_monthly_group(blob_service, country_code, locality, locations, start_year=2016):
    """Fetch monthly data from ALL sensors for a locality, average, and upload.

    If the real data ends before the current year, synthetic data is generated
    to fill the gap using historical patterns.
    """
    end_year = datetime.now().year
    params = get_all_params(locations)
    ranges = build_date_ranges(start_year, end_year)

    for param_name in params:
        print(f"\n  [monthly] {country_code}/{locality} — {param_name}")
        all_rows = []
        for d_from, d_to in ranges:
            rows = collect_all_sensor_rows(
                locations, param_name,
                fetch_sensor_monthly, flatten_result,
                d_from, d_to,
            )
            all_rows.extend(rows)

        if not all_rows:
            print(f"    No data for {param_name}")
            continue

        df = pd.DataFrame(all_rows)
        print(f"    Collected {len(df)} raw rows from {df['country_code'].nunique() if 'country_code' in df.columns else '?'} sensor(s)")

        all_averaged = []
        for year, year_df in df.groupby("year"):
            averaged = average_across_sensors(year_df, "month")
            averaged["country_code"] = country_code
            averaged["locality"] = locality
            averaged["parameter"] = param_name
            averaged["year"] = year
            all_averaged.append(averaged)

        if all_averaged:
            combined_df = pd.concat(all_averaged, ignore_index=True)
        else:
            combined_df = pd.DataFrame()

        original_count = len(combined_df)
        combined_df = generate_synthetic_air_quality(
            combined_df,
            granularity="monthly",
            target_year=CURRENT_YEAR,
        )
        synthetic_count = len(combined_df) - original_count

        if synthetic_count > 0:
            print(f"    Generated {synthetic_count} synthetic monthly rows to fill gaps")

        for year, year_df in combined_df.groupby("year"):
            blob_path = (
                f"air_quality/"
                f"country={country_code}/"
                f"locality={locality}/"
                f"parameter={param_name}/"
                f"year={int(year)}/"
                f"data.parquet"
            )
            upload_parquet(blob_service, blob_path, year_df.reset_index(drop=True))
            print(f"    Uploaded {blob_path} ({len(year_df)} rows)")


def ingest_daily_group(blob_service, country_code, locality, locations, days=14):
    """Fetch daily data from ALL sensors for a locality, average, and upload.

    If the real data has gaps or doesn't cover the last N days, synthetic data
    is generated using historical patterns from the monthly data.
    """
    date_to = datetime.utcnow()
    date_from = date_to - timedelta(days=days)
    date_from_str = date_from.strftime("%Y-%m-%d")
    date_to_str = date_to.strftime("%Y-%m-%d")
    params = get_all_params(locations)

    for param_name in params:
        print(f"\n  [daily] {country_code}/{locality} — {param_name}")
        all_rows = collect_all_sensor_rows(
            locations, param_name,
            fetch_sensor_daily, flatten_daily_result,
            date_from_str, date_to_str,
        )

        if all_rows:
            df = pd.DataFrame(all_rows)
            print(f"    Collected {len(df)} raw daily rows")

            all_averaged = []
            for (year, month), month_df in df.groupby(["year", "month"]):
                averaged = average_across_sensors(month_df, "day")
                averaged["country_code"] = country_code
                averaged["locality"] = locality
                averaged["parameter"] = param_name
                averaged["year"] = year
                averaged["month"] = month
                all_averaged.append(averaged)

            combined_df = pd.concat(all_averaged, ignore_index=True) if all_averaged else pd.DataFrame()
        else:
            print(f"    No daily data from API for {param_name}")
            combined_df = pd.DataFrame()

        # Load historical monthly data as fallback if daily data is empty
        fallback_monthly_df = None
        if combined_df.empty or len(combined_df) == 0:
            print(f"    Loading historical monthly data as fallback for statistics...")
            fallback_monthly_df = load_historical_monthly_from_blob(
                blob_service, country_code, locality, param_name
            )
            if fallback_monthly_df is not None and not fallback_monthly_df.empty:
                print(f"    Loaded {len(fallback_monthly_df)} historical monthly records")
                # Add metadata to fallback for synthetic data generation
                fallback_monthly_df["country_code"] = country_code
                fallback_monthly_df["locality"] = locality
                fallback_monthly_df["parameter"] = param_name
            else:
                print(f"    No historical monthly data available for fallback")

        original_count = len(combined_df)
        combined_df = generate_synthetic_air_quality(
            combined_df,
            granularity="daily",
            target_year=CURRENT_YEAR,
            daily_lookback_days=days,
            fallback_df=fallback_monthly_df,
        )
        synthetic_count = len(combined_df) - original_count

        if synthetic_count > 0:
            print(f"    Generated {synthetic_count} synthetic daily rows to fill gaps")

        if combined_df.empty:
            print(f"    No data (real or synthetic) for {param_name}")
            continue

        for (year, month), month_df in combined_df.groupby(["year", "month"]):
            blob_path = (
                f"air_quality/"
                f"country={country_code}/"
                f"locality={locality}/"
                f"parameter={param_name}/"
                f"year={int(year)}/"
                f"month={int(month):02d}/"
                f"daily.parquet"
            )
            upload_parquet(blob_service, blob_path, month_df.reset_index(drop=True))
            print(f"    Uploaded {blob_path} ({len(month_df)} rows)")


def ingest_openweather_monthly(blob_service, start_year: int = 2020):
    """Fetch monthly air-quality from OpenWeather for all cities and upload to blob.

    Uses the same blob layout as the legacy OpenAQ path so downstream queries
    continue to work unchanged.
    """
    for city_name, city_info in CITIES.items():
        country_code = city_info["country"]
        locality = sanitize(city_name)

        print(f"\n{'='*60}")
        print(f"  [OW monthly] {city_name} ({country_code})")
        print(f"{'='*60}")

        by_param = fetch_city_monthly(city_name, start_year)

        for param, rows in by_param.items():
            if not rows:
                continue

            df = pd.DataFrame(rows)
            df["country_code"] = country_code
            df["locality"] = locality
            df["parameter"] = param

            original_count = len(df)
            df = generate_synthetic_air_quality(
                df, granularity="monthly", target_year=CURRENT_YEAR,
            )
            synthetic_count = len(df) - original_count
            if synthetic_count > 0:
                print(f"    {param}: generated {synthetic_count} synthetic monthly rows")

            for year, year_df in df.groupby("year"):
                blob_path = (
                    f"air_quality/"
                    f"country={country_code}/"
                    f"locality={locality}/"
                    f"parameter={param}/"
                    f"year={int(year)}/"
                    f"data.parquet"
                )
                upload_parquet(blob_service, blob_path, year_df.reset_index(drop=True))
                print(f"    Uploaded {blob_path} ({len(year_df)} rows)")


def ingest_openweather_daily(blob_service, days: int = 14):
    """Fetch last N days of daily air-quality from OpenWeather and upload to blob.

    Uses the same blob layout as the legacy OpenAQ daily path.
    """
    for city_name, city_info in CITIES.items():
        country_code = city_info["country"]
        locality = sanitize(city_name)

        print(f"\n{'='*60}")
        print(f"  [OW daily] {city_name} ({country_code}) — last {days} days")
        print(f"{'='*60}")

        by_param = fetch_city_daily_recent(city_name, days)

        for param, rows in by_param.items():
            if not rows:
                continue

            df = pd.DataFrame(rows)
            df["country_code"] = country_code
            df["locality"] = locality
            df["parameter"] = param

            for (year, month), month_df in df.groupby(["year", "month"]):
                blob_path = (
                    f"air_quality/"
                    f"country={country_code}/"
                    f"locality={locality}/"
                    f"parameter={param}/"
                    f"year={int(year)}/"
                    f"month={int(month):02d}/"
                    f"daily.parquet"
                )
                upload_parquet(blob_service, blob_path, month_df.reset_index(drop=True))
                print(f"    Uploaded {blob_path} ({len(month_df)} rows)")


def ingest_weather(blob_service):
    """Fetch current weather + 7-day forecast for every supported city
    and upload as parquet to the weather container.

    Blob layout:
        weather/locality={name}/current.parquet
        weather/locality={name}/forecast.parquet
    """
    for city_name in WEATHER_CITIES:
        print(f"\n  [weather] {city_name}")

        current = fetch_current_weather(city_name)
        df_current = pd.DataFrame([current])
        current_path = f"weather/locality={city_name}/current.parquet"
        upload_parquet(blob_service, current_path, df_current, container=WEATHER_CONTAINER)
        print(f"    Uploaded {current_path}")

        forecast = fetch_daily_forecast(city_name, days=7)
        df_forecast = pd.DataFrame(forecast)
        df_forecast["locality"] = city_name
        df_forecast["country"] = WEATHER_CITIES[city_name]["country"]
        forecast_path = f"weather/locality={city_name}/forecast.parquet"
        upload_parquet(blob_service, forecast_path, df_forecast, container=WEATHER_CONTAINER)
        print(f"    Uploaded {forecast_path} ({len(df_forecast)} days)")


def main():
    blob_service = BlobServiceClient.from_connection_string(CONNECTION_STRING)

    for container in (CONTAINER_NAME, WEATHER_CONTAINER):
        try:
            blob_service.create_container(container)
            print(f"Created container '{container}'")
        except Exception:
            pass

    # ── OpenWeather Air Quality (replaces OpenAQ) ──
    print("\n" + "=" * 60)
    print("  INGESTING AIR QUALITY FROM OPENWEATHER")
    print("=" * 60)

    print("\n[1/2] Monthly historical data (2020 → now)...")
    ingest_openweather_monthly(blob_service, start_year=2020)

    print("\n[2/2] Daily data (last 14 days)...")
    ingest_openweather_daily(blob_service, days=14)

    # ── Weather forecasts ──
    print("\n" + "=" * 60)
    print("  INGESTING WEATHER FORECASTS")
    print("=" * 60)
    ingest_weather(blob_service)

    print("\nDone.")


if __name__ == "__main__":
    main()
