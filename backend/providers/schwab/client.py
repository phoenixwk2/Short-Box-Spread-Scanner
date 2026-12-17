# Adapted from ThinkDesk (MIT), itself adapted from edge-trader-for-schwab (MIT). See NOTICE.md.
"""Read-only Schwab client built on schwabdev (https://github.com/tylerebowers/Schwabdev, MIT).

Only the three market-data methods below can be called. Order, account, transaction and streaming
methods are refused, so no code path here can see an account or place an order. Never widen the allowlist.

Tokens live in a schwabdev token database outside the repo (SCHWAB_TOKENS_DB, default ~/.schwabdev/tokens.db).
Schwab's refresh token lasts 7 days and can only be renewed in a browser, by the user:
`python -m backend.auth.schwab_login`. A background server must never reach schwabdev's interactive prompt,
so calls are refused before that point when the login is close to expiring."""
from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from ... import config
from ...errors import AuthExpired, NotConfigured

ALLOWED = frozenset({"quotes", "option_chains", "option_expiration_chain"})
REFRESH_TOKEN_DAYS = 7
SAFETY_HOURS = 2                 # schwabdev starts a browser login under ~60 min left: stay well clear
TOKEN_CACHE_S = 30.0             # the token file is read at most this often
_LOCK_TIMEOUT_S = 0.5            # sqlite's default of 5 s would stall a request thread
_issued: dict[str, tuple[float, datetime | None]] = {}


def _now_s() -> float:           # a seam for tests
    return time.monotonic()


def _read_issued(db: Path) -> datetime | None:
    """refresh_token_issued, the one timestamp column. Never touches the token values themselves."""
    con = sqlite3.connect(db, timeout=_LOCK_TIMEOUT_S)
    try:
        row = con.execute("select refresh_token_issued from schwabdev").fetchone()
    finally:
        con.close()
    if not row or not row[0]:
        return None
    issued = datetime.fromisoformat(row[0])
    return issued if issued.tzinfo is not None else issued.replace(tzinfo=timezone.utc)


def refresh_token_age_days(db: Path | None = None) -> float | None:
    """Days since the refresh token was issued, or None (no token file or unreadable). A file that is locked
    right now (another process is refreshing) keeps the last reading: busy is not expired."""
    db = Path(db or config.tokens_db())
    key = str(db)
    if not db.exists():              # sqlite3.connect would create an empty file
        _issued.pop(key, None)
        return None
    now = _now_s()
    cached = _issued.get(key)
    if cached is None or now - cached[0] >= TOKEN_CACHE_S:
        try:
            _issued[key] = (now, _read_issued(db))
        except (sqlite3.Error, ValueError) as e:
            locked = isinstance(e, sqlite3.OperationalError) and "locked" in str(e).lower()
            if not locked or cached is None:
                _issued.pop(key, None)
                return None
    issued = _issued[key][1]
    if issued is None:
        return None
    return (datetime.now(timezone.utc) - issued).total_seconds() / 86400


def auth_hours_left(db: Path | None = None) -> float | None:
    age = refresh_token_age_days(db)
    return None if age is None else (REFRESH_TOKEN_DAYS - age) * 24


def login_ok() -> bool:
    left = auth_hours_left()
    return left is not None and left >= SAFETY_HOURS


class ReadOnlyClient:
    """Exposes only the allowlisted schwabdev.Client methods. With `margin`, every call first checks the login
    and raises AuthExpired before schwabdev is reached."""

    def __init__(self, inner, allowed: frozenset[str] = ALLOWED, margin=None):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_allowed", allowed)
        object.__setattr__(self, "_margin", margin)

    def __getattr__(self, name):
        if name not in self._allowed:
            raise PermissionError(f"{name} is not allowed on this read-only client")
        attr = getattr(self._inner, name)
        margin = self._margin
        if margin is None or not callable(attr):
            return attr

        def call(*a, **k):
            if not margin():
                raise AuthExpired("Schwab login expired or expiring. Run `python -m backend.auth.schwab_login` "
                                  "in a terminal. Nothing was sent.")
            return attr(*a, **k)
        return call

    def __setattr__(self, name, value):
        raise PermissionError("ReadOnlyClient is immutable")


def make_client() -> ReadOnlyClient:
    config.load_env()
    if not login_ok():
        raise AuthExpired("Schwab login missing or expiring. Run `python -m backend.auth.schwab_login` in a terminal.")
    key, secret = os.environ.get("SCHWAB_APP_KEY"), os.environ.get("SCHWAB_APP_SECRET")
    if not key or not secret:
        raise NotConfigured("SCHWAB_APP_KEY / SCHWAB_APP_SECRET are not set. Copy .env.example to .env and fill them in.")
    import schwabdev

    def _no_prompt(*_a, **_k):
        raise AuthExpired("Schwab needs a browser login: run `python -m backend.auth.schwab_login` in a terminal.")

    inner = schwabdev.Client(
        app_key=key, app_secret=secret,
        callback_url=os.environ.get("SCHWAB_CALLBACK_URL", "https://127.0.0.1"),
        tokens_db=str(config.tokens_db()),
        call_on_auth=_no_prompt, open_browser_for_auth=False,
    )
    # schwabdev retries 429/5xx three times inside one call, which hides requests from the rate limiter.
    # No automatic retries anywhere.
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    inner._session.mount("https://", HTTPAdapter(max_retries=Retry(total=0, raise_on_status=False)))
    return ReadOnlyClient(inner, ALLOWED, margin=login_ok)
