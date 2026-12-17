"""Local API for the scanner page. Binds to 127.0.0.1 (see __main__), accepts only local Host headers,
allows only the page's own origin, and never returns tokens, account data or raw broker responses."""
from __future__ import annotations

import logging
import math

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config
from .benchmarks import FredBenchmarks
from .errors import NotConfigured, ProviderError
from .models import ROOTS, RequestError, SnapshotRequest
from .providers import get_provider
from .redact import RedactingFilter, redact

log = logging.getLogger("backend")
CHAINS = {"SPX": ("SPX",), "SPXW": ("SPXW",), "BOTH": ROOTS}
PAGE = config.ROOT / "index.html"
# The page may talk to this machine and nothing else; fonts and images are embedded.
PAGE_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; "
            "connect-src http://127.0.0.1:* http://localhost:*; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
SERVED_MARK = '<meta name="sbs-served-by-backend" content="1">'


def _page_html() -> str:
    html = PAGE.read_text(encoding="utf-8")
    return html.replace("<head>", "<head>\n" + SERVED_MARK, 1)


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
        body = {"error": redact(e)}
        if e.retry_after:
            body["retry_after"] = math.ceil(e.retry_after)       # in the body too: browsers hide Retry-After from other origins
        return JSONResponse(body, status_code=e.status, headers=headers)

    @app.exception_handler(RequestError)
    async def _bad_request(_req: Request, e: RequestError):
        return JSONResponse({"error": str(e)}, status_code=422)

    @app.get("/", include_in_schema=False)
    @app.get("/index.html", include_in_schema=False)
    def page():
        """The scanner page itself, so one command gives a working app. Only this one file is served."""
        return HTMLResponse(_page_html(), headers={"Content-Security-Policy": PAGE_CSP, "Cache-Control": "no-store",
                                                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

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
