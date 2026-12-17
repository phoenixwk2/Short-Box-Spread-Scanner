"""Synthetic quotes for trying the page without a broker. Invented numbers: a flat SPX level, a constant
financing rate built into put-call parity, and a fixed half-point spread. Never a real market."""
from __future__ import annotations

import math
import time
from datetime import date, timedelta

from ..models import SETTLE, ExpiryChain, OptionQuote, Snapshot, SnapshotRequest, StrikeRow
from .common import filter_chain, pick_expiries, strike_window

SPOT = 7550.0
RATE = 0.046                      # the implied financing rate every synthetic box will show, before slippage
HALF_SPREAD = 0.10
WIDE_HALF_SPREAD = 1.0           # strikes divisible by 200 get a wide market, so the page's "Wide" flag has something to show
STALE_MS = 45 * 60 * 1000        # every third expiry carries quotes this old, for the "Stale" flag


def _third_friday(d: date) -> bool:
    return d.weekday() == 4 and 15 <= d.day <= 21


def _expiries(today: date, horizon: int = 220) -> list[tuple[str, int]]:
    out = []
    for n in range(1, horizon):
        d = today + timedelta(days=n)
        if d.weekday() == 4:
            out.append((d.isoformat(), n))
    return out


def _quote(symbol: str, mid: float, quote_ms: int, strike: float) -> OptionQuote:
    mid = max(mid, 1.5)
    half = WIDE_HALF_SPREAD if strike % 200 == 0 else HALF_SPREAD
    size = 2 if strike % 150 == 0 and strike % 200 != 0 else 10         # a few thin strikes, for the "Thin" flag
    return OptionQuote(symbol, round(mid - half, 2), round(mid + half, 2), size, size, 100, 1000, quote_ms)


class DemoProvider:
    name = "demo"

    def __init__(self, today: date | None = None, now_ms=None):
        self._today = today
        self._now_ms = now_ms or (lambda: int(time.time() * 1000))

    def status(self) -> dict:
        return {"ok": True, "provider": self.name, "detail": "Synthetic demo data. Not a real market."}

    def fetch_snapshot(self, req: SnapshotRequest) -> Snapshot:
        req.validate()
        now = self._now_ms()
        lo, hi = strike_window(req, SPOT)
        chains = []
        for i, (day, dte) in enumerate(pick_expiries(_expiries(self._today or date.today()), req)):
            quote_ms = max(0, now - STALE_MS) if i % 3 == 2 else now
            df = math.exp(-RATE * dte / 365)
            for root in req.roots:
                if root == "SPX" and not _third_friday(date.fromisoformat(day)):
                    continue
                rows = []
                k = math.floor((SPOT - 400) / 5) * 5.0
                while k <= SPOT + 400:
                    put = 30.0 + max(0.0, k - SPOT)            # arbitrary shape; parity below fixes the call
                    call = put + SPOT - k * df                 # C - P = S - K * exp(-r T)
                    tag = f"{root:<6}{day[2:4]}{day[5:7]}{day[8:10]}"
                    rows.append(StrikeRow(k, _quote(f"{tag}C{int(k * 1000):08d}", call, quote_ms, k),
                                          _quote(f"{tag}P{int(k * 1000):08d}", put, quote_ms, k)))
                    k += 5.0
                kept = filter_chain(ExpiryChain(root, SETTLE[root], day, dte, rows), req, lo, hi)
                if kept:
                    chains.append(kept)
        if not chains:
            return Snapshot(self.name, SPOT, now, [], ["No matching expirations or strikes."])
        return Snapshot(self.name, SPOT, now, chains, ["Demo data: synthetic, not a real market."])
