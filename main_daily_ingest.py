"""Daily ingest: one day -> archive Parquet + separate iterate Parquet (does not touch the full historical dump)."""

from __future__ import annotations

import argparse
import asyncio
from datetime import date, datetime
from pathlib import Path

from config import load_config
from storage import save_to_parquet
from telegram_client import fetch_messages_for_calendar_day


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch Telegram channel messages for one calendar day. "
            "Writes (1) an immutable daily archive file and (2) an overwrite iterate file "
            "for your daily agent — never appends to the historical full-corpus Parquet."
        ),
    )
    parser.add_argument(
        "--date",
        type=str,
        required=True,
        help='Calendar day in YYYY-MM-DD (e.g. "2026-03-27").',
    )
    parser.add_argument(
        "--tz",
        type=str,
        default="Europe/Moscow",
        help='IANA timezone for the day boundaries (default: Europe/Moscow).',
    )
    parser.add_argument(
        "--archive",
        "--output",
        dest="archive",
        type=str,
        default=None,
        help="Daily archive Parquet (immutable per day). Default: data/ria_daily_YYYYMMDD.parquet",
    )
    parser.add_argument(
        "--iterate",
        type=str,
        default=None,
        help=(
            "Overwrite Parquet for daily iteration (same rows as this day). "
            "Default: ITERATE_PARQUET_PATH or data/ria_iterate.parquet. "
            " Point your agent here — not at the full historical dump."
        ),
    )
    parser.add_argument(
        "--no-iterate",
        action="store_true",
        help="Only write the daily archive, skip the iterate file.",
    )
    parser.add_argument(
        "--max-messages",
        type=int,
        default=50_000,
        help="Safety cap on how many raw messages to scan (default: 50000).",
    )
    return parser.parse_args()


def _parse_date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


async def run(
    *,
    target: date,
    tz_name: str,
    archive: str | None,
    iterate: str | None,
    no_iterate: bool,
    max_messages: int,
) -> None:
    config = load_config()
    items = await fetch_messages_for_calendar_day(
        config=config,
        target_date=target,
        tz_name=tz_name,
        max_messages=max_messages,
    )

    if archive:
        archive_path = Path(archive)
    else:
        archive_path = Path("data") / f"ria_daily_{target.strftime('%Y%m%d')}.parquet"

    save_to_parquet(items, str(archive_path))
    print(f"Day {target} ({tz_name}): archive {len(items)} rows -> {archive_path}")

    if not no_iterate:
        iterate_path = Path(iterate) if iterate else Path(config.iterate_parquet_path)
        # Overwrite only: never merge into the historical full dump.
        save_to_parquet(items, str(iterate_path))
        print(f"Iterate (overwrite): {len(items)} rows -> {iterate_path}")


def main() -> None:
    args = parse_args()
    target = _parse_date(args.date)
    asyncio.run(
        run(
            target=target,
            tz_name=args.tz,
            archive=args.archive,
            iterate=args.iterate,
            no_iterate=args.no_iterate,
            max_messages=args.max_messages,
        )
    )


if __name__ == "__main__":
    main()
