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

## Local backend (optional)
A read-only Python backend serves the same quotes from a broker API instead of the claude.ai connectors. It
supports **Schwab** ([Schwabdev](https://github.com/tylerebowers/Schwabdev)) and **Interactive Brokers**
([ib_async](https://github.com/ib-api-reloaded/ib_async)), plus a synthetic `demo` source. Needs Python 3.11 or newer.
It has no order, account or position code; see [SECURITY.md](SECURITY.md).

### Quick start (no broker, about two minutes)
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest                    # dummy data only, no network
.venv\Scripts\python -m backend --demo            # synthetic quotes and rates, labelled as such
```
In a second terminal serve the page and open it:
```powershell
python -m http.server 8080 --bind 127.0.0.1
```
Open `http://localhost:8080`, set *Data source* to **Local backend**, and press refresh. (macOS/Linux: use
`.venv/bin/python` instead of `.venv\Scripts\python`.)

### Schwab (`SBS_PROVIDER=schwab`)
1. Register an app in the Schwab developer portal with the **market data** product only. This app never needs
   trading permission.
2. `Copy-Item .env.example .env`, then set `SBS_PROVIDER=schwab`, `SCHWAB_APP_KEY` and `SCHWAB_APP_SECRET`.
3. Sign in (you run this, in a terminal; about weekly, because Schwab's refresh token lasts 7 days):
   `.venv\Scripts\python -m backend.auth.schwab_login`
4. Start the backend: `.venv\Scripts\python -m backend` (http://127.0.0.1:8780).

Tokens are kept in `~/.schwabdev/tokens.db`, outside the repo. The backend refuses calls when the login is close
to expiring instead of opening a browser.

### Interactive Brokers (`SBS_PROVIDER=ibkr`)
1. Run **TWS or IB Gateway** on the same machine and log in (use a paper account while trying it out).
2. In *API -> Settings*: tick *Enable ActiveX and Socket Clients*, note the port, and **leave "Read-Only API" ticked**.
3. `Copy-Item .env.example .env`, then set `SBS_PROVIDER=ibkr` and `IBKR_PORT` (Gateway paper 4002 (default),
   Gateway live 4001, TWS paper 7497, TWS live 7496). No keys or account ids are needed.
4. Start the backend: `.venv\Scripts\python -m backend`.

The backend connects read-only, requests no account data, and accepts only a loopback host. Real-time SPX options
need IBKR's OPRA and CBOE index subscriptions; without them quotes may come back delayed (the page shows a warning)
or empty. Open interest is not available from IBKR snapshots, so it is blank. The IBKR path has only been tested
with fakes so far (see [ROADMAP.md](ROADMAP.md)).

### Benchmarks and the page
Benchmarks (SOFR, T-bills, 1-year Treasury) have their own **Benchmark source** setting, independent of the data
source: the FRED MCP connector in claude.ai, or FRED's API through the backend (needs `FRED_API_KEY`, a free key from
fred.stlouisfed.org). Any mix works. The default, *Same as data source*, picks the matching one. You can always
type a SOFR override instead. `--demo` serves invented rates. The page only talks to `127.0.0.1` / `localhost`.

The backend binds to `127.0.0.1`, accepts only the page's own origin, and exposes `GET /api/health`,
`GET /api/snapshot` and `GET /api/benchmarks`. Status and commits: [docs/dev/PROGRESS.md](docs/dev/PROGRESS.md);
credits: [NOTICE.md](NOTICE.md).

## Usage
1. Set the expiration window, widths and strike range under **Data**.
2. Tap **Refresh from Robinhood**.
3. Tune **Pricing** (slippage, tick, rate basis, SOFR band).
4. Expand a card to see the legs and copy the ThinkorSwim order.

## Project layout
```
index.html          the whole page (HTML, CSS, JS)
backend/            optional local read-only API: providers (schwab, ibkr, demo), FRED benchmarks
tests/              backend tests, dummy data only
docs/               how the math works (how-it-works.md), research and progress notes (dev/)
scripts/            privacy_guard.py: blocks account data from commits and pushes
.githooks/          pre-commit and pre-push hooks that run the guard
.env.example        placeholders for the backend; never put real values in git
ROADMAP.md          plan, CI tiers, testing plan
SECURITY.md         secrets, data handling and the local API threat model
```

## Secrets
The page itself needs none: inside claude.ai, access comes through connectors. The optional backend uses your own
Schwab app key and secret and a FRED key, read from a git-ignored `.env`, and IBKR needs no keys at all. Nothing
shared is ever used. `.gitignore` blocks `.env`, token files, `data/` and exports. See [SECURITY.md](SECURITY.md).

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
