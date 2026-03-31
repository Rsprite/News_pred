"""Storage helpers for Parquet and optional RAG loading."""

from __future__ import annotations

from pathlib import Path
from typing import List

import polars as pl

from models import TelegramNewsItem


def save_to_parquet(items: List[TelegramNewsItem], path: str) -> None:
    """Save TelegramNewsItem list to a Parquet file via Polars."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    rows = [item.model_dump(mode="python") for item in items]
    df = pl.DataFrame(rows) if rows else pl.DataFrame(
        schema={
            "id": pl.Int64,
            "date": pl.Datetime,
            "headline": pl.String,
            "body": pl.String,
            "full_text": pl.String,
            "reply_to_msg_id": pl.Int64,
            "thread_root_id": pl.Int64,
        }
    )
    df.write_parquet(str(target))


def load_parquet(path: str) -> pl.DataFrame:
    """Load a Parquet file into a Polars DataFrame."""
    return pl.read_parquet(path)


def merge_items_into_parquet(items: List[TelegramNewsItem], path: str) -> int:
    """
    Upsert `items` into a Parquet file by message `id` (newer row wins on duplicate).

    Optional helper for custom merges — do not point this at your one-off historical
    full-corpus dump unless you intentionally want to merge into it.

    If the file does not exist, it is created. If `items` is empty, the file is unchanged.
    Returns total row count after merge.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if not items:
        if target.exists():
            return pl.read_parquet(str(target)).height
        save_to_parquet([], str(target))
        return 0

    new_df = pl.DataFrame([item.model_dump(mode="python") for item in items])

    if not target.exists():
        new_df.write_parquet(str(target))
        return new_df.height

    old_df = pl.read_parquet(str(target))
    merged = pl.concat([old_df, new_df]).unique(subset=["id"], keep="last")
    merged.write_parquet(str(target))
    return merged.height


def build_documents_for_rag(df: pl.DataFrame) -> list[dict]:
    """Convert dataframe rows to plain document dicts for vector stores."""
    docs: list[dict] = []
    for row in df.iter_rows(named=True):
        docs.append(
            {
                "id": row["id"],
                "text": row["full_text"] or "",
                "metadata": {
                    "date": str(row["date"]),
                    "headline": row["headline"] or "",
                    "reply_to_msg_id": row["reply_to_msg_id"],
                    "thread_root_id": row["thread_root_id"],
                },
            }
        )
    return docs


# Optional example for the next step (RAG ingestion with Chroma):
#
# from chromadb import Client
# from chromadb.config import Settings
#
# def load_into_chroma(documents: list[dict], collection_name: str = "ria_news") -> None:
#     client = Client(Settings(anonymized_telemetry=False))
#     collection = client.get_or_create_collection(collection_name)
#     collection.add(
#         ids=[str(doc["id"]) for doc in documents],
#         documents=[doc["text"] for doc in documents],
#         metadatas=[doc["metadata"] for doc in documents],
#     )
