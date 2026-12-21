import pytest

from backend.errors import AuthExpired, ProviderError
from backend.models import SnapshotRequest
from backend.providers.schwab.provider import SchwabProvider
from backend.ratelimit import RateLimiter
from helpers import FakeResponse, FakeSchwab, chain_body


def provider(fake, **kw):
    return SchwabProvider(client_factory=lambda: fake, limiter=kw.pop("limiter", None), now_ms=lambda: 1234)


def req(**kw):
    base = dict(roots=("SPXW",), dte_min=90, dte_max=130, range_pts=150, multiple=25)
    base.update(kw)
    return SnapshotRequest(**base)


def test_snapshot_happy_path_and_calls_are_read_only():
    fake = FakeSchwab()
    snap = provider(fake).fetch_snapshot(req())
    assert snap.provider == "schwab" and snap.spot == 7550.0 and snap.fetched_at_ms == 1234
    assert [(c.root, c.settle, c.expiry, c.dte) for c in snap.chains] == [("SPXW", "PM", "2027-03-19", 100)]
    assert [r.strike for r in snap.chains[0].strikes] == [7500.0, 7525.0, 7550.0, 7575.0, 7600.0]
    assert snap.newest_quote_ms() == 1_800_000_000_000
    assert {name for name, _ in fake.calls} <= {"quotes", "option_expiration_chain", "option_chains"}
    chain_call = [kw for n, kw in fake.calls if n == "option_chains"][0]
    assert chain_call["symbol"] == "$SPX" and chain_call["fromDate"] == chain_call["toDate"] == "2027-03-19"
    assert chain_call["strikeCount"] == 62          # 2 * (ceil(150/5)+1)


def test_strike_range_and_multiple_filter():
    snap = provider(FakeSchwab()).fetch_snapshot(req(range_pts=30, multiple=50))
    ks = [r.strike for r in snap.chains[0].strikes]
    assert ks == [7550.0]      # +-30 of 7550 keeps 7525/7550/7575; only 7550 is a multiple of 50


def test_specific_strikes_replace_range():
    snap = provider(FakeSchwab()).fetch_snapshot(req(strikes=(7500.0, 7600.0), range_pts=1))
    assert [r.strike for r in snap.chains[0].strikes] == [7500.0, 7600.0]


def test_dte_window_excludes_and_errors_when_empty():
    fake = FakeSchwab(exps=(("2027-03-19", 100), ("2027-06-18", 190)))
    snap = provider(fake).fetch_snapshot(req())
    assert [c.expiry for c in snap.chains] == ["2027-03-19"]
    with pytest.raises(ProviderError) as e:
        provider(fake).fetch_snapshot(req(dte_min=300, dte_max=400))
    assert e.value.status == 404


def test_both_roots_split_into_am_and_pm():
    fake = FakeSchwab(chains={"2027-03-19": chain_body(roots=("SPX", "SPXW"))})
    snap = provider(fake).fetch_snapshot(req(roots=("SPX", "SPXW")))
    assert sorted((c.root, c.settle) for c in snap.chains) == [("SPX", "AM"), ("SPXW", "PM")]


def test_rows_missing_a_side_are_dropped():
    body = chain_body()
    del body["putExpDateMap"]["2027-03-19:100"]["7525.0"]
    snap = provider(FakeSchwab(chains={"2027-03-19": body})).fetch_snapshot(req())
    assert 7525.0 not in [r.strike for r in snap.chains[0].strikes]


def test_http_errors_map_without_leaking_bodies():
    class Bad(FakeSchwab):
        def quotes(self, **kw):
            return FakeResponse({"secret": "token=abc"}, 500)
    with pytest.raises(ProviderError) as e:
        provider(Bad()).fetch_snapshot(req())
    assert e.value.status == 502 and "token" not in str(e.value) and "500" in str(e.value)


def test_401_is_auth_expired():
    with pytest.raises(AuthExpired):
        provider(FakeSchwab(status=401)).fetch_snapshot(req())


def test_429_pauses_everything():
    class Limited(FakeSchwab):
        def quotes(self, **kw):
            self.calls.append(("quotes", kw))
            return FakeResponse({}, 429, {"Retry-After": "30"})
    fake = Limited()
    rl = RateLimiter(60, clock=lambda: 0.0)
    p = provider(fake, limiter=rl)
    with pytest.raises(ProviderError) as e:
        p.fetch_snapshot(req())
    assert e.value.status == 429 and e.value.retry_after == 30
    with pytest.raises(ProviderError) as e2:        # refused locally: nothing more is sent to the broker
        p.fetch_snapshot(req())
    assert e2.value.status == 429 and len(fake.calls) == 1


def test_budget_exhaustion_is_local():
    rl = RateLimiter(max_per_min=2, clock=lambda: 0.0)
    with pytest.raises(ProviderError) as e:
        provider(FakeSchwab(), limiter=rl).fetch_snapshot(req())
    assert e.value.status == 429 and e.value.retry_after


def test_one_bad_expiry_is_a_warning_not_a_failure():
    class Flaky(FakeSchwab):
        def option_chains(self, symbol, **kw):
            if kw["fromDate"] == "2027-04-16":
                return FakeResponse({}, 500)
            return super().option_chains(symbol, **kw)
    snap = provider(Flaky(exps=(("2027-03-19", 100), ("2027-04-16", 128)))).fetch_snapshot(req())
    assert [c.expiry for c in snap.chains] == ["2027-03-19"]
    assert snap.warnings and "2027-04-16" in snap.warnings[0]


def test_network_exception_never_echoes_text():
    class Boom(FakeSchwab):
        def quotes(self, **kw):
            raise ConnectionError("https://api.example/?access_token=SECRETVALUE1234567890")
    with pytest.raises(ProviderError) as e:
        provider(Boom()).fetch_snapshot(req())
    assert "SECRET" not in str(e.value) and "ConnectionError" in str(e.value)


def test_status_reports_login(monkeypatch):
    from backend.providers.schwab import client as sc
    p = provider(FakeSchwab())
    monkeypatch.setattr(sc, "auth_hours_left", lambda db=None: None)
    assert p.status()["ok"] is False
    monkeypatch.setattr(sc, "auth_hours_left", lambda db=None: 1.0)
    assert p.status()["ok"] is False
    monkeypatch.setattr(sc, "auth_hours_left", lambda db=None: 100.0)
    s = p.status()
    assert s["ok"] is True and s["login_hours_left"] == 100.0


def test_range_is_covered_even_if_strike_count_is_the_total():
    """Schwab may mean strikeCount as strikes in total, not per side. Either way the window must be filled."""
    listed = [float(k) for k in range(7000, 8105, 5)]

    class TotalCount(FakeSchwab):
        def option_chains(self, symbol, **kw):
            near = sorted(listed, key=lambda k: abs(k - 7550.0))[:kw["strikeCount"]]
            return FakeResponse(chain_body(strikes=tuple(sorted(near))))

    snap = provider(TotalCount()).fetch_snapshot(req())
    assert [r.strike for r in snap.chains[0].strikes] == [float(k) for k in range(7400, 7701, 25)]
    assert snap.warnings == []


def test_warns_when_returned_strikes_do_not_cover_the_range():
    snap = provider(FakeSchwab()).fetch_snapshot(req())       # the fake lists only 7500 to 7600
    assert len(snap.warnings) == 1
    assert "2027-03-19" in snap.warnings[0] and "7500 to 7600" in snap.warnings[0]
    assert provider(FakeSchwab()).fetch_snapshot(req(range_pts=50)).warnings == []
