"""IBKR quote provider (TWS / IB Gateway on this machine, via ib_async). Read-only: index level, option
parameters, and snapshot quotes for the strikes the request needs."""
from __future__ import annotations

import logging
import math
import time
from datetime import date

from ... import config
from ...errors import NotConfigured, ProviderError
from ...models import ExpiryChain, Snapshot, SnapshotRequest
from ...ratelimit import RateLimiter
from ...redact import redact
from ..common import filter_chain, pick_expiries, select_strikes, strike_window
from . import client as ibkr_client
from .parse import dte_from, iso_day, parse_chain

log = logging.getLogger("backend.ibkr")

DATA_TYPES = {1: "live", 2: "frozen", 3: "delayed", 4: "delayed-frozen"}
STRIKES_PER_CALL = ibkr_client.MAX_CONTRACTS_PER_CALL // 2


class IbkrProvider:
    name = "ibkr"

    def __init__(self, client_factory=ibkr_client.make_client, limiter: RateLimiter | None = None, now_ms=None,
                 today=None):
        self._factory = client_factory
        self._client = None
        self._limiter = limiter or RateLimiter(max_per_min=240)
        self._now_ms = now_ms or (lambda: int(time.time() * 1000))
        self._today = today or date.today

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
            return fn(self._get_client())
        except (ProviderError, PermissionError):
            raise
        except Exception as e:                       # never echo the raw text
            log.warning("%s failed: %s", what, redact(type(e).__name__))
            raise ProviderError(f"IBKR {what} failed ({type(e).__name__}).", status=502) from None

    def status(self) -> dict:
        try:
            ibkr_client.check_host(config.ibkr_host())
        except NotConfigured as e:
            return {"ok": False, "provider": self.name, "detail": str(e)}
        return {"ok": True, "provider": self.name,
                "detail": "Needs TWS or IB Gateway running and logged in, with Read-Only API ticked."}

    def fetch_snapshot(self, req: SnapshotRequest) -> Snapshot:
        req.validate()
        used0 = self._limiter.total
        spot = self._call("index quote", lambda c: c.index_price())
        if not spot or not math.isfinite(spot) or spot <= 0:
            raise ProviderError("IBKR returned no SPX level (market-data subscription for the index?).", status=502)
        lo, hi = strike_window(req, spot)

        params = {p["trading_class"]: p for p in self._call("option parameters", lambda c: c.option_params())}
        today = self._today()
        chains: list[ExpiryChain] = []
        warnings: list[str] = []
        types: set[int] = set()
        found_expiry = False
        for root in req.roots:
            p = params.get(root)
            if not p:
                warnings.append(f"{root}: no option parameters returned.")
                continue
            exps = [(iso_day(e), d) for e in p["expirations"] if (d := dte_from(e, today)) is not None]
            targets = pick_expiries(exps, req)
            found_expiry = found_expiry or bool(targets)
            strikes = select_strikes(p["strikes"], req, lo, hi)
            for day, dte in targets:
                raw_day = day.replace("-", "")
                rows: list[dict] = []
                try:
                    for i in range(0, len(strikes), STRIKES_PER_CALL):
                        part = strikes[i:i + STRIKES_PER_CALL]
                        rows += self._call(f"{root} {day}", lambda c, part=part: c.option_quotes(root, raw_day, part))
                except ProviderError as e:
                    if e.status in (401, 429, 503):      # the whole snapshot would fail the same way
                        raise
                    warnings.append(f"{root} {day}: {e}")
                    continue
                types.update(r["market_data_type"] for r in rows if r.get("market_data_type") in DATA_TYPES)
                chain, crossed = parse_chain(rows, root, raw_day, dte)
                if crossed:
                    warnings.append(f"{root} {day}: {crossed} crossed quote(s) ignored.")
                kept = filter_chain(chain, req, lo, hi)
                if kept:
                    chains.append(kept)
        if not found_expiry and not warnings:
            what = req.expiry or f"between {req.dte_min} and {req.dte_max} days"
            raise ProviderError(f"No expiration matches {what}.", status=404)
        if types - {1}:
            warnings.append("Data type: " + ", ".join(DATA_TYPES[t] for t in sorted(types)) +
                            " (not all real-time; check your IBKR market-data subscriptions).")
        if not chains and not warnings:
            warnings.append("No matching strikes with both a call and a put.")
        return Snapshot(provider=self.name, spot=spot, fetched_at_ms=self._now_ms(), chains=chains, warnings=warnings,
                        requests=self._limiter.total - used0, limit_per_min=self._limiter.max)
