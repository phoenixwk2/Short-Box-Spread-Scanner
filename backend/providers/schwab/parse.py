# Response shapes adapted from ThinkDesk's chain parser (MIT). See NOTICE.md.
"""Schwab JSON -> neutral models. Pure functions: no network, no files. Every number is range-checked,
and Schwab's -999 'no value' marker becomes None."""
from __future__ import annotations

import math
import re
from datetime import date

from ...models import SETTLE, ExpiryChain, OptionQuote, StrikeRow

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_OCC_ROOT = re.compile(r"^([A-Z0-9.$/]{1,6}?)\s*\d{6}[CP]\d{8}$")


def num(v, lo: float = -math.inf, hi: float = math.inf) -> float | None:
    """A finite number in [lo, hi], else None. -999 and below means 'no value'."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x) or x <= -999.0 or not lo <= x <= hi:
        return None
    return x


def _int(v, lo: int = 0, hi: int = 10**9) -> int | None:
    x = num(v, lo, hi)
    return None if x is None else int(x)


def option_root(symbol) -> str | None:
    """'SPXW  261120P05900000' -> 'SPXW'."""
    if not isinstance(symbol, str):
        return None
    m = _OCC_ROOT.match(symbol.upper().strip())
    return m.group(1) if m else None


def parse_expirations(body: dict) -> list[tuple[str, int]]:
    """[(YYYY-MM-DD, dte)] sorted by date, from option_expiration_chain."""
    out = []
    for e in (body or {}).get("expirationList") or []:
        day, dte = e.get("expirationDate"), _int(e.get("daysToExpiration"), 0, 5000)
        if isinstance(day, str) and _DATE.match(day) and dte is not None:
            out.append((day, dte))
    return sorted(set(out))


def parse_spot(body: dict, symbol: str = "$SPX") -> float | None:
    """The index level from quotes(symbols=[symbol])."""
    q = ((body or {}).get(symbol) or {}).get("quote") or {}
    return num(q.get("lastPrice"), 0.0, 1e6) or num(q.get("mark"), 0.0, 1e6)


def _quote(c: dict) -> OptionQuote:
    bid, ask = num(c.get("bid"), 0.0, 1e6), num(c.get("ask"), 0.0, 1e6)
    return OptionQuote(
        symbol=str(c.get("symbol") or "").strip(),
        bid=bid, ask=ask,
        bid_size=_int(c.get("bidSize")), ask_size=_int(c.get("askSize")),
        volume=_int(c.get("totalVolume")), open_interest=_int(c.get("openInterest")),
        quote_time_ms=_int(c.get("quoteTimeInLong"), 0, 10**14),
    )


def parse_chain(body: dict, roots: tuple[str, ...]) -> list[ExpiryChain]:
    """Group contracts by (expiry, root in the contract's own symbol). SPX and SPXW can share a date and
    strike, so they must never share a row. Non-standard multipliers are skipped."""
    rows: dict[tuple[str, str], dict[float, dict]] = {}
    dtes: dict[tuple[str, str], int] = {}
    for side, key in (("call", "callExpDateMap"), ("put", "putExpDateMap")):
        for exp_key, by_strike in ((body or {}).get(key) or {}).items():
            day, _, dte_txt = str(exp_key).partition(":")
            if not _DATE.match(day):
                continue
            for _k, contracts in (by_strike or {}).items():
                for c in contracts or []:
                    root = option_root(c.get("symbol"))
                    strike = num(c.get("strikePrice"), 0.0, 1e6)
                    if root not in roots or strike is None or c.get("multiplier") not in (None, 100, 100.0):
                        continue
                    dte = _int(c.get("daysToExpiration"), 0, 5000)
                    if dte is None:
                        dte = _int(dte_txt, 0, 5000)
                    if dte is None:
                        dte = (date.fromisoformat(day) - date.today()).days
                    dtes[(day, root)] = dte
                    rows.setdefault((day, root), {}).setdefault(strike, {"call": None, "put": None})[side] = _quote(c)
    out = []
    for (day, root), by_k in sorted(rows.items()):
        out.append(ExpiryChain(
            root=root, settle=SETTLE[root], expiry=day, dte=dtes[(day, root)],
            strikes=[StrikeRow(k, v["call"], v["put"]) for k, v in sorted(by_k.items())]))
    return out
