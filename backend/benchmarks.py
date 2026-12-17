"""Benchmark rates (SOFR, T-bills, 1-year Treasury) from FRED, for the page's SOFR comparison.

FRED's API takes the key as a query parameter, so request URLs are secrets: errors never echo them (only the
exception type), and the host and series list are fixed constants, so nothing the page sends reaches the URL."""
from __future__ import annotations

import logging
import math
import os
import re
import threading
import time
from dataclasses import asdict, dataclass

from . import config
from .errors import NotConfigured, ProviderError
from .ratelimit import RateLimiter

log = logging.getLogger("backend.benchmarks")

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
SERIES = (("SOFR", "SOFR (overnight)"), ("DGS3MO", "3-month T-bill"),
          ("DGS6MO", "6-month T-bill"), ("DGS1", "1-year Treasury"))
CACHE_S = 30 * 60
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class Rate:
    id: str
    label: str
    date: str            # YYYY-MM-DD, the observation's date
    value: float         # percent, as FRED publishes it


def parse_latest(body: dict) -> tuple[str, float] | None:
    """Newest usable observation from a FRED response. FRED marks a missing value with '.'."""
    for o in (body or {}).get("observations") or []:
        day = o.get("date")
        try:
            v = float(o.get("value"))
        except (TypeError, ValueError):
            continue
        if isinstance(day, str) and _DATE.match(day) and math.isfinite(v) and -5.0 <= v <= 100.0:
            return day, v
    return None


class FredBenchmarks:
    source = "FRED"

    def __init__(self, http_get=None, api_key=None, limiter: RateLimiter | None = None, now=time.time):
        self._get = http_get
        self._key = api_key
        self._limiter = limiter or RateLimiter(max_per_min=20)
        self._now = now
        self._cache: dict | None = None
        self._lock = threading.Lock()

    def _api_key(self) -> str:
        key = self._key() if callable(self._key) else self._key
        if not key:
            config.load_env()
            key = os.environ.get("FRED_API_KEY")
        if not key:
            raise NotConfigured("FRED_API_KEY is not set. Get a free key at fred.stlouisfed.org, put it in .env, "
                                "or type a SOFR override on the page.")
        return key

    def _fetch_one(self, sid: str) -> tuple[str, float]:
        wait = self._limiter.try_acquire()
        if wait > 0:
            raise ProviderError(f"Request budget is spent; retry in {math.ceil(wait)} s.", status=429, retry_after=wait)
        get = self._get
        if get is None:
            import requests
            get = requests.get
        try:
            r = get(FRED_URL, params={"series_id": sid, "api_key": self._api_key(), "file_type": "json",
                                      "sort_order": "desc", "limit": 10}, timeout=10)
        except NotConfigured:
            raise
        except Exception as e:                       # never echo the text: it can contain the URL and key
            log.warning("FRED %s failed (%s)", sid, type(e).__name__)
            raise ProviderError(f"FRED request for {sid} failed ({type(e).__name__}).", status=502) from None
        if r.status_code in (400, 401, 403):
            raise ProviderError("FRED refused the API key. Check FRED_API_KEY in .env.", status=502)
        if r.status_code == 429:
            raise ProviderError("FRED rate limit hit; try again shortly.", status=429, retry_after=60)
        if r.status_code != 200:
            raise ProviderError(f"FRED returned HTTP {r.status_code} for {sid}.", status=502)
        try:
            got = parse_latest(r.json())
        except ValueError:
            got = None
        if got is None:
            raise ProviderError(f"FRED has no recent value for {sid}.", status=502)
        return got

    def latest(self, force: bool = False) -> dict:
        with self._lock:
            now = self._now()
            if not force and self._cache and now - self._cache["fetched_at"] < CACHE_S:
                return self._cache["body"]
            rows, warnings = [], []
            for sid, label in SERIES:
                try:
                    day, v = self._fetch_one(sid)
                    rows.append(Rate(sid, label, day, v))
                except NotConfigured:
                    raise
                except ProviderError as e:
                    if e.status == 429 and not rows:
                        raise
                    warnings.append(f"{sid}: {e}")
            if not rows:
                raise ProviderError("No benchmark rates were returned. " + " ".join(warnings), status=502)
            body = {"source": self.source, "fetched_at_ms": int(now * 1000),
                    "rows": [asdict(r) for r in rows], "warnings": warnings}
            self._cache = {"fetched_at": now, "body": body}
            return body


class DemoBenchmarks:
    """Invented rates for --demo. No network, no key."""
    source = "Demo (synthetic data)"

    def __init__(self, now=time.time, today: str | None = None):
        self._now, self._today = now, today

    def latest(self, force: bool = False) -> dict:
        day = self._today or time.strftime("%Y-%m-%d", time.gmtime(self._now()))
        vals = {"SOFR": 4.30, "DGS3MO": 4.25, "DGS6MO": 4.15, "DGS1": 4.00}
        return {"source": self.source, "fetched_at_ms": int(self._now() * 1000),
                "rows": [asdict(Rate(sid, label, day, vals[sid])) for sid, label in SERIES],
                "warnings": ["Demo data: synthetic, not real rates."]}
