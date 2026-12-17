"""IBKR quote rows -> neutral models. Pure functions: no network, no files.

Rows are plain dicts built by the client (see client.py). IBKR reports 'no value' as -1 or NaN; both become None.
A crossed market (bid above ask) is treated as no quote rather than guessed at."""
from __future__ import annotations

import math
from datetime import date

from ...models import SETTLE, ExpiryChain, OptionQuote, StrikeRow


def num(v, lo: float = 0.0, hi: float = 1e6) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and lo <= x <= hi else None


def _int(v, hi: int = 10**9) -> int | None:
    x = num(v, 0.0, hi)
    return None if x is None else int(x)


def dte_from(expiry_yyyymmdd: str, today: date) -> int | None:
    try:
        d = date(int(expiry_yyyymmdd[:4]), int(expiry_yyyymmdd[4:6]), int(expiry_yyyymmdd[6:8]))
    except (ValueError, TypeError, IndexError):
        return None
    return (d - today).days


def iso_day(expiry_yyyymmdd: str) -> str:
    return f"{expiry_yyyymmdd[:4]}-{expiry_yyyymmdd[4:6]}-{expiry_yyyymmdd[6:8]}"


def parse_quote(row: dict) -> tuple[OptionQuote, bool]:
    """(quote, was_crossed)."""
    bid, ask = num(row.get("bid")), num(row.get("ask"))
    crossed = bid is not None and ask is not None and bid > ask
    if crossed:
        bid = ask = None
    t = num(row.get("time_ms"), 0.0, 1e14)
    return OptionQuote(
        symbol=str(row.get("symbol") or "").strip(),
        bid=bid, ask=ask,
        bid_size=_int(row.get("bid_size")), ask_size=_int(row.get("ask_size")),
        volume=_int(row.get("volume")), open_interest=_int(row.get("open_interest")),
        quote_time_ms=None if t is None else int(t)), crossed


def parse_chain(rows: list[dict], root: str, expiry: str, dte: int) -> tuple[ExpiryChain, int]:
    """One (root, expiry) chain from its rows, plus how many quotes were crossed and dropped.
    `expiry` is YYYYMMDD. Rows with a bad strike or right are skipped."""
    by_k: dict[float, dict] = {}
    crossed = 0
    for row in rows or []:
        strike, right = num(row.get("strike"), 0.0, 1e6), str(row.get("right") or "").upper()[:1]
        if strike is None or right not in ("C", "P"):
            continue
        q, bad = parse_quote(row)
        crossed += bad
        by_k.setdefault(strike, {"C": None, "P": None})[right] = q
    return ExpiryChain(root=root, settle=SETTLE[root], expiry=iso_day(expiry), dte=dte,
                       strikes=[StrikeRow(k, v["C"], v["P"]) for k, v in sorted(by_k.items())]), crossed
