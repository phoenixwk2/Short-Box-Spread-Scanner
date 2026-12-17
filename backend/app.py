"""Local API for the scanner page. Binds to 127.0.0.1 (see __main__), accepts only local Host headers,
allows only the page's own origin, and never returns tokens, account data or raw broker responses."""
from __future__ import annotations

import logging
import math

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config
from .benchmarks import FredBenchmarks
from .errors import NotConfigured, ProviderError
from .models import ROOTS, RequestError, SnapshotRequest
from .providers import get_provider
from .redact import RedactingFilter, redact

log = logging.getLogger("backend")
CHAINS = {"SPX": ("SPX",), "SPXW": ("SPXW",), "BOTH": ROOTS}


def _parse_strikes(text: str) -> tuple[float, ...]:
    out = []
    for part in (text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            v = float(part)
        except ValueError:
            raise RequestError(f"{part!r} is not a number") from None
        if not math.isfinite(v):
            raise RequestError("strikes must be finite numbers")
        out.append(v)
    return tuple(sorted(set(out)))


def create_app(provider_factory=None, allowed_origins: list[str] | None = None, benchmarks=None) -> FastAPI:
    app = FastAPI(title="Short Box Spread Scanner backend", docs_url=None, redoc_url=None, openapi_url=None)
    logging.getLogger("backend").addFilter(RedactingFilter())
    holder: dict = {}
    bench = benchmarks or FredBenchmarks()

    def provider():
        if "p" not in holder:                      # built on first use: the app starts without credentials
            holder["p"] = (provider_factory or (lambda: get_provider(config.provider_name())))()
        return holder["p"]

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins if allowed_origins is not None
                       else config.allowed_origins(), allow_methods=["GET"], allow_headers=[])

    @app.exception_handler(ProviderError)
    async def _provider_error(_req: Request, e: ProviderError):
        headers = {"Retry-After": str(math.ceil(e.retry_after))} if e.retry_after else None
        return JSONResponse({"error": redact(e)}, status_code=e.status, headers=headers)

    @app.exception_handler(RequestError)
    async def _bad_request(_req: Request, e: RequestError):
        return JSONResponse({"error": str(e)}, status_code=422)

    @app.get("/api/health")
    def health():
        try:
            return provider().status()
        except ProviderError as e:
            return JSONResponse({"ok": False, "detail": redact(e)}, status_code=200)

    @app.get("/api/benchmarks")
    def benchmarks_route(refresh: bool = Query(False)):
        return bench.latest(force=refresh)

    @app.get("/api/snapshot")
    def snapshot(chain: str = Query("SPXW"), dteMin: int = Query(90), dteMax: int = Query(130),
                 range: float = Query(150), mult: float = Query(25), strikes: str = Query(""),
                 expiry: str = Query("")):
        roots = CHAINS.get(chain.upper())
        if roots is None:
            raise RequestError("chain must be SPX, SPXW or BOTH")
        req = SnapshotRequest(roots=roots, dte_min=dteMin, dte_max=dteMax, range_pts=range, multiple=mult,
                              strikes=_parse_strikes(strikes), expiry=expiry).validate()
        return provider().fetch_snapshot(req).to_dict()

    return app
