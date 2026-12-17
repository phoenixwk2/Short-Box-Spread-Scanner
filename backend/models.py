"""Provider-neutral data shapes. Every provider (Schwab, IBKR, ...) returns these and nothing else.

Quotes are per option, per unit, as the broker reports them. A missing value is None, never 0 or -999."""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field

ROOTS = ("SPX", "SPXW")                 # SPX = AM-settled monthlies, SPXW = PM-settled weeklies and quarterlies
SETTLE = {"SPX": "AM", "SPXW": "PM"}


@dataclass(frozen=True)
class OptionQuote:
    symbol: str
    bid: float | None
    ask: float | None
    bid_size: int | None
    ask_size: int | None
    volume: int | None
    open_interest: int | None
    quote_time_ms: int | None           # broker's quote timestamp, epoch milliseconds


@dataclass(frozen=True)
class StrikeRow:
    strike: float
    call: OptionQuote | None
    put: OptionQuote | None


@dataclass(frozen=True)
class ExpiryChain:
    root: str                           # "SPX" or "SPXW"
    settle: str                         # "AM" or "PM"
    expiry: str                         # YYYY-MM-DD
    dte: int
    strikes: list[StrikeRow]


@dataclass
class Snapshot:
    provider: str
    spot: float
    fetched_at_ms: int
    chains: list[ExpiryChain]
    warnings: list[str] = field(default_factory=list)
    requests: int = 0                   # broker requests this snapshot used (0 when not counted)
    limit_per_min: int = 0              # the request budget per minute it counts against (0 = none)

    def newest_quote_ms(self) -> int | None:
        times = [q.quote_time_ms for c in self.chains for r in c.strikes for q in (r.call, r.put)
                 if q is not None and q.quote_time_ms]
        return max(times) if times else None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["newest_quote_ms"] = self.newest_quote_ms()
        return d


class RequestError(ValueError):
    """The caller asked for something out of bounds."""


@dataclass(frozen=True)
class SnapshotRequest:
    roots: tuple[str, ...] = ("SPXW",)
    dte_min: int = 90
    dte_max: int = 130
    range_pts: float = 150.0            # strikes within this many SPX points of the index level
    multiple: float = 25.0              # keep strikes divisible by this (0 = all)
    strikes: tuple[float, ...] = ()     # specific strikes; when set, replaces the range
    expiry: str = ""                    # one YYYY-MM-DD; when set, replaces the DTE window

    def validate(self) -> "SnapshotRequest":
        if not self.roots or any(r not in ROOTS for r in self.roots):
            raise RequestError("roots must be SPX, SPXW or both")
        for name, v, lo, hi in (("dte_min", self.dte_min, 0, 1000), ("dte_max", self.dte_max, 0, 1000),
                                ("range_pts", self.range_pts, 1, 1500), ("multiple", self.multiple, 0, 1000)):
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or not lo <= v <= hi:
                raise RequestError(f"{name} must be between {lo} and {hi}")
        if self.dte_min > self.dte_max:
            raise RequestError("dte_min must not exceed dte_max")
        if self.expiry and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", self.expiry):
            raise RequestError("expiry must be YYYY-MM-DD")
        if len(self.strikes) > 60:
            raise RequestError("at most 60 specific strikes")
        if any((not math.isfinite(k)) or k <= 0 or k > 100000 for k in self.strikes):
            raise RequestError("strikes must be positive numbers")
        return self
