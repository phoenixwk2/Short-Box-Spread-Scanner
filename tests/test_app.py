from fastapi.testclient import TestClient

from backend.app import create_app
from backend.errors import NotConfigured
from backend.providers.schwab.provider import SchwabProvider
from helpers import FakeSchwab

ORIGIN = "http://localhost:8080"


def client(fake=None, factory=None):
    f = factory or (lambda: SchwabProvider(client_factory=lambda: fake or FakeSchwab(), now_ms=lambda: 5))
    return TestClient(create_app(provider_factory=f, allowed_origins=[ORIGIN]))


def test_snapshot_endpoint_shape():
    r = client().get("/api/snapshot", params={"chain": "SPXW", "dteMin": 90, "dteMax": 130, "range": 150, "mult": 25})
    assert r.status_code == 200
    d = r.json()
    assert d["provider"] == "schwab" and d["spot"] == 7550.0 and d["newest_quote_ms"]
    ch = d["chains"][0]
    assert ch["settle"] == "PM" and ch["strikes"][0]["call"]["bid"] == 10.0


def test_specific_strikes_param():
    r = client().get("/api/snapshot", params={"strikes": "7500, 7600"})
    assert [s["strike"] for s in r.json()["chains"][0]["strikes"]] == [7500.0, 7600.0]


def test_bad_input_is_422_not_500():
    c = client()
    assert c.get("/api/snapshot", params={"chain": "XYZ"}).status_code == 422
    assert c.get("/api/snapshot", params={"strikes": "abc"}).status_code == 422
    assert c.get("/api/snapshot", params={"dteMin": 200, "dteMax": 10}).status_code == 422
    assert c.get("/api/snapshot", params={"range": 99999}).status_code == 422


def test_unconfigured_provider_is_503_and_health_still_answers():
    def boom():
        raise NotConfigured("SCHWAB_APP_KEY is not set.")
    c = client(factory=boom)
    assert c.get("/api/snapshot").status_code == 503
    h = c.get("/api/health")
    assert h.status_code == 200 and h.json()["ok"] is False


def test_foreign_host_is_rejected():
    r = client().get("/api/health", headers={"Host": "evil.example"})
    assert r.status_code == 400


def test_cors_allows_only_the_page_origin():
    c = client()
    ok = c.get("/api/health", headers={"Origin": ORIGIN})
    assert ok.headers.get("access-control-allow-origin") == ORIGIN
    bad = c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_no_wildcard_origin_from_config(monkeypatch):
    from backend import config
    monkeypatch.setattr(config, "_loaded", True)
    monkeypatch.setenv("SBS_ALLOWED_ORIGINS", "*, http://localhost:8080")
    assert config.allowed_origins() == ["http://localhost:8080"]


def test_no_docs_or_openapi_exposed():
    c = client()
    assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404


def test_only_get_is_allowed():
    c = client()
    assert c.post("/api/snapshot").status_code == 405


def test_no_order_or_account_routes_exist():
    paths = {r.path for r in create_app(provider_factory=lambda: None).routes}
    assert paths == {"/api/health", "/api/snapshot", "/api/benchmarks", "/", "/index.html"}   # API plus the page itself
