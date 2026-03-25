"""
Utility to query and inspect parquet data stored in Azure Blob Storage
using the Hive-partitioned air_quality/ structure.

Usage:
    python query_azure.py                          # list all blobs
    python query_azure.py --list                   # list all blobs
    python query_azure.py --country GB             # all data for a country
    python query_azure.py --country GB --locality london --parameter no2
    python query_azure.py --country GB --locality london --parameter no2 --year 2022
    python query_azure.py --country GB --locality london --parameter no2 --year 2022 --month 06
    python query_azure.py --country GB --locality london --parameter no2 --year 2026 --month 03 --daily
    python query_azure.py --blob "air_quality/country=GB/locality=london/parameter=no2/year=2022/month=06/data.parquet"
"""

import argparse
import io
import os

import pandas as pd
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()

CONNECTION_STRING = os.getenv("connection_string")
CONTAINER_NAME = "air-quality"


BLOB_SERVICE = BlobServiceClient.from_connection_string(CONNECTION_STRING)
CONTAINER = BLOB_SERVICE.get_container_client(CONTAINER_NAME)


def list_blobs(prefix="air_quality/"):
    """List all blobs under a prefix."""
    return [b.name for b in CONTAINER.list_blobs(name_starts_with=prefix)]


def build_prefix(country=None, locality=None, parameter=None, year=None, month=None):
    """Build a Hive-partitioned prefix from filters."""
    parts = ["air_quality"]
    if country:
        parts.append(f"country={country}")
    if locality:
        parts.append(f"locality={locality}")
    if parameter:
        parts.append(f"parameter={parameter}")
    if year:
        parts.append(f"year={year}")
    if month:
        parts.append(f"month={int(month):02d}")
    return "/".join(parts) + "/"


def read_parquet_blob(blob_name):
    """Download a single parquet blob and return it as a DataFrame."""
    blob_client = BLOB_SERVICE.get_blob_client(
        container=CONTAINER_NAME, blob=blob_name
    )
    data = blob_client.download_blob().readall()
    if len(data) == 0:
        return pd.DataFrame()
    return pd.read_parquet(io.BytesIO(data))


def read_all_parquets(prefix):
    """Read all parquet blobs under a prefix into one DataFrame."""
    blob_names = list_blobs(prefix)
    if not blob_names:
        print(f"No blobs found under: {prefix}")
        return pd.DataFrame()

    frames = []
    for name in blob_names:
        # Extract partition values from path
        parts = name.split("/")
        meta = {}
        for part in parts:
            if "=" in part:
                key, val = part.split("=", 1)
                meta[key] = val

        df = read_parquet_blob(name)
        for key, val in meta.items():
            df[key] = val
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    return combined


def main():
    parser = argparse.ArgumentParser(description="Query air quality parquet data from Azure")
    parser.add_argument("--list", action="store_true", help="List matching blobs without reading data")
    parser.add_argument("--blob", type=str, help="Read a specific blob path")
    parser.add_argument("--country", type=str, help="Filter by country code (e.g. GB, ZA)")
    parser.add_argument("--locality", type=str, help="Filter by locality (e.g. london)")
    parser.add_argument("--parameter", type=str, help="Filter by parameter (e.g. no2, pm25)")
    parser.add_argument("--year", type=str, help="Filter by year (e.g. 2022)")
    parser.add_argument("--month", type=str, help="Filter by month (e.g. 06)")
    parser.add_argument("--daily", action="store_true", help="Query daily parquet data instead of monthly")
    args = parser.parse_args()

    if args.blob:
        df = read_parquet_blob(args.blob)
        print(df.to_string(index=False))
        return

    if args.daily:
        if not all([args.country, args.locality, args.parameter, args.year, args.month]):
            print("--daily requires --country, --locality, --parameter, --year, and --month")
            return
        blob_path = (
            f"air_quality/"
            f"country={args.country}/"
            f"locality={args.locality}/"
            f"parameter={args.parameter}/"
            f"year={args.year}/"
            f"month={int(args.month):02d}/"
            f"daily.parquet"
        )
        print(f"Reading daily blob: {blob_path}\n")
        df = read_parquet_blob(blob_path)
        if df.empty:
            print("No daily data found.")
            return
        print(f"Total rows: {len(df)}")
        print(f"Columns: {list(df.columns)}\n")
        print(df.to_string(index=False))
        return

    prefix = build_prefix(
        country=args.country,
        locality=args.locality,
        parameter=args.parameter,
        year=args.year,
        month=args.month,
    )

    if args.list:
        blobs = list_blobs(prefix)
        print(f"Found {len(blobs)} blob(s) under: {prefix}\n")
        for b in blobs:
            print(f"  {b}")
        return

    print(f"Reading blobs under: {prefix}\n")
    df = read_all_parquets(prefix)
    if df.empty:
        return

    print(f"Total rows: {len(df)}")
    print(f"Columns: {list(df.columns)}\n")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
