# Short Box Spread Scanner

A single-page scanner for **SPX / SPXW short box spreads** used as
financing. It ranks strike pairs by implied borrowing rate, compares each
with SOFR and Treasury yields, and builds a ThinkorSwim order string you can
copy.

> **Read-only.** The scanner reads quotes and never places orders. Not
> financial advice; verify every price and the settlement style (AM vs PM)
> before trading.

## Features
- SPX (AM-settled) and SPXW (PM-settled) chains, or both
- Filters: days to expiration, strike range, strike multiples, spread
  widths, specific strikes, minimum leg size
- Pricing: slippage off mid, optional round-down to tick, annual or simple
  rate basis
- Benchmarks: SOFR, 3m / 6m T-bill, 1y Treasury from FRED, with SOFR
  override, act/360 to act/365 adjustment and an optional "within ± X% of
  SOFR" band
- Per-spread refresh, auto-refresh (1 or 5 minutes), light/dark theme
- Settings and last snapshot persist in `localStorage`

## Requirements
Open `index.html` inside **claude.ai or the Claude app** (for example as an
artifact) with these connectors enabled:

| Connector | Used for |
|---|---|
| Robinhood Trading | SPX level, option chains, quotes |
| FRED MCP | SOFR and Treasury yields |

Opened as a plain local file, the page renders but cannot fetch data.

## Local backend (Schwab or Interactive Brokers)
An optional, read-only backend serves the same quotes from a broker API instead of the claude.ai
connectors. Phase 1 supports **Schwab** through [Schwabdev](https://github.com/tylerebowers/Schwabdev);
**Interactive Brokers** is supported through [ib_async](https://github.com/ib-api-reloaded/ib_async); pick **Local backend**
under *Data source* on the page to use either.

### Interactive Brokers (`SBS_PROVIDER=ibkr`)
Run TWS or IB Gateway on the same machine, logged in, with *API -> Settings -> Enable ActiveX and Socket Clients*
ticked and **Read-Only API left ticked**. Set `IBKR_PORT` in `.env` (see `.env.example`); no keys are needed. The
backend connects read-only, requests no account data, and accepts only a loopback host. Real-time SPX options need
IBKR's OPRA and CBOE index subscriptions, otherwise quotes may come back delayed (the page shows a warning) or empty.
Open interest is not available from IBKR snapshots, so it is blank.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest                      # dummy data only, no network
Copy-Item .env.example .env                          # then add your own Schwab app key and secret
.venv\Scripts\python -m backend.auth.schwab_login   # you run this: browser sign-in, about weekly
.venv\Scripts\python -m backend                     # http://127.0.0.1:8780/api/snapshot
.venv\Scripts\python -m backend --demo              # synthetic quotes: try the page with no broker at all
```

Serve the page from your machine (`python -m http.server 8080 --bind 127.0.0.1`), open
`http://localhost:8080`, set *Data source* to **Local backend**, and refresh. The page only talks to
`127.0.0.1` / `localhost`. Benchmarks (SOFR, T-bills, 1-year Treasury) have their own **Benchmark source** setting, independent of the data
source: the FRED MCP connector in claude.ai, or FRED's API through the backend (needs `FRED_API_KEY`, a free key from
fred.stlouisfed.org). Any mix works, for example Schwab quotes with the FRED MCP, or Robinhood quotes with the FRED API.
The default, *Same as data source*, picks the matching one. You can always type a SOFR override instead. `--demo`
serves invented rates, labelled as such.

It binds to `127.0.0.1`, accepts only the page's own origin, exposes `GET /api/health` and
`GET /api/snapshot` and `GET /api/benchmarks`, and has no order, account or streaming code. Tokens stay in a file outside the repo and never
reach the page. See [docs/dev/PROGRESS.md](docs/dev/PROGRESS.md) for status and [NOTICE.md](NOTICE.md) for credits.

## Usage
1. Set the expiration window, widths and strike range under **Data**.
2. Tap **Refresh from Robinhood**.
3. Tune **Pricing** (slippage, tick, rate basis, SOFR band).
4. Expand a card to see the legs and copy the ThinkorSwim order.

## Project layout
```
index.html          the whole app (HTML, CSS, JS)
docs/               how the math and data flow work
scripts/            privacy_guard.py: blocks account data from commits and pushes
.githooks/          pre-commit and pre-push hooks that run the guard
.env.example        placeholder; the app needs no keys
SECURITY.md         secrets and data-handling notes
```

## Secrets
There are none. Access is granted through claude.ai connectors, so no API
keys live in the repo. `.gitignore` still blocks `.env`, key files and
exports. See [SECURITY.md](SECURITY.md).

## Privacy guard
A git hook scans every commit and push for account data (account numbers,
emails, balances, unreviewed images). After cloning, enable it once:

```
git config core.hooksPath .githooks
python scripts/privacy_guard.py --add
```

`--add` asks for each private value with hidden input and stores only its
SHA-256 digest in `local/privacy-guard.txt`, which is git-ignored and stays on
your machine. CI runs the shape rules only, since it has no private list.
Never bypass the hooks with `--no-verify`.

## Docs
[How it works](docs/how-it-works.md): the trade, rate formulas, data flow.

## License
[MIT](LICENSE). Third-party credits are in [NOTICE.md](NOTICE.md).
