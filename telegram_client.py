"""Telegram client utilities for fetching channel messages."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Awaitable, Callable, List, Optional, Type
from urllib.parse import unquote, urlparse
from zoneinfo import ZoneInfo

from telethon import TelegramClient
from telethon.tl.custom.message import Message

from config import AppConfig
from models import TelegramNewsItem, create_news_item

# Slightly slower history pulls, fewer disconnects on flaky networks (incl. Windows WinError 121).
_ITER_MESSAGES_WAIT_SEC = 1.0


def _connection_class(name: str) -> Type[Any]:
    from telethon.network import connection as conn

    key = (name or "full").strip().lower()
    mapping: dict[str, Type[Any]] = {
        "full": conn.ConnectionTcpFull,
        "abridged": conn.ConnectionTcpAbridged,
        "intermediate": conn.ConnectionTcpIntermediate,
        "obfuscated": conn.ConnectionTcpObfuscated,
    }
    return mapping.get(key, conn.ConnectionTcpFull)


def _proxy_tuple_from_url(url: str) -> tuple:
    """Build a PySocks-style proxy tuple from a URL (socks5/http)."""
    try:
        import socks
    except ImportError as exc:
        raise RuntimeError(
            "SOCKS/HTTP proxy requires PySocks: pip install PySocks"
        ) from exc

    p = urlparse(url.strip())
    scheme = (p.scheme or "socks5").lower()
    host = p.hostname
    if not host:
        raise ValueError("TELEGRAM_PROXY: missing host")
    port = p.port
    user = unquote(p.username) if p.username else None
    pw = unquote(p.password) if p.password else None

    if scheme in ("socks5", "socks"):
        port = port or 1080
        if user is not None:
            return (socks.SOCKS5, host, port, True, user, pw or "")
        return (socks.SOCKS5, host, port)
    if scheme in ("http", "https"):
        port = port or 8080
        if user is not None:
            return (socks.HTTP, host, port, True, user, pw or "")
        return (socks.HTTP, host, port)
    raise ValueError(f"TELEGRAM_PROXY: unsupported scheme {scheme!r} (use socks5 or http)")


def create_client(config: AppConfig) -> TelegramClient:
    """Create a Telethon client from application config (proxy / MTProxy / TCP mode)."""
    from telethon.network.connection.tcpmtproxy import ConnectionTcpMTProxyRandomizedIntermediate

    common = dict(
        session=config.telegram_session_name,
        api_id=config.telegram_api_id,
        api_hash=config.telegram_api_hash,
        timeout=90,
        connection_retries=30,
        retry_delay=5,
        request_retries=15,
        auto_reconnect=True,
        use_ipv6=config.telegram_use_ipv6,
    )

    # MTProto proxy (often used where Telegram is restricted)
    if (
        config.telegram_mtproxy_host
        and config.telegram_mtproxy_port is not None
        and config.telegram_mtproxy_secret
    ):
        proxy = (
            config.telegram_mtproxy_host,
            int(config.telegram_mtproxy_port),
            config.telegram_mtproxy_secret.strip(),
        )
        return TelegramClient(
            **common,
            connection=ConnectionTcpMTProxyRandomizedIntermediate,
            proxy=proxy,
        )

    proxy = None
    if config.telegram_proxy:
        proxy = _proxy_tuple_from_url(config.telegram_proxy)

    conn_cls = _connection_class(config.telegram_connection)
    return TelegramClient(**common, connection=conn_cls, proxy=proxy)


async def _run_fetch_with_retries(
    config: AppConfig,
    inner: Callable[[], Awaitable[List[TelegramNewsItem]]],
) -> List[TelegramNewsItem]:
    """Re-run a full fetch after network failures (each attempt uses a new connection)."""
    max_attempts = max(1, config.telegram_fetch_retries)
    last_err: Optional[BaseException] = None
    for attempt in range(max_attempts):
        try:
            return await inner()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            last_err = exc
            if attempt + 1 >= max_attempts:
                raise
            wait = min(120.0, 8.0 * (attempt + 1))
            await asyncio.sleep(wait)
    assert last_err is not None
    raise last_err


def _extract_reply_to_msg_id(message: Message) -> Optional[int]:
    """Extract reply-to message id if present."""
    if message.reply_to and getattr(message.reply_to, "reply_to_msg_id", None):
        return message.reply_to.reply_to_msg_id
    return None


async def fetch_messages(config: AppConfig, limit: int = 5000) -> List[TelegramNewsItem]:
    """
    Fetch messages from public Telegram channel.

    Iterates channel history in descending message id order.
    """
    return await fetch_messages_with_offset(config=config, limit=limit, offset_id=None)


async def fetch_messages_with_offset(
    *,
    config: AppConfig,
    limit: int = 5000,
    offset_id: Optional[int] = None,
) -> List[TelegramNewsItem]:
    """
    Fetch messages from public Telegram channel with optional `offset_id`.

    Notes:
    - `offset_id` in Telethon's `iter_messages` is *exclusive* and returns only
      messages strictly *previous* to the given message id, which is useful
      for "continue from last id without duplicates".
    """

    async def _once() -> List[TelegramNewsItem]:
        items: List[TelegramNewsItem] = []
        client = create_client(config)

        async with client:
            entity = await client.get_entity(config.ria_channel_username)

            iter_kwargs = {"limit": limit, "wait_time": _ITER_MESSAGES_WAIT_SEC}
            if offset_id is not None:
                iter_kwargs["offset_id"] = offset_id

            async for message in client.iter_messages(entity, **iter_kwargs):
                if message is None:
                    continue

                text = (message.text or "").strip()

                if not text:
                    continue

                reply_to_msg_id = _extract_reply_to_msg_id(message)

                item = create_news_item(
                    message_id=message.id,
                    message_date=message.date,
                    full_text=text,
                    reply_to_msg_id=reply_to_msg_id,
                )
                items.append(item)

        return items

    return await _run_fetch_with_retries(config, _once)


def _calendar_day_bounds_utc(target: date, tz_name: str) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of `target` in UTC for the given IANA timezone."""
    tz = ZoneInfo(tz_name)
    start_local = datetime.combine(target, time.min, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return (
        start_local.astimezone(timezone.utc),
        end_local.astimezone(timezone.utc),
    )


async def fetch_messages_for_calendar_day(
    *,
    config: AppConfig,
    target_date: date,
    tz_name: str = "Europe/Moscow",
    max_messages: int = 50_000,
) -> List[TelegramNewsItem]:
    """
    Fetch channel messages whose `message.date` falls on `target_date` in `tz_name`.

    Iterates newest-first with `offset_date=end_utc` (Telethon: messages strictly before
    that instant), then stops when messages are older than the start of the local day.
    """

    async def _once() -> List[TelegramNewsItem]:
        start_utc, end_utc = _calendar_day_bounds_utc(target_date, tz_name)
        items: List[TelegramNewsItem] = []
        client = create_client(config)
        n = 0

        async with client:
            entity = await client.get_entity(config.ria_channel_username)

            async for message in client.iter_messages(
                entity,
                offset_date=end_utc,
                limit=None,
                wait_time=_ITER_MESSAGES_WAIT_SEC,
            ):
                if message is None:
                    continue
                n += 1
                if n > max_messages:
                    break

                if message.date < start_utc:
                    break

                if message.date >= end_utc:
                    continue

                text = (message.text or "").strip()
                if not text:
                    continue

                reply_to_msg_id = _extract_reply_to_msg_id(message)
                items.append(
                    create_news_item(
                        message_id=message.id,
                        message_date=message.date,
                        full_text=text,
                        reply_to_msg_id=reply_to_msg_id,
                    )
                )

        return items

    return await _run_fetch_with_retries(config, _once)
