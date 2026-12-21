<h1 align="center">Short Box Spread Scanner</h1>

<p align="center">
  Find the cheapest <b>SPX / SPXW short box spreads</b> for financing. Ranks strike pairs by implied borrowing rate,
  compares each to SOFR and Treasury yields, and builds a ThinkorSwim order string you can copy.
</p>

<p align="center">
  <img src="docs/images/results-light.png" alt="Ranked short box spreads with the best pair expanded: cash received, interest, spread to SOFR, the four legs and a ThinkorSwim order string" width="46%">
  &nbsp;
  <img src="docs/images/results-dark.png" alt="The same view in dark mode" width="46%">
</p>
<p align="center"><sub>Screenshots use the built-in <code>--demo</code> source: invented quotes and rates, not a real market.</sub></p>

<p align="center">
  <b>Read-only</b> &middot; <b>Your data stays on your machine</b> &middot; MIT licensed
</p>

> **Read-only.** The scanner reads quotes and never places, changes or cancels orders, and never reads your accounts,
> balances or positions. Generated order strings are copy-only text. Not financial advice: verify every price and the
> settlement style (AM vs PM) before trading.

## Your private data stays on your machine
This is the short version. The detail is in [SECURITY.md](SECURITY.md).

- **No accounts, balances or positions are ever requested.** The code has no call for them, and a test fails if one is
  added. Schwab access is limited to quotes, option chains and expirations; Interactive Brokers access is limited to the
  index price, option parameters and option quotes, and connects with account startup fetches turned off.
- **No server of ours exists.** There is no hosted service, telemetry, analytics or account system. Nothing is sent to
  the author or to anyone running this project.
- **Credentials never leave your computer.** Keys live in a git-ignored `.env` on your machine. Schwab sign-in tokens are
  kept in a file in your home folder, outside the repo, and are never sent to the web page. Interactive Brokers needs no
  keys at all (you log in to your own TWS or IB Gateway).
- **The backend only listens to your own computer** (`127.0.0.1`), answers only the page's own address, and only
  serves quotes. Other websites in your browser cannot read it.
- **Your settings stay in your browser** (`localStorage`), along with the last quote snapshot. Clear site data on a
  shared computer.
- **Nothing private reaches git.** A hook blocks commits and pushes that contain account numbers, emails, balances or
  unchecked images, and the repo ships placeholders only.

What does leave your machine, so you know exactly:
- The backend calls **your broker's API** (Schwab or IBKR) for market quotes, and **FRED** (if you enable it) for rates.
  FRED receives your free FRED key and the public series names, nothing else.
- In the claude.ai mode, quotes pass through claude.ai and the connectors you enabled there. The local backend mode is the
  one that keeps everything on your computer.
- The page itself makes **no third-party requests**: its font (IBM Plex Sans) is embedded in `index.html`, and there are
  no analytics, trackers or CDN files.

## What it does
- SPX (AM-settled) and SPXW (PM-settled) chains, or both
- Filters: days to expiration, strike range, strike multiples, spread widths, specific strikes, minimum leg size
  (a refresh raises the strike range to the largest spread width if it is smaller)
- Pricing: slippage off mid, optional round-down to tick, annual or simple rate basis
- Benchmarks: SOFR, 3m / 6m T-bill and 1y Treasury from FRED, with SOFR override, act/360 to act/365 adjustment and an
  optional "within ± X% of SOFR" band
- Data checks on every pair: **Thin** (smallest leg under 5 lots), **Wide** (natural side is more than 1.5 rate points
  worse than mid), **Stale** (oldest leg quote over 15 minutes old) and **Below SOFR** (a rate under SOFR is unusual for a
  box, so check the quotes). Each flag explains itself on the card.
- Costs: enter your commissions and fees per box and every rate is shown after them
- **Export CSV** of all matching pairs (not only the rows shown), with the data source and time on every row
- Per-spread refresh, light and dark theme, and auto-refresh (1 or 5 minutes) that backs off when a broker rate limit is
  hit, turns itself off after three failed refreshes in a row, and warns if the interval would use most of the request budget
- Shows the data source and timestamp with every result, so stale or delayed quotes are visible

<p align="center">
  <img src="docs/images/data-light.png" alt="The Data panel: data source, backend address, chain, widths, days to expiration, strike range, refresh button" width="46%">
  &nbsp;
  <img src="docs/images/data-dark.png" alt="The Data panel in dark mode" width="46%">
</p>

## Project status
The scanner math, the page and the demo source are tested end to end. **Schwab and the FRED API have each been run
live** (the owner's first run on 2026-12-19, on a weekend with the market closed): the Schwab scan returned 10 pairs
whose rates looked right to the owner, with Wide and Stale flags shown because quotes were not updating; FRED benchmarks
loaded and updated. These are one-off hand checks, not yet a side-by-side comparison with another source. The
**Interactive Brokers and claude.ai connector connections have not yet been tested against the real services**: they
were developed against fakes and the services' documentation only, so expect rough edges on first contact. The tracking
table is in [docs/dev/PROGRESS.md](docs/dev/PROGRESS.md) and the plan to close it is in [ROADMAP.md](ROADMAP.md).
Reports from real runs are welcome (never paste real account data or tokens).

## Get started

Pick one way to feed the page data:

| | Needs | Best for |
|---|---|---|
| **A. Demo** | Python 3.11+ | Trying the page in two minutes, no broker, no network |
| **B. Schwab** | Python 3.11+, a Schwab developer app (market data) | Live Schwab quotes on your own computer |
| **C. Interactive Brokers** | Python 3.11+, TWS or IB Gateway, market-data subscriptions | Live IBKR quotes on your own computer |
| **D. claude.ai** | claude.ai with the Robinhood Trading and FRED connectors | No install; open `index.html` as an artifact |

A, B and C use the local backend. Do the setup below once, then follow your option.

### Which commands do I use?
Every command in this guide is shown three ways. Use the block for the terminal you have open:

| Your terminal | Label used below | The project's Python is |
|---|---|---|
| Windows PowerShell (or Windows Terminal) | **Windows (PowerShell)** | `.venv\Scripts\python` |
| Git Bash on Windows (installed with [Git for Windows](https://git-scm.com/)) | **Windows (Git Bash)** | `.venv/Scripts/python` |
| macOS Terminal, or Linux | **macOS / Linux** | `.venv/bin/python` |

Only the commands differ; the web page, the settings and everything in your browser are identical. Commands marked
**Same on every system** can be pasted anywhere. Run every command from the project folder (the one that contains
`index.html`).

### 1. Set up (once)

**1a. Install the tools.** You need [Python 3.11 or newer](https://www.python.org/downloads/) and
[Git](https://git-scm.com/). On Windows, tick **Add python.exe to PATH** in the Python installer. On macOS you can use
the python.org installer or `brew install python git`. Check what you have:

**Windows (PowerShell)**
```powershell
python --version
git --version
```
**Windows (Git Bash)**
```bash
python --version
git --version
```
**macOS / Linux**
```bash
python3 --version
git --version
```
Python must say 3.11 or higher.

**1b. Download the project and create its private Python environment** (a `.venv` folder inside the project):

**Windows (PowerShell)**
```powershell
git clone https://github.com/phoenixwk2/Short-Box-Spread-Scanner.git
cd Short-Box-Spread-Scanner
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```
**Windows (Git Bash)**
```bash
git clone https://github.com/phoenixwk2/Short-Box-Spread-Scanner.git
cd Short-Box-Spread-Scanner
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
```
**macOS / Linux**
```bash
git clone https://github.com/phoenixwk2/Short-Box-Spread-Scanner.git
cd Short-Box-Spread-Scanner
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

**1c. Check the install** (dummy data only, no network calls). The output should end with "passed":

**Windows (PowerShell)**
```powershell
.venv\Scripts\python -m pytest
```
**Windows (Git Bash)**
```bash
.venv/Scripts/python -m pytest
```
**macOS / Linux**
```bash
.venv/bin/python -m pytest
```

The page has its own tests too. They need [Node](https://nodejs.org/) 20 or newer (nothing else to install; no
packages). **Same on every system:**
```
node --test tests/js/page.test.mjs
```

**1d. Optional, if you plan to commit changes:** turn on the privacy hook (see [Privacy guard](#privacy-guard)).
**Same on every system:**
```
git config core.hooksPath .githooks
```

### 2. Run it
One command starts the backend, and the backend serves the page too. Start the **demo** (option A), or the real
provider named by `SBS_PROVIDER` in your `.env` (options B and C):

**Windows (PowerShell)**
```powershell
.venv\Scripts\python -m backend --demo      # option A: synthetic quotes and rates
.venv\Scripts\python -m backend             # options B and C: uses SBS_PROVIDER from .env
```
**Windows (Git Bash)**
```bash
.venv/Scripts/python -m backend --demo      # option A: synthetic quotes and rates
.venv/Scripts/python -m backend             # options B and C: uses SBS_PROVIDER from .env
```
**macOS / Linux**
```bash
.venv/bin/python -m backend --demo          # option A: synthetic quotes and rates
.venv/bin/python -m backend                 # options B and C: uses SBS_PROVIDER from .env
```
Open **http://127.0.0.1:8780/** in your browser (same on every system). The page starts on the **Local backend**
source; press **Refresh from local backend**. Stop the backend with `Ctrl+C` in its terminal window (same on every
system; on macOS this is the Control key, not Command). The page may only talk to this computer (a
Content-Security-Policy enforces it), and the backend serves that one file and nothing else from the project folder.

If you would rather serve the page yourself (for example while editing `index.html`), run this in a **second**
terminal, open **http://localhost:8080**, and then set **Data source** to *Local backend* yourself:

**Windows (PowerShell)**
```powershell
.venv\Scripts\python -m http.server 8080 --bind 127.0.0.1
```
**Windows (Git Bash)**
```bash
.venv/Scripts/python -m http.server 8080 --bind 127.0.0.1
```
**macOS / Linux**
```bash
.venv/bin/python -m http.server 8080 --bind 127.0.0.1
```

**If the page says it cannot reach the backend:** check that the backend terminal is still running and that nothing
else uses port 8780 (or 8080 if you serve the page separately). To see what is using a port (here 8780):

**Windows (PowerShell)**
```powershell
Get-NetTCPConnection -LocalPort 8780 -State Listen
```
**Windows (Git Bash)**
```bash
netstat -ano | grep ":8780"
```
**macOS / Linux**
```bash
lsof -i :8780
```
Close the program that owns it (or change `SBS_PORT` in `.env`) and start the backend again.

### Option A: demo (no broker)
Step 2 with `--demo` is all you need. Quotes and rates are invented and labelled "Demo (synthetic data)" on the page.
Use it to learn the controls and to check the install.

### Option B: Schwab
1. In the [Schwab developer portal](https://developer.schwab.com/) create an app with the **market data** product only.
   This project never needs, and you should never enable, trading permissions.
2. Copy the settings template, then open the copy in a text editor:

   **Windows (PowerShell)**
   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```
   **Windows (Git Bash)**
   ```bash
   cp .env.example .env
   notepad .env
   ```
   **macOS / Linux**
   ```bash
   cp .env.example .env
   open -e .env        # macOS TextEdit; on Linux use: nano .env
   ```
   In `.env` set `SBS_PROVIDER=schwab`, `SCHWAB_APP_KEY` and `SCHWAB_APP_SECRET`, then save. The file is git-ignored
   and stays on your computer.
3. Sign in. You run this yourself, in a terminal; it opens your browser for Schwab's own login page:

   **Windows (PowerShell)**
   ```powershell
   .venv\Scripts\python -m backend.auth.schwab_login
   ```
   **Windows (Git Bash)**
   ```bash
   .venv/Scripts/python -m backend.auth.schwab_login
   ```
   **macOS / Linux**
   ```bash
   .venv/bin/python -m backend.auth.schwab_login
   ```
   Schwab's refresh token lasts 7 days, so repeat this about weekly. The backend never opens a browser on its own; when
   the login is close to expiring it stops and tells you to sign in again.
4. Start the backend (step 2, the command without `--demo`). Tokens are stored in a file outside the repo:
   `C:\Users\<you>\.schwabdev\tokens.db` on Windows (also shown as `~/.schwabdev/tokens.db` in Git Bash), and
   `~/.schwabdev/tokens.db` on macOS and Linux.

### Option C: Interactive Brokers
1. Run **TWS or IB Gateway** on the same computer and log in. Use a **paper** account while you are trying it out.
2. In *Global Configuration -> API -> Settings*: tick **Enable ActiveX and Socket Clients**, note the socket port, and
   **leave "Read-Only API" ticked**. (This is inside IBKR's own program, so it is the same on every system.)
3. Market data: real-time SPX options need IBKR's OPRA and CBOE index subscriptions. Without them quotes can come back
   delayed (the page shows a warning) or empty.
4. Copy the settings template, then open the copy in a text editor:

   **Windows (PowerShell)**
   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```
   **Windows (Git Bash)**
   ```bash
   cp .env.example .env
   notepad .env
   ```
   **macOS / Linux**
   ```bash
   cp .env.example .env
   open -e .env        # macOS TextEdit; on Linux use: nano .env
   ```
   In `.env` set `SBS_PROVIDER=ibkr` and `IBKR_PORT` to match step 2: Gateway paper `4002` (default), Gateway live
   `4001`, TWS paper `7497`, TWS live `7496`. There are no keys or account numbers to enter, and the host must stay
   `127.0.0.1`. If you already made `.env` for another option, just edit it; do not copy over it.
5. Start the backend (step 2, the command without `--demo`).

Open interest is not available from IBKR snapshots, so that column is blank. The IBKR connection has been tested with
simulated data only so far; see [ROADMAP.md](ROADMAP.md) for what is still being verified against a real session.

### Option D: inside claude.ai
No terminal commands are needed, so this is the same on every system. Open `index.html` in **claude.ai or the Claude
app** (for example as an artifact) with these connectors enabled, leave **Data source** on *claude.ai connectors*, and
press **Refresh from Robinhood**:

| Connector | Used for |
|---|---|
| Robinhood Trading | SPX level, option chains, quotes |
| FRED MCP | SOFR and Treasury yields |

Opened as a plain local file the page renders but cannot fetch data.

### Benchmark rates (SOFR, T-bills, 1-year Treasury)
They have their own **Benchmark source** setting, separate from the data source. *Same as data source* is the default.
- **FRED MCP**: through claude.ai, nothing to set up.
- **FRED API via backend**: get a free key at [fred.stlouisfed.org](https://fred.stlouisfed.org/) (My Account -> API Keys),
  open `.env` in a text editor (`notepad .env` on Windows, `open -e .env` on macOS, `nano .env` on Linux), add the key as
  `FRED_API_KEY=...`, save, then stop the backend (`Ctrl+C`) and start it again (step 2). `--demo` serves invented rates
  instead.
- Or type a **SOFR override** and skip benchmarks entirely. It starts blank on each page load.

Any mix works, for example Schwab quotes with the FRED MCP, or Robinhood quotes with the FRED API.

### Settings reference (`.env`)
Only `.env.example` is committed, with empty placeholders.

| Setting | Meaning | Default |
|---|---|---|
| `SBS_PROVIDER` | `schwab`, `ibkr` or `demo` | `schwab` |
| `SCHWAB_APP_KEY`, `SCHWAB_APP_SECRET` | Your Schwab developer app | none |
| `SCHWAB_TOKENS_DB` | Where sign-in tokens live (keep outside the repo) | `~/.schwabdev/tokens.db` |
| `IBKR_HOST`, `IBKR_PORT`, `IBKR_CLIENT_ID` | Where TWS / Gateway listens (loopback only) | `127.0.0.1`, `4002`, `17` |
| `FRED_API_KEY` | Free FRED key for benchmark rates | none |
| `SBS_PORT` | Backend port | `8780` |
| `SBS_ALLOWED_ORIGINS` | Page addresses allowed to call the backend (exact match, no wildcard) | `http://localhost:8080,http://127.0.0.1:8080` |

## Using the scanner
1. Set the expiration window, spread widths and strike range under **Data**.
2. Press **Refresh**.
3. Tune **Pricing**: slippage, your costs per box, tick rounding, annual or simple rate basis, and the SOFR band.
4. Expand a card to see the four legs, the natural-side rate, the spread to SOFR, and the ThinkorSwim order. Use the
   small refresh button on a card to re-quote just that spread, and **Copy** to copy the order text. **Export CSV** saves
   every matching pair.

How the numbers are computed: [docs/how-it-works.md](docs/how-it-works.md).

## API (local backend)
`GET /api/health`, `GET /api/snapshot` and `GET /api/benchmarks` on `127.0.0.1:8780`. Read-only, no request bodies, no
order, account or position endpoints. Responses carry the data source and quote timestamp, plus how many broker
requests the snapshot used against its per-minute budget. The same server also serves the page at `/` (that one file only).

## Project layout
```
index.html          the whole page (HTML, CSS, JS)
backend/            optional local read-only API: providers (schwab, ibkr, demo), FRED benchmarks
tests/              backend tests, dummy data only
docs/               how the math works (how-it-works.md), screenshots, research and progress notes (dev/)
scripts/            privacy_guard.py: blocks account data from commits and pushes
.githooks/          pre-commit and pre-push hooks that run the guard
.env.example        placeholders for the backend; never put real values in git
ROADMAP.md          plan, CI tiers, testing plan
SECURITY.md         secrets, data handling and the local API threat model
```

## Privacy guard
A git hook scans every commit and push for account data (account numbers, emails, balances, unreviewed images). After
cloning, enable it once.

First point git at the hooks (**same on every system**):
```
git config core.hooksPath .githooks
```
Then add your private values, which are asked for with hidden input:

**Windows (PowerShell)**
```powershell
.venv\Scripts\python scripts\privacy_guard.py --add
```
**Windows (Git Bash)**
```bash
.venv/Scripts/python scripts/privacy_guard.py --add
```
**macOS / Linux**
```bash
.venv/bin/python scripts/privacy_guard.py --add
```

`--add` stores only the SHA-256 digest of each value in `local/privacy-guard.txt`,
which is git-ignored and stays on your machine. CI runs the shape rules only, since it has no private list. Never
bypass the hooks with `--no-verify`.

## Status and credits
Status and history: [docs/dev/PROGRESS.md](docs/dev/PROGRESS.md) and [ROADMAP.md](ROADMAP.md). Third-party credits:
[NOTICE.md](NOTICE.md). This is a personal project and is not affiliated with, endorsed by or supported by Charles
Schwab & Co., Interactive Brokers, Robinhood or Anthropic.

## License
[MIT](LICENSE).
