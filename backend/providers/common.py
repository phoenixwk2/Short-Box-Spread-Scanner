"""Selection logic shared by every provider, so all sources filter the same way."""
from __future__ import annotations

import math

from ..models import ExpiryChain, SnapshotRequest, StrikeRow

STRIKE_STEP = 5.0               # SPX's finest listed spacing
MAX_STRIKE_COUNT = 500


def strike_window(req: SnapshotRequest, spot: float) -> tuple[float, float]:
    if req.strikes:
        return min(req.strikes), max(req.strikes)
    return spot - req.range_pts, spot + req.range_pts


def strike_count(spot: float, lo: float, hi: float) -> int:
    """Strikes to ask for so that [lo, hi] is covered. Twice the number needed per side of the money, because the
    broker may count strikes in total; any extra rows are dropped by filter_chain."""
    per_side = math.ceil(max(abs(spot - lo), abs(hi - spot)) / STRIKE_STEP) + 1
    return min(MAX_STRIKE_COUNT, 2 * per_side)


def pick_expiries(exps: list[tuple[str, int]], req: SnapshotRequest) -> list[tuple[str, int]]:
    if req.expiry:
        return [(d, n) for d, n in exps if d == req.expiry]
    return [(d, n) for d, n in exps if max(1, req.dte_min) <= n <= req.dte_max]


def _keep_multiple(k: float, m: float) -> bool:
    return m <= 0 or abs(k / m - round(k / m)) < 1e-9


def filter_chain(ch: ExpiryChain, req: SnapshotRequest, lo: float, hi: float) -> ExpiryChain | None:
    """Rows inside the window that match the strike rule and have both a call and a put."""
    rows: list[StrikeRow] = [
        r for r in ch.strikes
        if lo <= r.strike <= hi
        and (r.strike in req.strikes if req.strikes else _keep_multiple(r.strike, req.multiple))
        and r.call is not None and r.put is not None]
    return ExpiryChain(ch.root, ch.settle, ch.expiry, ch.dte, rows) if rows else None


def select_strikes(strikes: list[float], req: SnapshotRequest, lo: float, hi: float) -> list[float]:
    """Listed strikes inside the window that match the strike rule (used to avoid requesting quotes we would drop)."""
    return sorted(k for k in set(strikes)
                  if lo <= k <= hi and (k in req.strikes if req.strikes else _keep_multiple(k, req.multiple)))
