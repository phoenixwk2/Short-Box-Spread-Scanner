"""Request counts, the per-minute budget, and Retry-After in the error body."""
from datetime import date

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.models import SnapshotRequest
from backend.providers.ibkr.provider import IbkrProvider
from backend.providers.schwab.provider import SchwabProvider
from backend.ratelimit import RateLimiter
from helpers import FakeResponse, FakeSchwab
from test_ibkr import FakeIb


def test_limiter_counts_grants_only():
    t = [0.0]
    lim = RateLimiter(max_per_min=2, clock=lambda: t[0])
    assert lim.try_acquire() == 0 and lim.try_acquire() == 0 and lim.try_acquire() > 0
    assert lim.total == 2


def test_schwab_snapshot_reports_its_request_count_and_budget():
    p = SchwabProvider(client_factory=lambda: FakeSchwab(), limiter=RateLimiter(max_per_min=60), now_ms=lambda: 1)
    s = p.fetch_snapshot(SnapshotRequest().validate())
    assert s.requests == 3 and s.limit_per_min == 60          # quote + expirations + one chain
    s2 = p.fetch_snapshot(SnapshotRequest().validate())
    assert s2.requests == 3                                    # per snapshot, not cumulative
    assert s2.to_dict()["requests"] == 3 and s2.to_dict()["limit_per_min"] == 60


def test_ibkr_snapshot_reports_its_request_count():
    p = IbkrProvider(client_factory=lambda: FakeIb(), now_ms=lambda: 1, today=lambda: date(2026, 12, 17))
    s = p.fetch_snapshot(SnapshotRequest().validate())
    assert s.requests >= 3 and s.limit_per_min == 240


def test_429_carries_retry_after_in_body_and_header():
    class Limited(FakeSchwab):
        def quotes(self, **kw):
            return FakeResponse({}, 429, {"Retry-After": "42"})
    app = create_app(provider_factory=lambda: SchwabProvider(client_factory=lambda: Limited(), now_ms=lambda: 1),
                     allowed_origins=[])
    r = TestClient(app).get("/api/snapshot")
    assert r.status_code == 429 and r.json()["retry_after"] == 42 and r.headers["retry-after"] == "42"
