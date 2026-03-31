"""Data models for Telegram news records."""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple

from pydantic import BaseModel


class TelegramNewsItem(BaseModel):
    """Structured representation of a Telegram channel message."""

    id: int
    date: datetime
    headline: str
    body: str
    full_text: str
    reply_to_msg_id: Optional[int] = None
    thread_root_id: Optional[int] = None


def split_headline_body(text: str) -> Tuple[str, str]:
    """Split text into headline and body by first empty line or newline."""
    cleaned = (text or "").strip()
    if not cleaned:
        return "", ""

    double_newline_pos = cleaned.find("\n\n")
    if double_newline_pos != -1:
        headline = cleaned[:double_newline_pos].strip()
        body = cleaned[double_newline_pos + 2 :].strip()
        return headline, body

    lines = cleaned.splitlines()
    headline = lines[0].strip() if lines else ""
    body = "\n".join(line for line in lines[1:]).strip() if len(lines) > 1 else ""
    return headline, body


def create_news_item(
    *,
    message_id: int,
    message_date: datetime,
    full_text: str,
    reply_to_msg_id: Optional[int],
) -> TelegramNewsItem:
    """Build TelegramNewsItem from raw message fields."""
    headline, body = split_headline_body(full_text)
    thread_root_id = reply_to_msg_id if reply_to_msg_id is not None else message_id

    return TelegramNewsItem(
        id=message_id,
        date=message_date,
        headline=headline,
        body=body,
        full_text=full_text or "",
        reply_to_msg_id=reply_to_msg_id,
        thread_root_id=thread_root_id,
    )
