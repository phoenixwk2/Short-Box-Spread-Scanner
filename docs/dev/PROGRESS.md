# Progress

## Phase 1: Schwab backend foundation (done)
Commit: see `git log` (first commit after `c040818`).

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

## Next
- Phase 2: page-side provider switch (claude.ai connectors vs local backend) and mapping `Snapshot` to the page's data shape.
- Phase 3: IBKR provider (SDK research first).
