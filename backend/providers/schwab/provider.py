"""Schwab (schwabdev) quote provider. Three read-only request types: the index level, the expiration list,
and one option chain per expiry."""
from __future__ import annotations

import logging
import math
import time

from ...errors import AuthExpired, NotConfigured, ProviderError
from ...models import ExpiryChain, Snapshot, SnapshotRequest
from ...ratelimit import RateLimiter
from ...redact import redact
from . import client as schwab_client
from .parse import parse_chain, parse_expirations, parse_spot

log = logging.getLogger("backend.schwab")

SYMBOL = "$SPX"                 # Schwab's index symbol: SPX and SPXW options both hang off it
STRIKE_STEP = 5.0               # SPX's finest listed spacing
MAX_STRIKE_COUNT = 500


def _keep_multiple(k: float, m: float) -> bool:
    return m <= 0 or abs(k / m - round(k / m)) < 1e-9


class SchwabProvider:
    name = "schwab"

    def __init__(self, client_factory=schwab_client.make_client, limiter: RateLimiter | None = None, now_ms=None):
        self._factory = client_factory
        self._client = None
        self._limiter = limiter or RateLimiter(max_per_min=60)
        self._now_ms = now_ms or (lambda: int(time.time() * 1000))

    # --- plumbing
    def _get_client(self):
        if self._client is None:
            self._client = self._factory()
        return self._client

    def _call(self, what: str, fn):
        wait = self._limiter.try_acquire()
        if wait > 0:
            raise ProviderError(f"Request budget is spent or paused; retry in {math.ceil(wait)} s.",
                                status=429, retry_after=wait)
        try:
            r = fn(self._get_client())
        except (AuthExpired, NotConfigured):
            raise
        except PermissionError:
            raise
        except Exception as e:                      # network errors, timeouts: never echo the raw text
            log.warning("%s failed: %s", what, redact(type(e).__name__))
            raise ProviderError(f"Schwab {what} failed ({type(e).__name__}).", status=502) from None
        code = r.status_code
        if code == 429:
            try:
                retry = float(r.headers.get("Retry-After", 60))
            except (TypeError, ValueError):
                retry = 60.0
            self._limiter.pause(retry)
            raise ProviderError("Schwab rate limit hit; paused.", status=429, retry_after=retry)
        if code in (401, 403):
            raise AuthExpired("Schwab refused the login. Run `python -m backend.auth.schwab_login` in a terminal.")
        if code != 200:
            raise ProviderError(f"Schwab {what} returned HTTP {code}.", status=502)
        try:
            return r.json()
        except ValueError:
            raise ProviderError(f"Schwab {what} returned an unreadable body.", status=502) from None

    # --- QuoteProvider
    def status(self) -> dict:
        left = schwab_client.auth_hours_left()
        if left is None:
            return {"ok": False, "provider": self.name, "detail": "No Schwab login found. Run the login helper."}
        if left < schwab_client.SAFETY_HOURS:
            return {"ok": False, "provider": self.name, "detail": "Schwab login expired or expiring. Sign in again.",
                    "login_hours_left": round(max(left, 0.0), 1)}
        return {"ok": True, "provider": self.name, "detail": "Signed in.", "login_hours_left": round(left, 1)}

    def fetch_snapshot(self, req: SnapshotRequest) -> Snapshot:
        req.validate()
        body = self._call("quote", lambda c: c.quotes(symbols=[SYMBOL], fields="quote"))
        spot = parse_spot(body, SYMBOL)
        if not spot:
            raise ProviderError("Schwab returned no SPX level.", status=502)

        if req.strikes:
            lo, hi = min(req.strikes), max(req.strikes)
        else:
            lo, hi = spot - req.range_pts, spot + req.range_pts
        count = min(MAX_STRIKE_COUNT, math.ceil(max(abs(spot - lo), abs(hi - spot)) / STRIKE_STEP) + 1)

        exps = parse_expirations(self._call("expirations", lambda c: c.option_expiration_chain(SYMBOL)))
        targets = [(d, dte) for d, dte in exps if max(1, req.dte_min) <= dte <= req.dte_max]
        if not targets:
            raise ProviderError(f"No expirations fall between {req.dte_min} and {req.dte_max} days.", status=404)

        chains: list[ExpiryChain] = []
        warnings: list[str] = []
        for day, _dte in targets:
            try:
                data = self._call(f"chain {day}", lambda c, day=day: c.option_chains(
                    SYMBOL, contractType="ALL", strikeCount=count, includeUnderlyingQuote=False,
                    fromDate=day, toDate=day))
            except ProviderError as e:
                if e.status in (401, 429):          # the whole snapshot would fail the same way
                    raise
                warnings.append(f"{day}: {e}")
                continue
            for ch in parse_chain(data, req.roots):
                rows = [r for r in ch.strikes if lo <= r.strike <= hi
                        and (r.strike in req.strikes if req.strikes else _keep_multiple(r.strike, req.multiple))]
                rows = [r for r in rows if r.call is not None and r.put is not None]
                if rows:
                    chains.append(ExpiryChain(ch.root, ch.settle, ch.expiry, ch.dte, rows))
        if not chains and not warnings:
            warnings.append("No matching strikes with both a call and a put.")
        return Snapshot(provider=self.name, spot=spot, fetched_at_ms=self._now_ms(), chains=chains, warnings=warnings)
