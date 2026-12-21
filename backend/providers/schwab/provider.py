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
from ..common import filter_chain, pick_expiries, strike_count, strike_window
from . import client as schwab_client
from .parse import parse_chain, parse_expirations, parse_spot

log = logging.getLogger("backend.schwab")

SYMBOL = "$SPX"                 # Schwab's index symbol: SPX and SPXW options both hang off it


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
        used0 = self._limiter.total
        body = self._call("quote", lambda c: c.quotes(symbols=[SYMBOL], fields="quote"))
        spot = parse_spot(body, SYMBOL)
        if not spot:
            raise ProviderError("Schwab returned no SPX level.", status=502)

        lo, hi = strike_window(req, spot)
        count = strike_count(spot, lo, hi)

        exps = parse_expirations(self._call("expirations", lambda c: c.option_expiration_chain(SYMBOL)))
        targets = pick_expiries(exps, req)
        if not targets:
            what = req.expiry or f"between {req.dte_min} and {req.dte_max} days"
            raise ProviderError(f"No expiration matches {what}.", status=404)

        chains: list[ExpiryChain] = []
        warnings: list[str] = []
        short: list[str] = []                       # chains whose strikes stop inside the requested window
        slack = max(req.multiple, 25.0)             # listings need not reach the exact edge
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
                first, last = ch.strikes[0].strike, ch.strikes[-1].strike
                if first > lo + slack or last < hi - slack:
                    short.append(f"{ch.root} {day} has strikes {first:g} to {last:g} only")
                kept = filter_chain(ch, req, lo, hi)
                if kept:
                    chains.append(kept)
        if not chains and not warnings:
            warnings.append("No matching strikes with both a call and a put.")
        if short:
            warnings.append(f"Pairs may be missing (wanted {lo:.0f} to {hi:.0f}): " + ", ".join(short))
        return Snapshot(provider=self.name, spot=spot, fetched_at_ms=self._now_ms(), chains=chains, warnings=warnings,
                        requests=self._limiter.total - used0, limit_per_min=self._limiter.max)
