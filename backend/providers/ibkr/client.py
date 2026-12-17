"""Read-only IBKR client built on ib_async (https://github.com/ib-api-reloaded/ib_async, BSD-2-Clause).

Talks to a TWS or IB Gateway running on this machine. Only three market-data methods can be called:
`index_price`, `option_params`, `option_quotes`. Orders, accounts, positions and everything else are refused.
Never widen the allowlist.

Defence in depth, all on:
  * connect(readonly=True): ib_async refuses order requests on its side;
  * the user keeps "Read-Only API" ticked in TWS/Gateway (API -> Settings), which blocks orders on IBKR's side;
  * startup fetches (positions, open orders, account updates, executions) are turned off, so no account data is
    even requested;
  * the host must be loopback.

ib_async is asyncio based. The backend is synchronous, so a private event loop runs on its own thread and each
public method waits for its coroutine with a timeout."""
from __future__ import annotations

import asyncio
import ipaddress
import threading
from concurrent.futures import TimeoutError as FutureTimeout

from ... import config
from ...errors import NotConfigured, ProviderError

ALLOWED = frozenset({"index_price", "option_params", "option_quotes"})
ROOTS = ("SPX", "SPXW")
CONNECT_TIMEOUT_S = 6.0
CALL_TIMEOUT_S = 25.0
MAX_CONTRACTS_PER_CALL = 90          # IBKR gives 100 market-data lines by default, shared with TWS itself


class ReadOnlyClient:
    """Exposes only the allowlisted methods of the inner gateway object."""

    def __init__(self, inner, allowed: frozenset[str] = ALLOWED):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "_allowed", allowed)

    def __getattr__(self, name):
        if name not in self._allowed:
            raise PermissionError(f"{name} is not allowed on this read-only client")
        return getattr(self._inner, name)

    def __setattr__(self, name, value):
        raise PermissionError("ReadOnlyClient is immutable")


def check_host(host: str) -> str:
    """Loopback only: the API socket must never be reached over a network."""
    h = (host or "").strip()
    try:
        ok = h == "localhost" or ipaddress.ip_address(h).is_loopback
    except ValueError:
        ok = False
    if not ok:
        raise NotConfigured("IBKR_HOST must be 127.0.0.1 or localhost (TWS / IB Gateway on this machine).")
    return h


class IbGateway:
    """The only code that touches ib_async. Returns plain dicts and lists; no ib_async objects leak out."""

    def __init__(self, host: str, port: int, client_id: int, ib_factory=None):
        self._host, self._port, self._client_id = check_host(host), port, client_id
        self._ib_factory = ib_factory
        self._ib = None
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="ibkr-loop", daemon=True)
        self._thread.start()
        self._lock = threading.Lock()

    # --- plumbing
    def _run(self, coro, timeout: float = CALL_TIMEOUT_S):
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        try:
            return fut.result(timeout)
        except FutureTimeout:
            fut.cancel()
            raise ProviderError("IBKR did not answer in time.", status=504) from None

    async def _connected(self):
        if self._ib is not None and self._ib.isConnected():
            return self._ib
        from ib_async import IB, StartupFetch
        ib = (self._ib_factory or IB)()
        try:
            await ib.connectAsync(self._host, self._port, self._client_id, timeout=CONNECT_TIMEOUT_S,
                                  readonly=True, fetchFields=StartupFetch(0))
        except Exception as e:                                   # never echo the text
            raise ProviderError(f"Cannot reach TWS / IB Gateway on port {self._port} ({type(e).__name__}). "
                                "Is it running and logged in, with API sockets enabled?", status=503) from None
        ib.reqMarketDataType(1)       # live if subscribed; IBKR falls back to what the account is entitled to
        self._ib = ib
        return ib

    # --- allowlisted methods
    def index_price(self) -> float | None:
        return self._run(self._index_price())

    async def _index_price(self):
        from ib_async import Index
        ib = await self._connected()
        c = Index("SPX", "CBOE", "USD")
        if not await ib.qualifyContractsAsync(c):
            return None
        (t,) = await ib.reqTickersAsync(c)
        for v in (t.last, t.marketPrice(), t.close):
            if v == v and v and v > 0:
                return float(v)
        return None

    def option_params(self) -> list[dict]:
        return self._run(self._option_params())

    async def _option_params(self):
        from ib_async import Index
        ib = await self._connected()
        c = Index("SPX", "CBOE", "USD")
        q = await ib.qualifyContractsAsync(c)
        if not q:
            return []
        chains = await ib.reqSecDefOptParamsAsync("SPX", "", "IND", c.conId)
        return [{"trading_class": ch.tradingClass, "expirations": sorted(ch.expirations),
                 "strikes": sorted(ch.strikes)} for ch in chains if ch.tradingClass in ROOTS]

    def option_quotes(self, trading_class: str, expiry: str, strikes: list[float]) -> list[dict]:
        """Calls and puts for one expiry (YYYYMMDD) at the given strikes, as snapshot rows."""
        if trading_class not in ROOTS:
            raise PermissionError("only SPX and SPXW options can be requested")
        if 2 * len(strikes) > MAX_CONTRACTS_PER_CALL:
            raise ValueError("too many contracts for one request")
        return self._run(self._option_quotes(trading_class, expiry, list(strikes)))

    async def _option_quotes(self, trading_class, expiry, strikes):
        from ib_async import Option
        ib = await self._connected()
        contracts = [Option("SPX", expiry, k, r, "SMART", "100", "USD", tradingClass=trading_class)
                     for k in strikes for r in ("C", "P")]
        qualified = [c for c in await ib.qualifyContractsAsync(*contracts) if c is not None]
        tickers = await ib.reqTickersAsync(*qualified)
        out = []
        for c, t in zip(qualified, tickers):
            ts = getattr(t, "time", None)
            out.append({
                "symbol": c.localSymbol, "strike": c.strike, "right": c.right,
                "bid": t.bid, "ask": t.ask, "bid_size": t.bidSize, "ask_size": t.askSize,
                "volume": t.volume, "open_interest": None,       # open interest needs a streaming generic tick
                "time_ms": int(ts.timestamp() * 1000) if ts else None,
                "market_data_type": t.marketDataType})
        return out

    def close(self) -> None:
        if self._ib is not None:
            self._loop.call_soon_threadsafe(self._ib.disconnect)
        self._loop.call_soon_threadsafe(self._loop.stop)


def make_client() -> ReadOnlyClient:
    host = check_host(config.ibkr_host())
    return ReadOnlyClient(IbGateway(host, config.ibkr_port(), config.ibkr_client_id()))
