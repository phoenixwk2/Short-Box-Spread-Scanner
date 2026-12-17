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
- No `LICENSE` file yet. ThinkDesk is MIT; pick a license before making the repo public.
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

## Next
- Phase 3: IBKR provider (SDK research first).
