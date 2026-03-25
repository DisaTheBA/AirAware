"""
Task 1 — Load PM2.5 parquet files from Azure Blob Storage.
Task 2 — Visualize daily average, daily max, and daily min for London.
"""

import io
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()

CONTAINER_NAME = "air-quality"
PARAMETER = "pm25"


def get_blob_service() -> BlobServiceClient:
    conn = os.getenv("connection_string")
    if not conn:
        raise RuntimeError(
            "Missing 'connection_string' in .env — "
            "cannot connect to Azure Blob Storage."
        )
    return BlobServiceClient.from_connection_string(conn)


def list_pm25_blobs(blob_service: BlobServiceClient) -> list[str]:
    """Return all blob paths that contain pm25 data."""
    container = blob_service.get_container_client(CONTAINER_NAME)
    prefix = f"air_quality/"
    blobs = container.list_blobs(name_starts_with=prefix)
    return [
        b.name for b in blobs
        if f"parameter={PARAMETER}" in b.name and b.name.endswith(".parquet")
    ]


def read_parquet_blob(
    blob_service: BlobServiceClient, blob_path: str
) -> pd.DataFrame:
    """Download a single parquet blob and return it as a DataFrame."""
    client = blob_service.get_blob_client(CONTAINER_NAME, blob_path)
    data = client.download_blob().readall()
    if len(data) == 0:
        return pd.DataFrame()
    return pd.read_parquet(io.BytesIO(data))


def extract_partitions(blob_path: str) -> dict[str, str]:
    """Pull Hive-style partition keys from the blob path.

    Example path:
      air_quality/country=GB/locality=london/parameter=pm25/year=2024/data.parquet
    Returns:
      {"country": "GB", "locality": "london", "parameter": "pm25", "year": "2024"}
    """
    parts = {}
    for segment in blob_path.split("/"):
        if "=" in segment:
            key, value = segment.split("=", 1)
            parts[key] = value
    return parts


def load_pm25_data() -> pd.DataFrame:
    """Load all PM2.5 parquet files and return a combined DataFrame."""
    blob_service = get_blob_service()

    print(f"Scanning for {PARAMETER} blobs ...")
    blob_paths = list_pm25_blobs(blob_service)

    if not blob_paths:
        print("No PM2.5 blobs found in storage.")
        return pd.DataFrame()

    print(f"Found {len(blob_paths)} blob(s):\n")
    for path in blob_paths:
        print(f"  {path}")

    frames = []
    for path in blob_paths:
        df = read_parquet_blob(blob_service, path)
        if df.empty:
            continue

        partitions = extract_partitions(path)
        for key, val in partitions.items():
            if key not in df.columns:
                df[key] = val

        frames.append(df)

    if not frames:
        print("\nAll blobs were empty.")
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(
        combined["datetime_from"], utc=True
    )
    combined = combined.sort_values("datetime_from").reset_index(drop=True)

    return combined


def load_daily_pm25() -> pd.DataFrame:
    """Load daily-granularity PM2.5 parquet files."""
    blob_service = get_blob_service()
    blob_paths = list_pm25_blobs(blob_service)
    daily_paths = [p for p in blob_paths if "daily.parquet" in p]

    if not daily_paths:
        print("No daily PM2.5 blobs found.")
        return pd.DataFrame()

    print(f"Found {len(daily_paths)} daily blob(s):")
    for p in daily_paths:
        print(f"  {p}")

    frames = []
    for path in daily_paths:
        df = read_parquet_blob(blob_service, path)
        if not df.empty:
            frames.append(df)

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    combined["datetime_from"] = pd.to_datetime(
        combined["datetime_from"], utc=True
    )
    return combined.sort_values("datetime_from").reset_index(drop=True)


# ─────────────────────────────────────────────────────────────
#  VISUALIZATION
# ─────────────────────────────────────────────────────────────

WHO_PM25 = 5  # µg/m³ annual guideline

def plot_daily_pm25(df: pd.DataFrame, save_path: str = "pm25_daily_london.png"):
    """Plot daily average, daily max, and daily min for London PM2.5."""
    dates = df["datetime_from"]
    avg = df["avg"]
    dmin = df["min"]
    dmax = df["max"]

    fig, ax = plt.subplots(figsize=(14, 6))

    ax.fill_between(
        dates, dmin, dmax,
        alpha=0.18, color="#6366f1", label="Daily min–max range",
    )
    ax.plot(
        dates, dmax,
        marker="^", markersize=5, linewidth=1.2,
        color="#ef4444", label="Daily maximum",
    )
    ax.plot(
        dates, dmin,
        marker="v", markersize=5, linewidth=1.2,
        color="#3b82f6", label="Daily minimum",
    )
    ax.plot(
        dates, avg,
        marker="o", markersize=6, linewidth=2,
        color="#10b981", label="Daily average",
    )

    ax.axhline(
        y=WHO_PM25, color="#f59e0b", linestyle=":", linewidth=1.5,
        label=f"WHO guideline ({WHO_PM25} ug/m3)",
    )

    ax.set_title(
        "AirAware  |  PM2.5 Daily Stats — London, GB",
        fontsize=14, fontweight="bold",
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("PM2.5 (ug/m3)")
    ax.legend(loc="upper right", fontsize=9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    fig.autofmt_xdate()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    fig.savefig(save_path, dpi=150)
    print(f"\n  Chart saved -> {save_path}")
    plt.close(fig)


def plot_monthly_pm25(df: pd.DataFrame, save_path: str = "pm25_monthly_london.png"):
    """Plot monthly avg/min/max across the full historical range."""
    monthly = df[df["day"].isna() | (df["day"] == "")].copy()
    if monthly.empty:
        monthly = df.drop_duplicates(subset=["year", "month"]).copy()

    monthly = monthly.sort_values("datetime_from").reset_index(drop=True)
    dates = monthly["datetime_from"]

    fig, ax = plt.subplots(figsize=(14, 6))

    ax.fill_between(
        dates, monthly["min"], monthly["max"],
        alpha=0.15, color="#6366f1", label="Monthly min–max range",
    )
    ax.plot(
        dates, monthly["max"],
        linewidth=1, color="#ef4444", alpha=0.7, label="Monthly max",
    )
    ax.plot(
        dates, monthly["min"],
        linewidth=1, color="#3b82f6", alpha=0.7, label="Monthly min",
    )
    ax.plot(
        dates, monthly["avg"],
        marker="o", markersize=4, linewidth=2,
        color="#10b981", label="Monthly average",
    )

    ax.axhline(
        y=WHO_PM25, color="#f59e0b", linestyle=":", linewidth=1.5,
        label=f"WHO guideline ({WHO_PM25} ug/m3)",
    )

    ax.set_title(
        "AirAware  |  PM2.5 Monthly Stats — London, GB",
        fontsize=14, fontweight="bold",
    )
    ax.set_xlabel("Date")
    ax.set_ylabel("PM2.5 (ug/m3)")
    ax.legend(loc="upper right", fontsize=9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    fig.savefig(save_path, dpi=150)
    print(f"  Chart saved -> {save_path}")
    plt.close(fig)


# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Task 1 — Load all PM2.5 data
    print("=" * 60)
    print("  TASK 1: Load PM2.5 from Blob Storage")
    print("=" * 60)
    df = load_pm25_data()

    if df.empty:
        print("\nNo data loaded.")
        sys.exit(1)

    print(f"\n  Total rows : {len(df)}")
    print(f"  Date range : {df['datetime_from'].min()} -> {df['datetime_from'].max()}")

    # Task 2 — Visualize daily avg / max / min
    print(f"\n{'='*60}")
    print("  TASK 2: Visualize Daily Avg / Max / Min")
    print("=" * 60)

    daily = load_daily_pm25()
    if not daily.empty:
        print(f"\n  Daily records: {len(daily)}")
        print(daily[["datetime_from", "avg", "min", "max"]].to_string(index=False))
        plot_daily_pm25(daily)
    else:
        print("\n  No daily data — falling back to monthly view.")

    plot_monthly_pm25(df)
    print("\n  Done.")
