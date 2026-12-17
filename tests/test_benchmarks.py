import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.benchmarks import CACHE_S, SERIES, DemoBenchmarks, FredBenchmarks, parse_latest
from backend.errors import NotConfigured, ProviderError
from backend.ratelimit import RateLimiter
from helpers import FakeResponse

KEY = "dummy-fred-key-not-real"


def obs(*pairs):
    return {"observations": [{"date": d, "value": v} for d, v in pairs]}


VALUES = {"SOFR": "4.31", "DGS3MO": "4.22", "DGS6MO": "4.10", "DGS1": "3.95"}


class Http:
    """Fake requests.get: records calls, answers per series."""

    def __init__(self, answers=None, raises=None):
        self.calls, self.answers, self.raises = [], answers or {}, raises

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {}), timeout))
        if self.raises:
            raise self.raises
        a = self.answers.get(params["series_id"])
        if isinstance(a, FakeResponse):
            return a
        return FakeResponse(obs(("2026-12-14", "."), ("2026-12-12", a or VALUES[params["series_id"]])))


def fred(http, now=lambda: 1000.0, **kw):
    return FredBenchmarks(http_get=http, api_key=KEY, now=now, **kw)


def test_parse_latest_skips_missing_and_garbage():
    assert parse_latest(obs(("2026-12-14", "."), ("2026-12-12", "4.3"))) == ("2026-12-12", 4.3)
    assert parse_latest(obs(("bad", "4.3"), ("2026-12-12", "nan"), ("2026-12-11", "500"))) is None
    assert parse_latest({}) is None and parse_latest(None) is None


def test_latest_returns_four_rows_in_page_shape():
    http = Http()
    body = fred(http).latest()
    assert body["source"] == "FRED" and body["warnings"] == [] and body["fetched_at_ms"] == 1_000_000
    assert [r["id"] for r in body["rows"]] == [s for s, _ in SERIES]
    sofr = body["rows"][0]
    assert sofr == {"id": "SOFR", "label": "SOFR (overnight)", "date": "2026-12-12", "value": 4.31}
    assert len(http.calls) == 4 and all(c[0].startswith("https://api.stlouisfed.org/") and c[2] == 10 for c in http.calls)
    assert {c[1]["series_id"] for c in http.calls} == {s for s, _ in SERIES}


def test_cache_and_force():
    t = [1000.0]
    http = Http()
    b = fred(http, now=lambda: t[0], limiter=RateLimiter(100))
    b.latest(); b.latest()
    assert len(http.calls) == 4
    t[0] += CACHE_S + 1
    b.latest()
    assert len(http.calls) == 8
    b.latest(force=True)
    assert len(http.calls) == 12


def test_missing_key_is_not_configured(monkeypatch):
    monkeypatch.setattr("backend.config._loaded", True)
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    http = Http()
    with pytest.raises(NotConfigured):
        FredBenchmarks(http_get=http).latest()
    assert http.calls == []                          # nothing was sent without a key


def test_key_comes_from_environment(monkeypatch):
    monkeypatch.setattr("backend.config._loaded", True)
    monkeypatch.setenv("FRED_API_KEY", KEY)
    http = Http()
    FredBenchmarks(http_get=http).latest()
    assert http.calls[0][1]["api_key"] == KEY


def test_one_series_failing_is_a_warning():
    http = Http({"DGS6MO": FakeResponse({}, 500)})
    body = fred(http).latest()
    assert [r["id"] for r in body["rows"]] == ["SOFR", "DGS3MO", "DGS1"]
    assert body["warnings"] and "DGS6MO" in body["warnings"][0]


def test_all_failing_raises():
    with pytest.raises(ProviderError):
        fred(Http(raises=TimeoutError("x"))).latest()


def test_bad_key_response_never_leaks_the_key():
    http = Http({s: FakeResponse({"error_message": f"Bad api_key {KEY}"}, 400) for s, _ in SERIES})
    with pytest.raises(ProviderError) as e:
        fred(http).latest()
    assert KEY not in str(e.value)


def test_network_error_text_is_not_echoed():
    http = Http(raises=ConnectionError(f"https://api.stlouisfed.org/x?api_key={KEY}"))
    with pytest.raises(ProviderError) as e:
        fred(http).latest()
    assert KEY not in str(e.value) and "ConnectionError" in str(e.value)


def test_budget_exhaustion_is_local():
    http = Http()
    body = fred(http, limiter=RateLimiter(max_per_min=2, clock=lambda: 0.0)).latest()
    assert [r["id"] for r in body["rows"]] == ["SOFR", "DGS3MO"] and len(body["warnings"]) == 2 and len(http.calls) == 2
    http = Http()
    with pytest.raises(ProviderError) as e:
        fred(http, limiter=RateLimiter(max_per_min=0, clock=lambda: 0.0)).latest()
    assert e.value.status == 429 and http.calls == []


def test_demo_benchmarks_need_no_key_or_network():
    body = DemoBenchmarks(now=lambda: 0, today="2026-12-15").latest()
    assert body["source"].startswith("Demo") and len(body["rows"]) == 4 and body["warnings"]
    assert all(r["date"] == "2026-12-15" for r in body["rows"])


def client(b):
    return TestClient(create_app(provider_factory=lambda: None, allowed_origins=[], benchmarks=b))


def test_endpoint_ok_and_refresh_flag():
    http = Http()
    c = client(fred(http, limiter=RateLimiter(100)))
    r = c.get("/api/benchmarks")
    assert r.status_code == 200 and len(r.json()["rows"]) == 4 and len(http.calls) == 4
    c.get("/api/benchmarks")
    assert len(http.calls) == 4                      # cached
    c.get("/api/benchmarks", params={"refresh": "true"})
    assert len(http.calls) == 8


def test_endpoint_errors_map_to_status(monkeypatch):
    monkeypatch.setattr("backend.config._loaded", True)
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    r = client(FredBenchmarks(http_get=Http())).get("/api/benchmarks")
    assert r.status_code == 503 and "FRED_API_KEY" in r.json()["error"]
    r = client(fred(Http(raises=TimeoutError()))).get("/api/benchmarks")
    assert r.status_code == 502
