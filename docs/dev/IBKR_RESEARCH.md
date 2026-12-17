# IBKR research (phase 4, step 1)

Date: 2026-12-17. Sources are IBKR's own docs plus the `ib_async` repo, found by web search only; pages were not fetched
in full. Items marked **Unverified** must be confirmed before being relied on. No IBKR connection or account was touched.

## Options

| | TWS API via `ib_async` | Client Portal / Web API (REST) |
|---|---|---|
| Transport | Local socket to TWS or IB Gateway (live 7496/4001, paper 7497/4002) | HTTPS to a local gateway or IBKR-hosted OAuth |
| Read-only | "Read-Only API" setting in TWS/Gateway (on by default); also blocks order info. Strongest guarantee, enforced by the app, not by us | Read-only vs brokerage session distinction; no equivalent hard switch found |
| Chain discovery | `reqSecDefOptParams` (expiries, strikes) then qualify contracts | `/iserver/secdef/search` -> `/strikes` -> `/info`; must be called in that order or strikes return empty |
| Quotes | `reqMktData` snapshot or streaming, `reqMarketDataType` for delayed | `/iserver/marketdata/snapshot`; first call per conid returns no prices (warm-up); max 100 conids, 50 fields |
| Limits | 100 market-data lines by default (shared with TWS watchlists); request pacing = lines / 2 per second (50/s) | About 10 req/s on snapshot (third-party doc, **Unverified**); 429 with possible 10 min penalty |
| Session | User keeps TWS/Gateway logged in; daily restart/re-auth behaviour **Unverified** | Brokerage session expiry/keepalive **Unverified** |

## Recommendation

Use **`ib_async`** against a local IB Gateway or TWS with **Read-Only API enabled**.

- The Read-Only API checkbox gives defence in depth that matches the project's read-only rule: even a bug on our side
  could not place an order.
- A snapshot of an SPX window (~20 expiries x ~20 strikes x 2 rights) is a few hundred contracts. That is over the
  default 100 market-data lines if all were streamed at once, so the provider must request snapshots in batches and
  cancel each line (or use `snapshot=True`), staying under 100 concurrent lines and 50 requests/s.
- The REST API's warm-up call and ordered discovery sequence add statefulness, and its session handling is less clear.
- `ib_async` (repo `ib-api-reloaded/ib_async`, successor to `ib_insync`): Python 3.10+, built on asyncio + eventkit,
  implements the wire protocol itself so the official `ibapi` package is not needed, license BSD (2- or 3-clause:
  sources disagree; **check the LICENSE file** and record it in `NOTICE.md`). Latest version: 2.1.0 per docs index,
  not confirmed on PyPI. This project runs Python 3.13.5; **3.13 support is Unverified**.
- It is async and the backend providers are sync: run it on a dedicated thread/event loop inside the provider, or use
  its blocking helpers (`util.startLoop` is not appropriate under FastAPI).

## Data requirements (user-side, cost money)

- Real-time US option quotes need an OPRA subscription. SPX index level needs a separate CBOE index subscription
  (IBKR notes the underlying index is not bundled with the option subscription).
- API access to market data generally requires a paid subscription; "delayed" watchlist data is not an API route.
  Delayed API data (`reqMarketDataType(3)`, delayed tick types 66-76) applies only when no live subscription exists;
  whether SPX/SPXW options are served delayed via API is **Unverified**.
- The provider should surface which data type came back (live/delayed/frozen) in the snapshot timestamp/source line,
  consistent with the "show source and timestamp" rule.

## Settlement metadata

SPX (AM) vs SPXW (PM) is expected to be inferable from the option's `tradingClass` (SPX / SPXW), as with Schwab's root.
Confirm against a real `ContractDetails` once the user has a paper setup. **Unverified.**

## Plan for implementation (after approval)

1. Add pinned dependency `ib_async` (needs the owner's OK: new dependencies are always asked about first).
2. `backend/providers/ibkr/client.py`: allowlisted wrapper exposing only `index_price`, `option_params`, `option_quotes`;
   no order/account/position methods; connect with `readonly=True`; host fixed to loopback.
3. `parser.py`: pure conversion of ticker-like objects to `OptionQuote`; reject NaN/-1/crossed/stale quotes.
4. `provider.py`: batching under the line cap, rate limiter, errors that never echo text, `status()` without account data.
5. Register `SBS_PROVIDER=ibkr`; `.env.example` placeholders (host, port, client id); README; page label and
   `SOURCE_LABELS`; tests with fakes only, plus a mutation check on the allowlist.

## Open questions for the user

- OK to add `ib_async` (pinned)?
- Do you have an IBKR paper account plus OPRA and CBOE index subscriptions, and will you set up Gateway yourself for
  the first real run? Development proceeds on fakes either way.
- Python 3.13 compatibility: I will check by installing into the venv once you approve the dependency.
