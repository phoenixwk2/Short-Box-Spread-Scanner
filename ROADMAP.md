# Roadmap

Where the project stands, what comes next, how each step gets tested, and the rules every step follows.
Status detail and commit hashes live in [docs/dev/PROGRESS.md](docs/dev/PROGRESS.md); this file is the plan.

## Where we are
- Page (`index.html`): scanner with two data sources, claude.ai connectors or the local backend, and a separate
  benchmark source (FRED MCP or FRED API through the backend).
- Backend (`python -m backend`, 127.0.0.1 only): providers `schwab`, `ibkr`, `demo`; `/api/health`, `/api/snapshot`,
  `/api/benchmarks`.
- 123 Python tests and 22 page (Node) tests, dummy data only. CI is green on GitHub (all five jobs, first run 2026-12-17).
- Repo is public (MIT). Secret scanning, push protection, private vulnerability reporting, Dependabot alerts and
  security updates are on.
- **Schwab and the FRED API have been run live (owner, 2026-12-19, market closed).** Schwab returned 10 pairs whose
  rates looked right to the owner; quotes were flagged Wide and Stale because the market was closed. FRED benchmarks
  loaded and updated. These are hand checks: the Schwab-specific items in Phase 5 (below) are still open.
- **IBKR and the claude.ai connector paths are still untested against the real services.** They were only exercised
  with fakes. Everything marked "unverified" in PROGRESS.md for those is an assumption from documentation. Phase 5
  below is where that gets settled; until then treat those data paths as experimental.

## Ground rules for every phase
Read-only forever: no order, account, position or transfer code. Tests use fakes; nothing runs against a live
account. No account data in files, logs, commits or screenshots. Ask before adding a dependency. One commit per
phase, never pushed by the assistant; run `scripts/privacy_guard.py --staged` first; update PROGRESS.md.

## Phase 5: first real connections (owner-run)
Goal: turn the "unverified" list into facts. Needs the owner, because it touches real accounts or paper accounts.
Nothing here is automated by the assistant.

1. **IBKR paper** (step-by-step: [docs/dev/IBKR_PAPER_CHECKLIST.md](docs/dev/IBKR_PAPER_CHECKLIST.md)): Gateway on paper (port 4002) with OPRA and CBOE index data, Read-Only API ticked.
   Run `python -m backend`, call `/api/health` then `/api/snapshot?...` for one expiry. Report: errors, row counts,
   data-type warning, timing. Then verify the IBKR items in PROGRESS.md (SPX plus SPXW parameters, settlement
   mapping, ~90-contract snapshots, delayed data, reconnect after Gateway's daily re-login).
2. **Schwab**: first live pull succeeded (owner, 2026-12-19, market closed: 10 pairs, rates looked right, Wide and
   Stale flags shown). Still to verify, ideally with the market open: `strikeCount` semantics, the `$SPX` level,
   SPX/SPXW inferred settlement, the request budget the page reports, a side-by-side rate check against another
   source, that Wide and Stale clear when quotes are live, and a token expiry and re-login cycle (7-day token).
3. **FRED**: first live run succeeded (owner, 2026-12-19: connected and updated). Still to do: compare the values
   with fred.stlouisfed.org and note the observation dates shown.
4. **claude.ai artifact**: confirm whether the sandbox blocks `127.0.0.1` (decides whether local mode is for
   locally served pages only), and exercise the FRED MCP path live.
5. Cross-check: for the same expiry and strikes, compare Schwab, IBKR and Robinhood quotes side by side.

Fixes found here become small commits with a regression test each, using a **sanitised or synthesised** fixture
(never a pasted broker response).

Exit: every item in PROGRESS.md's unverified lists is either confirmed or corrected.

## Phase 6: release hygiene (needed before the repo goes public)
- ~~Choose and add a `LICENSE`~~ Done: MIT (compatible with Schwabdev MIT and ib_async BSD-2).
- README pass: ~~quick start per provider~~ done. Screenshots (demo data), the
  privacy summary and a self-hosted font (no third-party requests from the page) are in.
- ~~CI~~ Done: critical tier (every push) and extended tier (PRs, main, weekly), see below. First GitHub run was green
  on all five jobs, including Python 3.11 and 3.12 and Windows. The weekly schedule has not fired yet.
- Optional GitHub settings still off: secret-scanning non-provider patterns and validity checks (did not enable via
  the API; try the web settings), branch protection on `main`, repo description and topics.
- ~~`SECURITY.md` review for the local API threat model~~ done.
- ~~Serve `index.html` from the backend~~ Done: `python -m backend` serves the page at `/` (one file, with a CSP that
  confines it to this machine).

## Phase 7: scanner quality (done)
- ~~**Data trust**~~ Done: per-pair flags Thin, Wide, Stale and Below SOFR, each with an explanation on the card.
  Crossed markets are already dropped by the providers and one-sided quotes by the page. Staleness uses per-leg quote
  times, which only the local backend supplies (the claude.ai path has no times, so no Stale flag there).
- ~~**Cost realism**~~ Partly done: a "Costs per box" setting puts every rate after your commissions and fees. Not done:
  a built-in fee table per broker (deliberately left out, since fees change and differ per account), and a more
  prominent early-exercise note (SPX is European-style, which is why these are used).
- ~~**Page tests**~~ Done: `tests/js/page.test.mjs` runs the page's own inline script in a Node `vm` with a fake DOM
  (built-in `node:test`, no packages): rate maths, loopback-only backend address, backend mapping, row building, costs,
  flags, CSV, render, 429 back-off and the auto-refresh timer. Mutation-checked.
- ~~**Export**~~ Done: Export CSV of all matching pairs; order strings stay copy-only text.
- ~~**Auto-refresh budget**~~ Done: snapshots report requests used against the per-minute budget; the page honours
  Retry-After, pauses auto-refresh after a 429, stops it after three failed refreshes, and warns when an interval
  would use most of the budget.

## Phase 8: more sources and robustness (optional)
- Other read-only providers behind the same `QuoteProvider` seam (candidates: Tastytrade, Tradier, Polygon). Each
  one starts with a research note like `docs/dev/IBKR_RESEARCH.md`.
- Reconnect and health: surface Gateway disconnects and Schwab login time left in the page header, not only in errors.
- Caching: a short snapshot cache (a few seconds) so several browser tabs do not multiply broker requests.
- Revisit the provider seam (`codebase-design` skill) once there are three real providers.

## CI tiers
| Tier | Runs on | What |
|---|---|---|
| critical | every push to any branch, every PR | privacy shape rules on the tree, Python tests (3.13, Ubuntu), page tests (Node 22). About a minute |
| extended | PRs, pushes to `main`, weekly (Mon), manual | Python and page tests on Python 3.11 and 3.12 (Ubuntu) and 3.13 (Windows), `pip check`, privacy scan of the full history |

Neither tier uses secrets or the network beyond installing pinned packages. 3.11 is the minimum version (ib_async,
schwabdev and fastapi require it). Not in CI by design: live broker or FRED calls (owner-run, Phase 5).
Possible later addition, needing approval: `pip-audit` for known vulnerabilities.

## Testing plan

| Layer | How | When |
|---|---|---|
| Parsers and selection | Pure unit tests on dummy payloads, including bad numbers, -1/NaN/-999 markers, crossed markets | Every change (exists) |
| Providers | Fake clients; assert request counts, batching under limits, error mapping, no text echo | Every change (exists) |
| Read-only boundary | Allowlist tests, a static scan that no backend file mentions order, account or position calls, plus **mutation checks** (widen the allowlist, remove read-only flag, confirm tests fail) | Every provider change |
| Local API | FastAPI `TestClient`: loopback host check, exact-origin CORS, error status codes | Every change (exists) |
| Page | Manual check against `--demo` for each source and benchmark combination; add automated JS tests once Node or a browser harness is approved | Every page change |
| Live smoke (owner-run) | The Phase 5 checklist, run on demand, never in CI | Before a release and after any broker API change |
| Privacy | `scripts/privacy_guard.py --staged` and the git hooks | Every commit |

Conventions: write the failing test first for bug fixes; keep fixtures obviously fake (invented strikes, invented
prices); one mutation check per safety property; a live finding is not "fixed" until a test reproduces it.

## Risks to watch
- Broker API changes: pinned versions help, but Schwab and IBKR can change behaviour. Live smoke after upgrades.
- Data subscriptions: wrong or missing entitlements look like empty or delayed chains. The warnings must say so.
- Credential leakage: logs and error messages are the usual path. Keep redaction tests when adding providers.
- Scope creep into trading: any request for order placement, even "one click", is out of scope by design.

## Open decisions for the owner
- Whether the page should be served by the backend.
- Which extra providers, if any, are worth supporting.
