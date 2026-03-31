"""Configuration loading for Telegram news ingestion."""

from typing import Optional

from pydantic import BaseModel, Field, ValidationError
from dotenv import load_dotenv
import os


def _env_bool(key: str, default: bool = False) -> bool:
    v = os.getenv(key)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


class AppConfig(BaseModel):
    """Application configuration from environment variables."""

    telegram_api_id: int = Field(alias="TELEGRAM_API_ID")
    telegram_api_hash: str = Field(alias="TELEGRAM_API_HASH")
    telegram_session_name: str = Field(alias="TELEGRAM_SESSION_NAME")
    ria_channel_username: str = Field(alias="RIA_CHANNEL_USERNAME")
    #: Daily-run Parquet (overwrite each ingest). Not the historical full dump.
    iterate_parquet_path: str = "data/ria_iterate.parquet"
    #: SOCKS5/HTTP proxy URL (e.g. socks5://127.0.0.1:1080) — often required if Telegram is blocked.
    telegram_proxy: Optional[str] = None
    #: full | abridged | intermediate | obfuscated — try abridged if direct TCP is filtered.
    telegram_connection: str = "full"
    telegram_use_ipv6: bool = False
    #: How many full fetch attempts on network failure (each attempt uses a new client).
    telegram_fetch_retries: int = 5
    #: MTProto proxy (alternative to SOCKS): host, port, secret — all three must be set.
    telegram_mtproxy_host: Optional[str] = None
    telegram_mtproxy_port: Optional[int] = None
    telegram_mtproxy_secret: Optional[str] = None


def load_config() -> AppConfig:
    """Load config from .env and process environment variables."""
    load_dotenv()

    data = {
        "TELEGRAM_API_ID": os.getenv("TELEGRAM_API_ID"),
        "TELEGRAM_API_HASH": os.getenv("TELEGRAM_API_HASH"),
        "TELEGRAM_SESSION_NAME": os.getenv("TELEGRAM_SESSION_NAME", "ria_session"),
        "RIA_CHANNEL_USERNAME": os.getenv("RIA_CHANNEL_USERNAME", "rian_ru"),
        "iterate_parquet_path": (
            os.getenv("ITERATE_PARQUET_PATH")
            or os.getenv("LIVE_PARQUET_PATH")
            or "data/ria_iterate.parquet"
        ),
        "telegram_proxy": os.getenv("TELEGRAM_PROXY") or None,
        "telegram_connection": os.getenv("TELEGRAM_CONNECTION", "full"),
        "telegram_use_ipv6": _env_bool("TELEGRAM_USE_IPV6", False),
        "telegram_fetch_retries": int(os.getenv("TELEGRAM_FETCH_RETRIES", "5")),
        "telegram_mtproxy_host": os.getenv("TELEGRAM_MTPROXY_HOST") or None,
        "telegram_mtproxy_port": (
            int(os.getenv("TELEGRAM_MTPROXY_PORT"))
            if os.getenv("TELEGRAM_MTPROXY_PORT")
            else None
        ),
        "telegram_mtproxy_secret": os.getenv("TELEGRAM_MTPROXY_SECRET") or None,
    }

    try:
        return AppConfig(**data)
    except ValidationError as exc:
        raise RuntimeError(
            "Invalid configuration. Check .env values for TELEGRAM_API_ID, "
            "TELEGRAM_API_HASH, TELEGRAM_SESSION_NAME, and RIA_CHANNEL_USERNAME."
        ) from exc
