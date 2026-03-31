"""Quick inspection for Parquet dump (min/max ids, dates, sample headlines)."""

from __future__ import annotations

import argparse

import polars as pl

from storage import load_parquet


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect a Parquet file with Telegram news.")
    parser.add_argument("path", type=str, help="Path to parquet file.")
    parser.add_argument("--n", type=int, default=3, help="How many rows to show from start/end.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    df = load_parquet(args.path)

    if df.is_empty():
        print("Parquet is empty.")
        return

    # Ensure we can sort reliably
    df_sorted = df.sort("date")

    first = df_sorted.head(args.n)
    last = df_sorted.tail(args.n)

    min_date = df.select(pl.col("date").min()).item()
    max_date = df.select(pl.col("date").max()).item()
    min_id = df.select(pl.col("id").min()).item()
    max_id = df.select(pl.col("id").max()).item()

    print(f"Rows: {df.height}")
    print(f"Date range: {min_date} .. {max_date}")
    print(f"ID range: {min_id} .. {max_id}")

    print("\nStart samples:")
    for row in first.iter_rows(named=True):
        print(f"- id={row['id']} date={row['date']} headline={row['headline']!r}")

    print("\nEnd samples:")
    for row in last.iter_rows(named=True):
        print(f"- id={row['id']} date={row['date']} headline={row['headline']!r}")


if __name__ == "__main__":
    main()

