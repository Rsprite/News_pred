"""CLI entrypoint to fetch Telegram channel history and save Parquet."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
from pathlib import Path

from config import load_config
from storage import save_to_parquet
from telegram_client import fetch_messages_with_offset


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Ingest Telegram channel messages to Parquet.")
    parser.add_argument(
        "--limit",
        type=int,
        default=5000,
        help="Maximum number of messages to fetch (default: 5000).",
    )
    parser.add_argument(
        "--offset-id",
        type=int,
        default=None,
        help=(
            "Start fetching messages strictly *previous* to this Telegram message id "
            "(exclusive in Telethon; helps avoid duplicates). Example: 330886"
        ),
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/ria_full_dump.parquet",
        help="Output parquet file path.",
    )
    return parser.parse_args()


async def run(limit: int, output: str, offset_id: int | None) -> None:
    """Run ingestion workflow."""
    config = load_config()
    items = await fetch_messages_with_offset(config=config, limit=limit, offset_id=offset_id)

    output_path = Path(output)
    if output_path.name == "ria_full_dump.parquet":
        today_suffix = datetime.now().strftime("%Y%m%d")
        output_path = Path("data") / f"ria_{today_suffix}.parquet"

    save_to_parquet(items, str(output_path))
    print(f"Saved {len(items)} messages to {output_path}")


def main() -> None:
    """Main synchronous wrapper for asyncio run."""
    args = parse_args()
    asyncio.run(run(limit=args.limit, output=args.output, offset_id=args.offset_id))


if __name__ == "__main__":
    main()
