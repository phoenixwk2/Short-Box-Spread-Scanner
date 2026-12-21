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

Unverified against live Schwab (no live calls by the assistant; the owner's first run on 2026-12-19 pulled data, details not recorded, so treat these as still open)
- `option_chains(strikeCount=N)`: per side or in total is unconfirmed. An owner test on 2026-12-21 (a wider range found more pairs) points to total; since `d2a2a8e` the provider asks for twice the per-side number, which covers both, and warns when strikes fall short.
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

Unverified by the assistant (no live FRED call was made by it; the owner's first live run on 2026-12-19 connected and updated, so the response shape worked, but values were not compared)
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
Schwab and the FRED API have been run live by the owner (2026-12-19 and 2026-12-21). Nothing else below has been tested against the
real service; apart from those two only the `demo` source has run end to end.

| Path | Tested with | Not yet tested |
|---|---|---|
| Schwab quotes and chains | fakes and invented payloads, **then a live pull by the owner on 2026-12-19 (market closed) that returned 10 pairs with rates that looked right** | 2026-12-21, market open: level, request budget and first-ranked result checked. Still to confirm: whether `strikeCount` is per side or total (both covered), AM/PM from option root, a comparison across many pairs, Stale clearing, the 7-day token renewal |
| IBKR via TWS/Gateway | fakes (including a fake `IB` object for connect and read-only flags) | any real connection; option parameters, contract qualification, snapshots at ~90 contracts, delayed data, reconnect |
| FRED API through the backend | mocked HTTP, **then a live run by the owner on 2026-12-19: connected and updated** | comparison of values and dates against fred.stlouisfed.org (not recorded) |
| FRED MCP and Robinhood in claude.ai | a fake connector | the real connectors, and whether the artifact sandbox blocks `127.0.0.1` |

Closing this table is Phase 5 in [ROADMAP.md](../../ROADMAP.md) and needs the owner (accounts, subscriptions).

Owner-run results log (no account data, tokens or real responses here)
- 2026-12-19, Schwab: ran the backend with Schwab as the provider and scanned. 10 pairs came back and the rates looked
  accurate to the owner (a judgement from experience, not a recorded cross-check). Quotes were marked Wide and Stale
  because the market was closed (a Saturday): the Phase 7 data-trust flags behaved as designed on real quotes. No fixes
  were needed as far as reported.
- 2026-12-19, FRED API through the backend: connected and updated successfully. Values not recorded or compared.
- 2026-12-21, Schwab and FRED, market open, compared with the Robinhood connector version of the scanner:
  - "SOFR used" read 0.00%: a saved override of 0. Fixed (override starts blank; the card names its source).
  - Schwab showed far fewer pairs; widening "Strikes within" brought them back. Fixed (more strikes requested, warning
    when they fall short).
  - Then 0 pairs: "Strikes within" was 25 with a 125 width. A setting, not a data fault; the page now raises it.
  - With matching settings the first-ranked result matched exactly, and the owner confirmed the range fix works.

## Phase 7: backend-served page and scanner quality (done)
Commits: `0d63fce` (served page, budget fields), then the data-trust / costs / CSV / auto-refresh commit.

Built
- `python -m backend` now serves the page at `/` and `/index.html` (that one file only; every other path 404s), with a
  Content-Security-Policy that allows connections only to `127.0.0.1` / `localhost`, `no-store`, `nosniff`. The page
  detects the served-by-backend marker and starts on the local source with its own origin as the backend address.
- Snapshots report `requests` (used by that snapshot) and `limit_per_min`; errors carry `retry_after` in the body too
  (browsers hide `Retry-After` from other origins).
- Page: Thin / Wide / Stale / Below SOFR flags (pure `tradeFlags`, between `trust-flags` markers), per-leg quote time
  carried from the backend, "Costs per box" setting applied to every rate, Export CSV (all pairs, formula-safe cells),
  429 back-off, stop after 3 failed auto-refreshes, budget note.
- Demo provider now includes a few wide, thin and stale quotes so the flags are visible; mids are unchanged, so the
  built-in 4.6% financing rate still holds. README screenshots recaptured (reviewed in `.privacy-reviewed`).
- Tests: 123 total (10 new: page serving and headers, no other file served, request counts, Retry-After, demo variety).

Verification of the page logic (no JS test framework here, so not repeatable in CI)
- Headless Chrome against `--demo`: flags render, `tradeFlags` rule table, fee maths equals `rate(W, credit - fee/100)`,
  CSV row count equals all pairs and cell escaping, 429 pause, auto-off after 3 failures but not after manual failures,
  no console errors with the CSP. The script lived in the scratchpad and is not committed.

Deviations / decisions
- Flag thresholds are judgement calls (5 lots, 1.5 rate points natural vs mid, 15 minutes, 0.25 points below SOFR);
  they are constants in `FLAG_RULES` and need tuning against real data (Phase 5).
- No built-in fee tables: costs are a user input.

Page tests (added after the owner approved Node; Node 26 was already installed, so nothing new was installed)
- `tests/js/page.test.mjs` + `tests/js/load-page.mjs`: loads the real inline script of `index.html` into a `vm` context with a
  permissive fake DOM, fake clock (Mon 4 Jan 2027), no network, and hand-run timers. Built-in `node:test`; no npm
  packages, no `package.json`. 22 tests: rate maths, loopback-only backend address (including userinfo tricks that put a local
  host name before an at-sign), backend-to-page mapping, row building and the order string, slippage, costs, size and SOFR-band filters,
  flag thresholds, CSV escaping, render output, 429 pause, auto-refresh timer, 3-failure stop, budget note, no
  third-party URLs.
- Mutation checks, each failing a test: loopback check removed, thin flag removed, costs ignored, CSV formula guard
  removed, back-off ignored, 3-failure stop removed. (The back-off one was first NOT caught; added the timer test.)
- CI: `actions/setup-node` v7.2.0 (SHA-pinned) plus `node --test` in the critical job and the extended matrix.
  Written for Node 22 but only run locally on Node 26: the first CI run is the real check.

Open
- None for Phase 7 beyond tuning the flag thresholds on real data (Phase 5).

## SOFR source on the spread card (done)
Commit: `47a9d4f`.

- "SOFR used" on each card now says where the number came from: "your override", or the source and rate date.
  Cause of the report: a saved override of 0 takes priority over FRED, which only the benchmarks panel said.
- Tests: 23 page tests and 258 Python tests pass; checked in the browser with invented data.

Open
- None. The override now starts blank on every page load (commit `8918121`, 24 page tests); a typed 0 still counts during that visit.

## Strike range follows the spread width (done)
Commit: `b0ffafe`.

Decision (owner agreed, 2026-12-21)
- On refresh, if "Strikes within" is below the largest spread width, it is raised to that width, saved, and the status
  line says so. Skipped when Specific strikes are set.
- The strict minimum is half the width; the full width was chosen so that several pairs have room.

To reverse to a blocking error instead
- In `index.html`, `fitRange()`: keep the early return, replace the lines after it with
  `throw new Error("Strikes within (" + had + ") is below your spread width (" + need + ").");`
  Both refresh paths call it inside their `try`, so the message shows in the status line.
- Update the README filter line and the "Strikes within is raised" test in `tests/js/page.test.mjs`.
  Reverting the commit above removes the feature altogether (no error either).

## Next
- Owner-run first connection to paper Gateway; fix what the unverified list gets wrong.
- Retake the README screenshots when convenient: they predate the source label next to "SOFR used".
