"""Settings from the environment. `.env` is read on first use, never at import, so tests and tooling that
import the package never touch the user's keys. Nothing here prints a value."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TOKENS_DB = "~/.schwabdev/tokens.db"      # outside the repo, so tokens can never be committed
DEFAULT_PORT = 8780
DEFAULT_ORIGINS = "http://localhost:8080,http://127.0.0.1:8080"
_loaded = False


def load_env(path: Path | None = None) -> None:
    """Load `.env` once. Values already in the environment win."""
    global _loaded
    if _loaded and path is None:
        return
    _loaded = True
    from dotenv import load_dotenv
    load_dotenv(path or ROOT / ".env")


def tokens_db() -> Path:
    load_env()
    return Path(os.path.expanduser(os.environ.get("SCHWAB_TOKENS_DB") or DEFAULT_TOKENS_DB))


def provider_name() -> str:
    load_env()
    return (os.environ.get("SBS_PROVIDER") or "schwab").strip().lower()


def port() -> int:
    load_env()
    try:
        return int(os.environ.get("SBS_PORT") or DEFAULT_PORT)
    except ValueError:
        return DEFAULT_PORT


def allowed_origins() -> list[str]:
    """Exact origins the page may call from. No wildcard, ever."""
    load_env()
    raw = os.environ.get("SBS_ALLOWED_ORIGINS") or DEFAULT_ORIGINS
    return [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
