# Security

## What this is
A **read-only** scanner. It reads quotes, chains and benchmark rates and never places, changes or cancels orders,
and never reads accounts, balances or positions. Order strings are copy-only text. Not financial advice.

## Two ways to run, two trust models
**Inside claude.ai (page only).** No credentials live in this repo or the page. Broker and FRED access is granted
through your own claude.ai connectors.

**With the local backend (optional).** A Python server on your machine talks to the broker for you.
- Binds to `127.0.0.1` only. It accepts only loopback `Host` headers and the exact origins in
  `SBS_ALLOWED_ORIGINS` (no wildcard). Any other site in your browser cannot read it.
- `GET` only: `/api/health`, `/api/snapshot`, `/api/benchmarks`. No endpoint writes anything or accepts a body.
- Broker clients expose an **allowlist of market-data calls**. Schwab: quotes, option chains, expirations.
  IBKR: index price, option parameters, option quotes. Tests fail if the allowlist widens or if any backend file
  mentions order, account or position calls.
- IBKR: connects with `readonly=True`, with account startup fetches switched off, to a loopback host only. Keep
  **Read-Only API** ticked in TWS / IB Gateway as a second lock.
- Schwab: request the market-data product only; never enable trading permissions on any key used here. OAuth tokens
  stay in a file outside the repo (`~/.schwabdev/tokens.db`) and are never sent to the page. The refresh token lasts
  7 days and can only be renewed by you, in a terminal.
- Errors and logs never include broker response bodies, tokens, keys or exception text. FRED's key travels in its
  URL (the only way FRED accepts it), so FRED errors are replaced with fixed messages.
- Quotes are untrusted input: numbers are range-checked, "no value" markers become blanks, crossed markets are
  dropped, and results carry their source and timestamp so stale or delayed data is visible.

- The page makes no third-party requests: its font is embedded, and it has no analytics or CDN files. The only
  network calls it makes go to the local backend, or to the claude.ai connectors in that mode.

## Your responsibilities
- Never commit `.env`, token files, `data/`, API keys, account numbers or exported positions. `.env.example` holds
  placeholders only.
- Use your own broker credentials. None are shared or bundled. Prefer a paper account for IBKR while trying it out.
- Browser `localStorage` keeps your filter settings and the last quote snapshot (`shortBoxLivePrefs`,
  `shortBoxLiveSnap`, `shortBoxLiveBench`). Clear site data on shared machines.
- Enable the privacy guard hook after cloning (see the README) and never bypass it with `--no-verify`.

## Known limits
- Anything else running as you on the same machine can call the local API and read quotes. It holds no account data.
- The claude.ai sandbox may block `127.0.0.1`; the local backend is meant for a page you serve locally.
- Live behaviour: Schwab and the FRED API have each been run once against the real service and returned data; IBKR has
  not yet been tested live. See [ROADMAP.md](ROADMAP.md).

## Reporting a problem
Open a private security advisory on GitHub. Please do not include real account data, tokens or keys in a report.
