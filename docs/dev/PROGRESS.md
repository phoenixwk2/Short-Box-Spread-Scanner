# Progress

## Phase 1: Schwab backend foundation (done)
Commit: `baf4ff1`.

Built
- `backend/models.py`: neutral `SnapshotRequest` / `Snapshot` / `ExpiryChain` / `StrikeRow` / `OptionQuote`, with bounds checks.
- `backend/providers/base.py`: read-only `QuoteProvider` protocol (`fetch_snapshot`, `status`). IBKR will implement it.
- `backend/providers/schwab/`: allowlisted client (three market-data methods), token-age guard, response parser,
  provider (rate limiter, 429 pause, no retries, no body echo).
- `backend/app.py`: FastAPI, `GET /api/health` and `GET /api/snapshot`, loopback host check, exact-origin CORS.
- `backend/auth/schwab_login.py`: sign-in helper the user runs; prints no keys or account details.
- 60 tests, all dummy data. Mutation checks: widening the allowlist and removing the 429 pause both fail tests.

Deviations from the plan
- Added `requirements.txt` / `requirements-dev.txt`, a CI `tests` job, `NOTICE.md`, `.gitignore` entries
  (`.venv/`, `data/`, `*.db`). Not run in CI yet: the job only runs on push.
- Dropped from ThinkDesk: the order client, streamer, `linked_accounts`, and the partial app-key printout.
- Token DB defaults to `~/.schwabdev/tokens.db` (same as ThinkDesk, outside the repo), so an existing sign-in is reused.

Unverified against live Schwab (no live calls allowed; check on the first run by the user)
- `option_chains(strikeCount=N)` returns N strikes above and below the money (the provider assumes this).
- SPX vs SPXW settlement is inferred from the option root (SPX = AM, SPXW = PM), not from a Schwab field.
- `quotes(["$SPX"])` carries `quote.lastPrice` for the index.
- One `option_chains` call per expiry is the request budget driver (about 20 calls for a 90-130 day window).

Open questions
- ~~No `LICENSE` file yet.~~ MIT `LICENSE` added after phase 4.
- Where should the page talk to the backend (separate port with CORS now; or serve `index.html` from the backend later)?

## Phase 2: page data-source switch (done)
Commit: `9b8241b`.

Built
- `index.html`: *Data source* selector (claude.ai connectors | local backend), backend address field (loopback only:
  `http://127.0.0.1` or `http://localhost`, anything else is refused before a request is made), `refreshLocal`,
  `refreshOneLocal`, `backendToSnap` (the pure mapping, between `<local-source>` markers), Stop aborts the fetch.
- The snapshot now carries `source` and the page shows "Source: ..." next to the SPX level and timestamp.
- Backend: `expiry` query param (one expiry, for the per-spread refresh), shared selection helpers in
  `providers/common.py`, and a synthetic `demo` provider (`python -m backend --demo`) whose boxes price at about 4.6%.
- Tests: 70 total (10 new). Checked in the browser against `--demo`: full refresh, per-spread refresh, SPX+SPXW
  (AM/PM and the `[AM]` ThinkorSwim string), non-loopback URL refused, backend-down message, claude mode unchanged.

Deviations
- No JS unit tests: there is no Node in this environment. The mapping was checked in the browser instead; it is
  isolated between `<local-source>` markers so a Node test can load it later.
- Fixed a CSS bug found on the way: `.field { display: grid }` overrode `hidden`; added a global `[hidden]` rule.
- Local-mode snapshots have no Robinhood instrument ids, so switching back to claude mode resolves them on demand.

Open questions
- Benchmarks (SOFR, T-bills) still come only from the claude.ai FRED connector. Add a backend `/api/benchmarks`
  (FRED needs its own free API key) so local mode is fully standalone?
- claude.ai artifact sandboxes probably block calls to 127.0.0.1, so local mode is meant for the page served locally.
  Unverified.

## Phase 3: benchmarks endpoint (done)
Commit: `a29690b`.

Built
- `backend/benchmarks.py`: `FredBenchmarks` (SOFR, DGS3MO, DGS6MO, DGS1 from FRED's API; fixed host and series;
  30 min cache; shared rate limiter; per-series failures become warnings) and `DemoBenchmarks` (invented rates).
- `GET /api/benchmarks?refresh=true`; `--demo` serves the demo rates, so no key or network is needed there.
- Page: in local mode the benchmarks table, SOFR comparison and Refresh benchmarks button use the backend. The rate
  source is shown ("from FRED" / "Demo (synthetic data)"). Cached demo rates are never reused as if real.
- Tests: 84 total (14 new). Mutation check: echoing the exception text (which can hold the key) fails 2 tests.

Fixed
- `RateLimiter` with a budget of 0 raised IndexError (found by the new tests); it now refuses every request.
- Local project rules: the Windows "stop by port" command did not work in PowerShell 5.1 (`Stop-Process` needs `-Id`);
  replaced with a working one.

Deviations
- `requests` is now a direct dependency (pinned in requirements.txt; it was already installed through schwabdev).
- FRED's key travels as a query parameter (its only option), so errors never echo URLs or exception text.

Follow-up (same phase): independent benchmark source
- New *Benchmark source* setting: same as data source (default) | FRED MCP | FRED API via backend, so any data
  source can pair with either feed. The backend address field shows whenever either one needs the backend.
- Fixed a race found while testing: changing source during an in-flight benchmark load left the old load in charge
  (`bmGen` now discards superseded loads). Checked six combinations in the browser, including a fast switch and a
  triple flip-flop. The MCP branches were exercised with a fake connector, not live claude.ai.

Unverified (no live FRED call was made by the assistant)
- FRED response shape (`observations[].date/value`, `.` for missing) is from FRED's documentation, not a live check.

## Phase 4: IBKR provider (code done, never run against IBKR)
Commits: `8625bfb` (research note, [IBKR_RESEARCH.md](IBKR_RESEARCH.md)), then `fb947b9`.

Built
- `backend/providers/ibkr/`: `client.py` (allowlist of `index_price`, `option_params`, `option_quotes`; connects with
  `readonly=True` and startup fetches off, so positions/orders/account updates are never requested; loopback host only;
  private asyncio loop thread), `parse.py` (pure; -1/NaN to None, crossed quotes dropped), `provider.py` (batches of
  at most 45 strikes = 90 contracts under IBKR's 100-line default, rate limiter, no text echo, delayed-data warning).
- `SBS_PROVIDER=ibkr`, `IBKR_HOST/PORT/CLIENT_ID` (default port 4002 = Gateway paper), README, NOTICE, page label.
- `common.select_strikes` added so only wanted strikes are requested.
- Dependency: `ib_async==3.1.0` (BSD-2-Clause), approved by the owner; imports and runs on Python 3.13.5.
- Tests: 111 total (27 new), fakes only. Mutation checks: adding `positions` to the allowlist, and dropping
  `readonly=True` / the startup-fetch switch-off, both fail tests.

Deviations
- Open interest is None: it needs a streaming generic tick, and snapshots reject generic ticks.
- Found while reading ib_async: `connect` fetches positions, orders and account updates by default; disabled here.

Unverified (no connection to TWS/Gateway was ever made)
- Whether `reqSecDefOptParams("SPX", "", "IND", conId)` returns both SPX and SPXW trading classes, and the
  `tradingClass` to settlement (AM/PM) mapping.
- Option contract qualification with `exchange="SMART"`, `tradingClass`, multiplier "100", and the snapshot flow
  (`reqTickersAsync`) for ~45 strikes x 2 at a time, including timing against the 25 s call timeout.
- Whether delayed data is served for SPX/SPXW through the API without subscriptions.
- `marketDataType` on snapshot tickers, and `Ticker.time` timezone (assumed to be tz-aware).
- Gateway's daily re-login behaviour: the provider reconnects when `isConnected()` is false but this is untested.

Open questions
- Does the owner have an IBKR paper account with OPRA and CBOE index data for a first real run?

## Phase 6: release hygiene (done, except the optional backend-served page)
- `LICENSE` (MIT) added, README license section updated.
- CI reworked (`.github/workflows/ci.yml`): critical tier on every push, extended tier (Python 3.11/3.12, Windows 3.13,
  `pip check`, full-history privacy scan) on PRs, main and weekly. First GitHub run (2026-12-17, after the repo
  went public): all five jobs passed.
- New `tests/test_readonly_boundary.py` (static scan of `backend/` for order/account/position names; mutation-checked).
  113 tests.
- Python 3.11 and 3.12 compatibility confirmed by the CI matrix (the minimum is 3.11 per package metadata).
- README: quick starts for demo, Schwab and IBKR; layout and secrets sections updated. SECURITY.md rewritten for
  the local backend (loopback bind, GET only, allowlists, token handling, known limits).
- README rebuilt: banner with demo screenshots (`docs/images/`, reviewed in `.privacy-reviewed`), explicit
  "your private data stays on your machine" section (the page makes no third-party requests), step-by-step setup for
  demo, Schwab, IBKR and claude.ai, settings table. Screenshots were captured with headless Chrome against `--demo`.
- Font self-hosted: IBM Plex Sans (OFL 1.1), latin subset, variable weight, base64-embedded in `index.html` so the page
  stays a single file and works as a claude.ai artifact. Verified in headless Chrome: font status `loaded`, the only
  resource requested is the local favicon. Source file and licence kept in `assets/fonts/`.
- Repo made public. On GitHub: secret scanning, push protection, private vulnerability reporting, Dependabot alerts
  and security updates enabled. Not enabled: non-provider patterns, validity checks, branch protection, description
  and topics. Old failed CI runs from before the rework were deleted.
- Remaining: optional backend-served page; weekly CI schedule not yet observed.

## Live-connection status (read this before trusting any live data)
Nothing below has been tested against the real service. Only the `demo` source has run end to end.

| Path | Tested with | Not yet tested |
|---|---|---|
| Schwab quotes and chains | fakes and invented payloads | any real call; `strikeCount` meaning, `$SPX` field, AM/PM from option root |
| IBKR via TWS/Gateway | fakes (including a fake `IB` object for connect and read-only flags) | any real connection; option parameters, contract qualification, snapshots at ~90 contracts, delayed data, reconnect |
| FRED API through the backend | mocked HTTP | any real call; response shape is from documentation |
| FRED MCP and Robinhood in claude.ai | a fake connector | the real connectors, and whether the artifact sandbox blocks `127.0.0.1` |

Closing this table is Phase 5 in [ROADMAP.md](../../ROADMAP.md) and needs the owner (accounts, subscriptions).

## Next
- Owner-run first connection to paper Gateway; fix what the unverified list gets wrong.
