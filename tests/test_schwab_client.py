import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from backend.errors import AuthExpired, NotConfigured
from backend.providers.schwab import client as sc


class Inner:
    def quotes(self, **k): return "q"
    def option_chains(self, *a, **k): return "c"
    def option_expiration_chain(self, *a): return "e"
    def place_order(self, *a): raise AssertionError("must never be reachable")
    def account_details(self, *a): raise AssertionError("must never be reachable")
    def linked_accounts(self): raise AssertionError("must never be reachable")


def make_db(path, issued: datetime | None):
    con = sqlite3.connect(path)
    con.execute("create table schwabdev (refresh_token_issued text)")
    con.execute("insert into schwabdev values (?)", (issued.isoformat() if issued else None,))
    con.commit(); con.close()


@pytest.fixture(autouse=True)
def fresh_cache():
    sc._issued.clear()
    yield
    sc._issued.clear()


def test_allowlist_blocks_everything_but_market_data():
    c = sc.ReadOnlyClient(Inner())
    assert c.quotes() == "q" and c.option_chains("x") == "c" and c.option_expiration_chain("x") == "e"
    for bad in ("place_order", "account_details", "linked_accounts", "preview_order", "cancel_order",
                "replace_order", "transactions", "streamer", "tokens"):
        with pytest.raises(PermissionError):
            getattr(c, bad)


def test_client_is_immutable():
    with pytest.raises(PermissionError):
        sc.ReadOnlyClient(Inner()).quotes = None


def test_allowlist_constant_has_no_trading_or_account_names():
    assert sc.ALLOWED == {"quotes", "option_chains", "option_expiration_chain"}


def test_margin_refuses_before_calling():
    c = sc.ReadOnlyClient(Inner(), margin=lambda: False)
    with pytest.raises(AuthExpired):
        c.quotes()


def test_token_age_reads_only_the_timestamp(tmp_path):
    db = tmp_path / "t.db"
    make_db(db, datetime.now(timezone.utc) - timedelta(days=2))
    assert sc.refresh_token_age_days(db) == pytest.approx(2.0, abs=0.01)
    assert sc.auth_hours_left(db) == pytest.approx(5 * 24, abs=0.5)


def test_missing_token_file_is_not_created(tmp_path):
    db = tmp_path / "none.db"
    assert sc.refresh_token_age_days(db) is None
    assert not db.exists()


def test_login_ok_threshold(tmp_path, monkeypatch):
    db = tmp_path / "t.db"
    monkeypatch.setenv("SCHWAB_TOKENS_DB", str(db))
    monkeypatch.setattr("backend.config._loaded", True)
    make_db(db, datetime.now(timezone.utc) - timedelta(days=6, hours=23))   # 1 h left
    assert sc.login_ok() is False
    sc._issued.clear()
    make_db_path = tmp_path / "t2.db"
    make_db(make_db_path, datetime.now(timezone.utc) - timedelta(days=1))
    monkeypatch.setenv("SCHWAB_TOKENS_DB", str(make_db_path))
    assert sc.login_ok() is True


def test_make_client_needs_login_then_keys(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.config._loaded", True)
    monkeypatch.setenv("SCHWAB_TOKENS_DB", str(tmp_path / "none.db"))
    with pytest.raises(AuthExpired):
        sc.make_client()
    db = tmp_path / "t.db"
    make_db(db, datetime.now(timezone.utc))
    monkeypatch.setenv("SCHWAB_TOKENS_DB", str(db))
    monkeypatch.delenv("SCHWAB_APP_KEY", raising=False)
    monkeypatch.delenv("SCHWAB_APP_SECRET", raising=False)
    with pytest.raises(NotConfigured):
        sc.make_client()


def test_make_client_wraps_schwabdev_without_network(tmp_path, monkeypatch):
    import schwabdev
    seen = {}

    class FakeInner(Inner):
        def __init__(self, **kw):
            seen.update(kw)
            import requests
            self._session = requests.Session()

    monkeypatch.setattr(schwabdev, "Client", FakeInner)
    monkeypatch.setattr("backend.config._loaded", True)
    db = tmp_path / "t.db"
    make_db(db, datetime.now(timezone.utc))
    monkeypatch.setenv("SCHWAB_TOKENS_DB", str(db))
    monkeypatch.setenv("SCHWAB_APP_KEY", "dummy-key")
    monkeypatch.setenv("SCHWAB_APP_SECRET", "dummy-secret")
    c = sc.make_client()
    assert seen["open_browser_for_auth"] is False
    with pytest.raises(AuthExpired):
        seen["call_on_auth"]()
    assert c.quotes() == "q"
    with pytest.raises(PermissionError):
        c.place_order
