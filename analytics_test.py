"""
AirAware Analytics Pipeline
============================

Two-layer architecture:

  LAYER 1 (backend / technical)
    - Daily averages, rolling averages, threshold exceedance
    - Day-over-day and week-over-week change
    - Forecast model training and prediction
    - Model evaluation metrics
    Outputs: daily_metrics.parquet, trend_summary.parquet,
             forecast_results.parquet, prediction_evaluation.parquet

  LAYER 2 (user-facing)
    - Status labels   : Good / Moderate / Poor
    - Trend labels    : Improving / Stable / Worsening
    - Health messages  : Plain-language guidance
    - Forecast labels  : "Tomorrow is likely a little worse"
    - Short summaries  : One-sentence card text for the UI / AI
    Output: user_friendly_summary.parquet
"""

import io
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()

# ═════════════════════════════════════════════════════════════
#  CONSTANTS
# ═════════════════════════════════════════════════════════════

CONTAINER_NAME = "air-quality"

PARAMETERS = ["pm25", "pm10", "no2", "o3", "so2", "co"]

PARAMETER_LABELS = {
    "pm25": "PM2.5", "pm10": "PM10", "no2": "NO2",
    "o3": "O3", "so2": "SO2", "co": "CO",
}

# User-friendly status thresholds: [Good ceiling, Moderate ceiling]
STATUS_THRESHOLDS = {
    "pm25": [15, 25],
    "pm10": [45, 75],
    "no2":  [25, 50],
    "o3":   [100, 140],
    "so2":  [40, 80],
    "co":   [4000, 8000],
}

WHO_THRESHOLDS = {
    "pm25": 5, "pm10": 15, "no2": 10,
    "o3": 60, "so2": 40, "co": 4000,
}

OUTPUT_DIR = "output"


# ═════════════════════════════════════════════════════════════
#  DATA LOADING
# ═════════════════════════════════════════════════════════════

def _blob_service() -> BlobServiceClient:
    conn = os.getenv("connection_string")
    if not conn:
        raise RuntimeError("Missing 'connection_string' in .env")
    return BlobServiceClient.from_connection_string(conn)


def _read_parquet(blob_path: str) -> pd.DataFrame:
    try:
        client = _blob_service().get_blob_client(CONTAINER_NAME, blob_path)
        data = client.download_blob().readall()
    except Exception:
        return pd.DataFrame()
    if len(data) == 0:
        return pd.DataFrame()
    return pd.read_parquet(io.BytesIO(data))


def discover_available_data() -> dict[str, set[str]]:
    """Scan blobs to find available country/locality/parameter combos."""
    container = _blob_service().get_container_client(CONTAINER_NAME)
    combos: dict[str, set[str]] = {}
    for b in container.list_blobs(name_starts_with="air_quality/"):
        parts = {}
        for seg in b.name.split("/"):
            if "=" in seg:
                k, v = seg.split("=", 1)
                parts[k] = v
        c, loc, p = parts.get("country"), parts.get("locality"), parts.get("parameter")
        if all([c, loc, p]):
            combos.setdefault(f"{c}/{loc}", set()).add(p)
    return combos


def load_historical(
    country: str, locality: str, parameter: str,
    start_year: int = 2016, end_year: int | None = None,
) -> pd.DataFrame:
    if end_year is None:
        end_year = datetime.now(timezone.utc).year
    frames = []
    for year in range(start_year, end_year + 1):
        path = (
            f"air_quality/country={country}/locality={locality}/"
            f"parameter={parameter}/year={year}/data.parquet"
        )
        df = _read_parquet(path)
        if not df.empty:
            frames.append(df)
    if not frames:
        raise FileNotFoundError(
            f"No data for {country}/{locality}/{parameter}"
        )
    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    return combined.sort_values("datetime_from").reset_index(drop=True)


def load_daily(country: str, locality: str, parameter: str) -> pd.DataFrame:
    """Load daily-granularity blobs (if they exist)."""
    container = _blob_service().get_container_client(CONTAINER_NAME)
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
    frames = []
    for path in daily_blobs:
        df = _read_parquet(path)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(combined["datetime_from"], utc=True)
    return combined.sort_values("datetime_from").reset_index(drop=True)


# ═════════════════════════════════════════════════════════════
#  LAYER 1 — TECHNICAL ANALYTICS (backend)
# ═════════════════════════════════════════════════════════════

def compute_daily_metrics(df: pd.DataFrame, parameter: str) -> pd.DataFrame:
    """Rolling averages, threshold flags, day-over-day change."""
    result = df.copy()
    result["rolling_7d"] = result["value"].rolling(7, min_periods=1).mean()
    result["rolling_14d"] = result["value"].rolling(14, min_periods=1).mean()
    result["rolling_30d"] = result["value"].rolling(30, min_periods=1).mean()

    result["day_over_day_change"] = result["value"].diff()
    result["week_over_week_change"] = result["value"].diff(7)

    who = WHO_THRESHOLDS.get(parameter)
    if who is not None:
        result["exceeds_who"] = result["value"] > who
        result["who_threshold"] = who

    return result


class SimpleForecaster:
    """Linear trend + monthly seasonal decomposition for forecasting."""

    def __init__(self):
        self.trend_coeffs = None
        self.seasonal = np.zeros(12)
        self.residual_std = 0.0
        self._n = 0
        self._last_date = None

    def fit(self, df: pd.DataFrame) -> "SimpleForecaster":
        s = df[["datetime_from", "value"]].dropna().sort_values("datetime_from").reset_index(drop=True)
        t = np.arange(len(s), dtype=float)
        y = s["value"].values

        self.trend_coeffs = np.polyfit(t, y, deg=1)
        trend = np.polyval(self.trend_coeffs, t)

        residuals = y - trend
        months = s["datetime_from"].dt.month.values
        for m in range(1, 13):
            mask = months == m
            if mask.any():
                self.seasonal[m - 1] = residuals[mask].mean()

        final = residuals - np.array([self.seasonal[m - 1] for m in months])
        self.residual_std = float(np.std(final))
        self._n = len(s)
        self._last_date = s["datetime_from"].iloc[-1]
        return self

    def predict(self, periods: int = 6) -> pd.DataFrame:
        if self.trend_coeffs is None:
            raise RuntimeError("Call fit() first")
        future_t = np.arange(self._n, self._n + periods, dtype=float)
        trend = np.polyval(self.trend_coeffs, future_t)
        last_m = self._last_date.month
        future_months = [(last_m + i) % 12 or 12 for i in range(1, periods + 1)]
        seasonal = np.array([self.seasonal[m - 1] for m in future_months])

        forecast = trend + seasonal
        dates = pd.date_range(
            start=self._last_date + pd.DateOffset(months=1),
            periods=periods, freq="MS",
        )
        return pd.DataFrame({
            "date": dates,
            "forecast": np.round(forecast, 2),
            "lower_95ci": np.round(forecast - 1.96 * self.residual_std, 2),
            "upper_95ci": np.round(forecast + 1.96 * self.residual_std, 2),
        })

    @property
    def slope(self) -> float:
        return float(self.trend_coeffs[0]) if self.trend_coeffs is not None else 0.0


def evaluate_model(df: pd.DataFrame, model: SimpleForecaster) -> dict:
    """Hold-out-last-3-months evaluation."""
    if len(df) < 6:
        return {"mae": None, "rmse": None, "note": "Not enough data to evaluate"}
    train = df.iloc[:-3]
    test = df.iloc[-3:]
    m = SimpleForecaster().fit(train)
    preds = m.predict(3)
    actual = test["value"].values
    predicted = preds["forecast"].values[:len(actual)]
    errors = actual - predicted
    return {
        "mae": round(float(np.mean(np.abs(errors))), 2),
        "rmse": round(float(np.sqrt(np.mean(errors ** 2))), 2),
    }


# ═════════════════════════════════════════════════════════════
#  LAYER 2 — USER-FRIENDLY OUTPUTS
# ═════════════════════════════════════════════════════════════

def get_status_label(parameter: str, value: float) -> str:
    bounds = STATUS_THRESHOLDS.get(parameter)
    if bounds is None:
        return "Unknown"
    low, high = bounds
    if value <= low:
        return "Good"
    elif value <= high:
        return "Moderate"
    return "Poor"


def get_trend_label(week_change: float | None, tolerance: float = 0.5) -> str:
    if week_change is None or pd.isna(week_change):
        return "Stable"
    if week_change > tolerance:
        return "Worsening"
    elif week_change < -tolerance:
        return "Improving"
    return "Stable"


def get_health_message(status_label: str) -> str:
    messages = {
        "Good": "Air quality is generally okay for most people.",
        "Moderate": (
            "Air quality is acceptable, but sensitive groups "
            "should be a little careful."
        ),
        "Poor": (
            "Air pollution is high today. People with breathing "
            "conditions should limit outdoor activity."
        ),
    }
    return messages.get(status_label, "Air quality information is unavailable.")


def get_forecast_label(current: float, next_val: float) -> str:
    diff = next_val - current
    pct = abs(diff / current) * 100 if current else 0

    if pct < 5:
        return "Tomorrow is expected to be about the same."
    elif diff > 0:
        return "Tomorrow is likely a little worse than today."
    else:
        return "Tomorrow is likely a little better than today."


def build_summary(row: dict | pd.Series) -> str:
    label = PARAMETER_LABELS.get(row["parameter"], row["parameter"])
    return (
        f"{label} is {row['status_label'].lower()} today in "
        f"{row['locality'].replace('_', ' ').title()}. "
        f"The recent trend is {row['trend_label'].lower()}. "
        f"{row['health_message']}"
    )


def build_user_summary_row(
    country: str,
    locality: str,
    parameter: str,
    metrics_df: pd.DataFrame,
    forecast_df: pd.DataFrame | None,
) -> dict:
    """Produce one row for the user_friendly_summary table."""
    latest = metrics_df.iloc[-1]
    current_value = float(latest["value"])
    status = get_status_label(parameter, current_value)

    wk_change = (
        float(latest["week_over_week_change"])
        if "week_over_week_change" in latest and pd.notna(latest.get("week_over_week_change"))
        else None
    )
    trend = get_trend_label(wk_change)
    health = get_health_message(status)

    forecast_label = ""
    if forecast_df is not None and not forecast_df.empty:
        forecast_label = get_forecast_label(current_value, float(forecast_df.iloc[0]["forecast"]))

    row = {
        "country": country,
        "locality": locality,
        "parameter": parameter,
        "date": latest["datetime_from"],
        "current_value": round(current_value, 1),
        "status_label": status,
        "trend_label": trend,
        "health_message": health,
        "forecast_label": forecast_label,
        "short_summary": "",
    }
    row["short_summary"] = build_summary(row)
    return row


# ═════════════════════════════════════════════════════════════
#  VISUALIZATION — simple, clean charts for non-technical users
# ═════════════════════════════════════════════════════════════

def _get_plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    return plt, mdates


STATUS_COLORS = {"Good": "#22c55e", "Moderate": "#f59e0b", "Poor": "#ef4444"}


def plot_user_chart(
    df: pd.DataFrame,
    parameter: str,
    locality: str,
    days: int = 14,
    save_path: str | None = None,
):
    """One-pollutant chart with healthy-limit line, simple and clean."""
    plt, mdates = _get_plt()
    label = PARAMETER_LABELS.get(parameter, parameter)
    who = WHO_THRESHOLDS.get(parameter)

    recent = df.tail(days).copy()
    dates = recent["datetime_from"]
    values = recent["value"]
    latest_val = float(values.iloc[-1])
    status = get_status_label(parameter, latest_val)

    fig, ax = plt.subplots(figsize=(10, 4.5))

    ax.plot(
        dates, values,
        marker="o", markersize=5, linewidth=2,
        color="#2563eb", label=label,
    )

    if who:
        ax.axhline(
            y=who, color="#ef4444", linestyle="--", linewidth=1.5,
            label=f"Healthy limit ({who})",
        )

    status_color = STATUS_COLORS.get(status, "#64748b")
    ax.annotate(
        f"  Today: {status}",
        xy=(dates.iloc[-1], latest_val),
        fontsize=11, fontweight="bold", color=status_color,
    )

    title_loc = locality.replace("_", " ").title()
    ax.set_title(f"{label} — {title_loc}", fontsize=14, fontweight="bold")
    ax.set_ylabel(f"{label} (ug/m3)")
    ax.legend(loc="upper left", fontsize=9, framealpha=0.9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    fig.autofmt_xdate()
    ax.grid(True, alpha=0.2)
    fig.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150)
    plt.close(fig)
    return save_path


def plot_user_forecast(
    hist_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    parameter: str,
    locality: str,
    hist_days: int = 14,
    save_path: str | None = None,
):
    """Historical + forecast chart, kept minimal."""
    plt, mdates = _get_plt()
    label = PARAMETER_LABELS.get(parameter, parameter)
    who = WHO_THRESHOLDS.get(parameter)

    recent = hist_df.tail(hist_days)

    fig, ax = plt.subplots(figsize=(10, 4.5))

    ax.plot(
        recent["datetime_from"], recent["value"],
        marker="o", markersize=4, linewidth=2,
        color="#2563eb", label="Recent",
    )
    ax.plot(
        forecast_df["date"], forecast_df["forecast"],
        marker="s", markersize=4, linewidth=2,
        color="#8b5cf6", label="Forecast",
    )
    ax.fill_between(
        forecast_df["date"],
        forecast_df["lower_95ci"], forecast_df["upper_95ci"],
        alpha=0.12, color="#8b5cf6",
    )

    if who:
        ax.axhline(
            y=who, color="#ef4444", linestyle="--", linewidth=1.5,
            label=f"Healthy limit ({who})",
        )

    title_loc = locality.replace("_", " ").title()
    ax.set_title(
        f"{label} Forecast — {title_loc}", fontsize=14, fontweight="bold",
    )
    ax.set_ylabel(f"{label} (ug/m3)")
    ax.legend(loc="upper left", fontsize=9, framealpha=0.9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    fig.autofmt_xdate()
    ax.grid(True, alpha=0.2)
    fig.tight_layout()

    if save_path:
        fig.savefig(save_path, dpi=150)
    plt.close(fig)
    return save_path


# ═════════════════════════════════════════════════════════════
#  PIPELINE — runs both layers for every available parameter
# ═════════════════════════════════════════════════════════════

def run_pipeline(country: str, locality: str) -> dict:
    """Full pipeline: technical analytics + user-friendly summary."""
    combos = discover_available_data()
    key = f"{country}/{locality}"
    available_params = sorted(combos.get(key, set()))

    if not available_params:
        print(f"  No data found for {key}")
        return {}

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    all_daily_metrics = []
    all_trend_rows = []
    all_forecast_rows = []
    all_eval_rows = []
    all_user_rows = []

    print(f"\n  Location  : {locality.replace('_', ' ').title()}, {country}")
    print(f"  Available : {', '.join(PARAMETER_LABELS.get(p, p) for p in available_params)}")
    print()

    for param in available_params:
        label = PARAMETER_LABELS.get(param, param)
        print(f"  --- {label} {'—'*45}")

        # Load data (prefer daily, fall back to monthly)
        daily = load_daily(country, locality, param)
        monthly = load_historical(country, locality, param)

        working = daily if not daily.empty else monthly
        data_type = "daily" if not daily.empty else "monthly"
        print(f"      Data: {len(working)} {data_type} records")

        # ── Layer 1: technical metrics ──────────────────────
        metrics = compute_daily_metrics(working, param)
        metrics["parameter"] = param
        all_daily_metrics.append(metrics)

        latest = metrics.iloc[-1]
        wk_change = (
            float(latest["week_over_week_change"])
            if pd.notna(latest.get("week_over_week_change"))
            else None
        )

        trend_row = {
            "parameter": param,
            "latest_value": round(float(latest["value"]), 2),
            "rolling_7d": round(float(latest.get("rolling_7d", latest["value"])), 2),
            "rolling_30d": round(float(latest.get("rolling_30d", latest["value"])), 2),
            "day_over_day_change": (
                round(float(latest["day_over_day_change"]), 2)
                if pd.notna(latest.get("day_over_day_change")) else None
            ),
            "week_over_week_change": round(wk_change, 2) if wk_change is not None else None,
            "trend_slope": None,
        }
        all_trend_rows.append(trend_row)

        # Forecast (trained on monthly data for longer horizon)
        forecast_df = None
        if len(monthly) >= 6:
            model = SimpleForecaster().fit(monthly)
            forecast_df = model.predict(6)
            forecast_df["parameter"] = param
            all_forecast_rows.append(forecast_df)
            trend_row["trend_slope"] = round(model.slope, 6)

            evaluation = evaluate_model(monthly, model)
            evaluation["parameter"] = param
            all_eval_rows.append(evaluation)

        # ── Layer 2: user-friendly row ──────────────────────
        user_row = build_user_summary_row(
            country, locality, param, metrics, forecast_df,
        )
        all_user_rows.append(user_row)

        print(f"      Status : {user_row['status_label']}")
        print(f"      Trend  : {user_row['trend_label']}")
        print(f"      Health : {user_row['health_message']}")
        if user_row["forecast_label"]:
            print(f"      Next   : {user_row['forecast_label']}")

        # ── Charts ──────────────────────────────────────────
        try:
            chart_path = os.path.join(OUTPUT_DIR, f"{param}_{locality}.png")
            plot_user_chart(working, param, locality, days=14, save_path=chart_path)
            print(f"      Chart  : {chart_path}")

            if forecast_df is not None:
                fc_path = os.path.join(OUTPUT_DIR, f"{param}_{locality}_forecast.png")
                plot_user_forecast(
                    monthly, forecast_df, param, locality,
                    hist_days=14, save_path=fc_path,
                )
                print(f"      Fcast  : {fc_path}")
        except ImportError:
            print("      (matplotlib not installed — charts skipped)")

        print()

    # ── Save technical tables ───────────────────────────────
    if all_daily_metrics:
        dm = pd.concat(all_daily_metrics, ignore_index=True)
        dm.to_parquet(os.path.join(OUTPUT_DIR, "daily_metrics.parquet"), index=False)

    if all_trend_rows:
        pd.DataFrame(all_trend_rows).to_parquet(
            os.path.join(OUTPUT_DIR, "trend_summary.parquet"), index=False,
        )

    if all_forecast_rows:
        fc = pd.concat(all_forecast_rows, ignore_index=True)
        fc.to_parquet(os.path.join(OUTPUT_DIR, "forecast_results.parquet"), index=False)

    if all_eval_rows:
        pd.DataFrame(all_eval_rows).to_parquet(
            os.path.join(OUTPUT_DIR, "prediction_evaluation.parquet"), index=False,
        )

    # ── Save user-friendly summary ──────────────────────────
    user_df = pd.DataFrame(all_user_rows)
    user_df.to_parquet(
        os.path.join(OUTPUT_DIR, "user_friendly_summary.parquet"), index=False,
    )

    return {
        "user_summary": user_df,
        "trend_summary": pd.DataFrame(all_trend_rows),
        "eval_summary": pd.DataFrame(all_eval_rows) if all_eval_rows else None,
    }


# ═════════════════════════════════════════════════════════════
#  MAIN
# ═════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("  AirAware Analytics Pipeline")
    print("=" * 60)

    result = run_pipeline(country="GB", locality="london")

    if not result:
        print("\n  No results produced.")
        sys.exit(1)

    # ── Print the user-friendly summary table ───────────────
    user_df = result["user_summary"]
    sep = "=" * 60

    print(f"\n{sep}")
    print("  USER-FRIENDLY SUMMARY (powers the app)")
    print(f"{sep}\n")

    display_cols = [
        "parameter", "current_value", "status_label",
        "trend_label", "health_message",
    ]
    print(user_df[display_cols].to_string(index=False))

    print(f"\n{sep}")
    print("  SHORT SUMMARIES (for UI cards / AI assistant)")
    print(f"{sep}\n")
    for _, row in user_df.iterrows():
        label = PARAMETER_LABELS.get(row["parameter"], row["parameter"])
        print(f"  [{label}] {row['short_summary']}\n")

    # ── Technical trend table ───────────────────────────────
    print(f"{sep}")
    print("  TECHNICAL TREND SUMMARY (backend only)")
    print(f"{sep}\n")
    print(result["trend_summary"].to_string(index=False))

    if result.get("eval_summary") is not None and not result["eval_summary"].empty:
        print(f"\n{sep}")
        print("  MODEL EVALUATION (backend only)")
        print(f"{sep}\n")
        print(result["eval_summary"].to_string(index=False))

    # ── File manifest ───────────────────────────────────────
    print(f"\n{sep}")
    print(f"  OUTPUT FILES -> {OUTPUT_DIR}/")
    print(f"{sep}\n")
    for f in sorted(os.listdir(OUTPUT_DIR)):
        size = os.path.getsize(os.path.join(OUTPUT_DIR, f))
        print(f"    {f:<40s} {size:>8,} bytes")

    print()
