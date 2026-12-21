from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.errors import NotConfigured, ProviderError
from backend.models import RequestError, SnapshotRequest
from backend.providers import get_provider
from backend.providers.common import filter_chain, pick_expiries, strike_count, strike_window
from backend.providers.demo import RATE, SPOT, DemoProvider
from backend.providers.schwab.provider import SchwabProvider
from helpers import FakeSchwab

TODAY = date(2027, 1, 4)           # a Monday


def demo():
    return DemoProvider(today=TODAY, now_ms=lambda: 42)


def test_expiry_validation():
    SnapshotRequest(expiry="2027-03-19").validate()
    for bad in ("2027-3-19", "tomorrow", "2027-03-19; drop"):
        with pytest.raises(RequestError):
            SnapshotRequest(expiry=bad).validate()


def test_pick_expiries_expiry_overrides_window():
    exps = [("2027-03-19", 100), ("2027-06-18", 190)]
    assert pick_expiries(exps, SnapshotRequest(expiry="2027-06-18", dte_min=1, dte_max=2)) == [("2027-06-18", 190)]
    assert pick_expiries(exps, SnapshotRequest(dte_min=90, dte_max=130)) == [("2027-03-19", 100)]
    assert pick_expiries(exps, SnapshotRequest(expiry="2030-01-01")) == []


def test_window_and_count():
    assert strike_window(SnapshotRequest(strikes=(7600.0, 7500.0)), 7550.0) == (7500.0, 7600.0)
    assert strike_window(SnapshotRequest(range_pts=100), 7550.0) == (7450.0, 7650.0)
    assert strike_count(7550.0, 7400.0, 7700.0) == 62 and strike_count(7550.0, 1.0, 20000.0) == 500


def test_schwab_single_expiry_request():
    fake = FakeSchwab(exps=(("2027-03-19", 100), ("2027-06-18", 190)))
    p = SchwabProvider(client_factory=lambda: fake, now_ms=lambda: 1)
    snap = p.fetch_snapshot(SnapshotRequest(expiry="2027-06-18", strikes=(7525.0, 7550.0)))
    assert [c.expiry for c in snap.chains] == ["2027-06-18"]
    assert [r.strike for r in snap.chains[0].strikes] == [7525.0, 7550.0]
    assert [kw["fromDate"] for n, kw in fake.calls if n == "option_chains"] == ["2027-06-18"]
    with pytest.raises(ProviderError) as e:
        p.fetch_snapshot(SnapshotRequest(expiry="2031-01-01"))
    assert e.value.status == 404


def test_demo_snapshot_shape_and_roots():
    snap = demo().fetch_snapshot(SnapshotRequest(roots=("SPX", "SPXW"), dte_min=90, dte_max=130))
    assert snap.provider == "demo" and snap.spot == SPOT and snap.fetched_at_ms == 42
    roots = {c.root for c in snap.chains}
    assert roots == {"SPX", "SPXW"}
    for c in snap.chains:
        if c.root == "SPX":
            assert date.fromisoformat(c.expiry).weekday() == 4 and 15 <= date.fromisoformat(c.expiry).day <= 21
            assert c.settle == "AM"
        assert all(r.call.bid < r.call.ask and r.put.bid < r.put.ask for r in c.strikes)
        assert all(r.strike % 25 == 0 and abs(r.strike - SPOT) <= 150 for r in c.strikes)
    assert any("synthetic" in w.lower() for w in snap.warnings)


def test_demo_box_rate_matches_built_in_rate():
    """A short box on demo quotes, priced at mid, must give back the financing rate baked into the data."""
    snap = demo().fetch_snapshot(SnapshotRequest(dte_min=90, dte_max=130, strikes=(7500.0, 7600.0)))
    ch = snap.chains[0]
    lo, hi = ch.strikes
    mid = lambda q: (q.bid + q.ask) / 2
    credit = (mid(lo.call) - mid(lo.put)) - (mid(hi.call) - mid(hi.put))   # sell lo call + hi put, buy hi call + lo put
    width = hi.strike - lo.strike
    assert 0 < credit < width
    implied = (width / credit) ** (365 / ch.dte) - 1
    assert implied == pytest.approx(RATE, abs=0.004)    # bid/ask rounding and the half-point floor leave a hair of error


def test_demo_empty_window_has_a_warning():
    snap = demo().fetch_snapshot(SnapshotRequest(dte_min=500, dte_max=600))
    assert snap.chains == [] and snap.warnings


def test_registry():
    assert get_provider("demo").name == "demo"
    with pytest.raises(NotConfigured):
        get_provider("nope")


def test_app_expiry_param_and_validation():
    c = TestClient(create_app(provider_factory=lambda: SchwabProvider(client_factory=lambda: FakeSchwab(), now_ms=lambda: 1),
                              allowed_origins=[]))
    ok = c.get("/api/snapshot", params={"expiry": "2027-03-19", "strikes": "7500,7600"})
    assert ok.status_code == 200 and ok.json()["chains"][0]["expiry"] == "2027-03-19"
    assert c.get("/api/snapshot", params={"expiry": "bad"}).status_code == 422
    assert c.get("/api/snapshot", params={"expiry": "2031-01-01"}).status_code == 404


def test_filter_chain_returns_none_when_nothing_matches():
    snap = demo().fetch_snapshot(SnapshotRequest(dte_min=90, dte_max=130))
    ch = snap.chains[0]
    assert filter_chain(ch, SnapshotRequest(strikes=(1.0,)), 0, 10) is None


def test_demo_includes_wide_thin_and_stale_quotes_for_the_page_flags():
    now = 10_000_000_000
    snap = DemoProvider(today=TODAY, now_ms=lambda: now).fetch_snapshot(SnapshotRequest(dte_min=1, dte_max=200, range_pts=400))
    quotes = [q for c in snap.chains for r in c.strikes for q in (r.call, r.put) if q]
    assert all(q.bid > 0 and q.ask > q.bid for q in quotes)
    assert any(q.ask - q.bid > 1.5 for q in quotes), "no wide market"
    assert any(q.bid_size == 2 for q in quotes), "no thin market"
    assert any(now - q.quote_time_ms >= 45 * 60 * 1000 for q in quotes), "no stale quote"
    assert any(q.quote_time_ms == now for q in quotes)
