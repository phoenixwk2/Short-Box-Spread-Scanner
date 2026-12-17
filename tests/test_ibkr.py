"""IBKR provider tests. Dummy data and fakes only; ib_async is never connected to anything."""
from datetime import date

import pytest

from backend.errors import NotConfigured, ProviderError
from backend.models import SnapshotRequest
from backend.providers.ibkr import client as ic
from backend.providers.ibkr.parse import dte_from, parse_chain, parse_quote
from backend.providers.ibkr.provider import IbkrProvider
from backend.ratelimit import RateLimiter

TODAY = date(2026, 12, 17)
EXP = "20270326"          # 99 days after TODAY


def row(strike, right, bid=10.0, ask=10.5, mdt=1, **kw):
    r = {"symbol": f"SPXW  {strike}{right}", "strike": strike, "right": right, "bid": bid, "ask": ask,
         "bid_size": 5, "ask_size": 7, "volume": 12, "open_interest": None, "time_ms": 1_800_000_000_000,
         "market_data_type": mdt}
    r.update(kw)
    return r


class FakeIb:
    def __init__(self, spot=7550.0, params=None, mdt=1, fail=None):
        self.calls, self.spot, self.mdt, self.fail = [], spot, mdt, fail
        self.params = params if params is not None else [
            {"trading_class": "SPXW", "expirations": [EXP, "20261218"], "strikes": [7500.0, 7525.0, 7550.0, 7551.0, 7575.0, 7600.0]},
            {"trading_class": "SPX", "expirations": [EXP], "strikes": [7500.0, 7600.0]}]

    def index_price(self):
        self.calls.append("index_price"); return self.spot

    def option_params(self):
        self.calls.append("option_params"); return self.params

    def option_quotes(self, tc, expiry, strikes):
        self.calls.append(("option_quotes", tc, expiry, tuple(strikes)))
        if self.fail:
            raise self.fail
        return [row(k, r, mdt=self.mdt) for k in strikes for r in "CP"]


def provider(fake, **kw):
    return IbkrProvider(client_factory=lambda: fake, now_ms=lambda: 1, today=lambda: TODAY, **kw)


# --- parser
def test_minus_one_and_nan_mean_no_value():
    q, crossed = parse_quote(row(7500.0, "C", bid=-1, ask=float("nan")))
    assert (q.bid, q.ask, crossed) == (None, None, False)


def test_crossed_market_is_dropped_not_guessed():
    q, crossed = parse_quote(row(7500.0, "C", bid=11.0, ask=10.0))
    assert crossed and q.bid is None and q.ask is None


def test_parse_chain_pairs_calls_and_puts_and_sets_settlement():
    ch, crossed = parse_chain([row(7500.0, "C"), row(7500.0, "P"), row(7525.0, "C"), row(1, "X")], "SPXW", EXP, 99)
    assert (ch.settle, ch.expiry, ch.dte, crossed) == ("PM", "2027-03-26", 99, 0)
    assert [s.strike for s in ch.strikes] == [1.0 * 7500, 7525.0]
    assert ch.strikes[0].call and ch.strikes[0].put and ch.strikes[1].put is None
    assert parse_chain([], "SPX", EXP, 99)[0].settle == "AM"


def test_dte_from_bad_input():
    assert dte_from("20270326", TODAY) == 99 and dte_from("garbage", TODAY) is None


# --- provider
def test_snapshot_end_to_end_filters_window_and_multiple():
    fake = FakeIb()
    snap = provider(fake).fetch_snapshot(SnapshotRequest(roots=("SPXW",), range_pts=50).validate())
    assert snap.provider == "ibkr" and snap.spot == 7550.0 and snap.warnings == []
    (ch,) = snap.chains
    assert ch.root == "SPXW" and ch.expiry == "2027-03-26"
    assert [r.strike for r in ch.strikes] == [7500.0, 7525.0, 7550.0, 7575.0, 7600.0]   # 7551 is not a multiple of 25
    # only wanted strikes were requested, and the 1-day expiry was outside the DTE window
    assert [c for c in fake.calls if isinstance(c, tuple)] == [("option_quotes", "SPXW", EXP, (7500.0, 7525.0, 7550.0, 7575.0, 7600.0))]


def test_both_roots():
    snap = provider(FakeIb()).fetch_snapshot(SnapshotRequest(roots=("SPX", "SPXW"), range_pts=100).validate())
    assert {(c.root, c.settle) for c in snap.chains} == {("SPX", "AM"), ("SPXW", "PM")}


def test_batches_stay_under_the_line_cap():
    strikes = [7000.0 + 25 * i for i in range(120)]
    fake = FakeIb(params=[{"trading_class": "SPXW", "expirations": [EXP], "strikes": strikes}])
    provider(fake).fetch_snapshot(SnapshotRequest(range_pts=1500, multiple=25).validate())
    sizes = [len(c[3]) for c in fake.calls if isinstance(c, tuple)]
    assert len(sizes) > 1 and all(2 * n <= ic.MAX_CONTRACTS_PER_CALL for n in sizes)


def test_delayed_data_is_flagged():
    snap = provider(FakeIb(mdt=3)).fetch_snapshot(SnapshotRequest().validate())
    assert any("delayed" in w for w in snap.warnings)


def test_no_matching_expiry_is_404():
    with pytest.raises(ProviderError) as e:
        provider(FakeIb()).fetch_snapshot(SnapshotRequest(dte_min=300, dte_max=310).validate())
    assert e.value.status == 404


def test_missing_index_level_errors():
    with pytest.raises(ProviderError):
        provider(FakeIb(spot=None)).fetch_snapshot(SnapshotRequest().validate())


def test_unexpected_errors_never_echo_text():
    fake = FakeIb(fail=RuntimeError("secret-account-U1234567"))
    snap = provider(fake).fetch_snapshot(SnapshotRequest().validate())
    assert snap.chains == [] and snap.warnings and "U1234567" not in " ".join(snap.warnings)
    assert "RuntimeError" in snap.warnings[0]


def test_connection_error_aborts_whole_snapshot():
    fake = FakeIb(fail=ProviderError("Cannot reach TWS", status=503))
    with pytest.raises(ProviderError) as e:
        provider(fake).fetch_snapshot(SnapshotRequest().validate())
    assert e.value.status == 503


def test_rate_limit_budget_exhausted():
    p = provider(FakeIb(), limiter=RateLimiter(max_per_min=0))
    with pytest.raises(ProviderError) as e:
        p.fetch_snapshot(SnapshotRequest().validate())
    assert e.value.status == 429


# --- client allowlist and safety
class Inner(FakeIb):
    def place_order(self, *a): raise AssertionError("must never be reachable")
    def positions(self): raise AssertionError("must never be reachable")
    def accountSummary(self): raise AssertionError("must never be reachable")


def test_allowlist_blocks_orders_accounts_and_positions():
    c = ic.ReadOnlyClient(Inner())
    assert c.index_price() == 7550.0
    for bad in ("place_order", "positions", "accountSummary", "cancelOrder", "reqAccountUpdates", "_ib", "connect"):
        with pytest.raises(PermissionError):
            getattr(c, bad)
    with pytest.raises(PermissionError):
        c.index_price = None


def test_allowlist_constant_has_only_market_data_names():
    assert ic.ALLOWED == {"index_price", "option_params", "option_quotes"}


@pytest.mark.parametrize("host", ["10.0.0.5", "example.com", "", "0.0.0.0", "192.168.1.2"])
def test_non_loopback_host_refused(host):
    with pytest.raises(NotConfigured):
        ic.check_host(host)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_hosts_ok(host):
    assert ic.check_host(host) == host


def test_gateway_only_quotes_spx_family_and_bounded_batches():
    g = ic.IbGateway("127.0.0.1", 4002, 1)
    try:
        with pytest.raises(PermissionError):
            g.option_quotes("AAPL", EXP, [100.0])
        with pytest.raises(ValueError):
            g.option_quotes("SPXW", EXP, [7000.0 + i for i in range(60)])
    finally:
        g.close()


def test_gateway_connects_readonly_with_no_account_fetch(monkeypatch):
    """Drive the real IbGateway code with a fake IB object: connect must be readonly with startup fetches off."""
    seen = {}

    class FakeIB:
        async def connectAsync(self, host, port, cid, **kw): seen.update(host=host, port=port, **kw)
        def isConnected(self): return True
        def reqMarketDataType(self, t): seen["mdt"] = t
        async def qualifyContractsAsync(self, *cs): return list(cs)
        async def reqTickersAsync(self, *cs):
            class T:
                last = 7550.0
                close = float("nan")

                def marketPrice(self):
                    return float("nan")
            return [T()]
        def disconnect(self): pass

    g = ic.IbGateway("127.0.0.1", 4002, 5, ib_factory=FakeIB)
    try:
        assert g.index_price() == 7550.0
    finally:
        g.close()
    assert seen["readonly"] is True and seen["fetchFields"].value == 0 and seen["host"] == "127.0.0.1" and seen["mdt"] == 1


def test_gateway_connect_failure_is_safe_message():
    class Boom:
        async def connectAsync(self, *a, **k): raise ConnectionRefusedError("details U9999999")
    g = ic.IbGateway("127.0.0.1", 4002, 5, ib_factory=Boom)
    try:
        with pytest.raises(ProviderError) as e:
            g.index_price()
    finally:
        g.close()
    assert e.value.status == 503 and "U9999999" not in str(e.value)


def test_registry_and_status(monkeypatch):
    from backend.providers import get_provider
    monkeypatch.setattr("backend.config._loaded", True)
    monkeypatch.setenv("IBKR_HOST", "127.0.0.1")
    assert get_provider("ibkr").name == "ibkr" and get_provider("ibkr").status()["ok"]
    monkeypatch.setenv("IBKR_HOST", "10.1.1.1")
    assert get_provider("ibkr").status()["ok"] is False
