# IBKR paper-account checklist (first real connection)

Goal: find out whether the IBKR provider works against a real TWS / IB Gateway, and turn the "unverified" items in
[PROGRESS.md](PROGRESS.md) into facts. You run this; the assistant has never connected to IBKR. Use a **paper**
account. About 30 minutes.

Safety, as always: the backend connects read-only and requests no account data. Still, never paste account numbers,
login details, Gateway logs or screenshots of your account window into an issue or chat. Market-data output from
`/api/snapshot` contains no account data and is fine to share.

## 0. Before you start
- [ ] IBKR **paper** account exists (Client Portal -> Settings -> Paper Trading Account) and you can log in to it.
- [ ] Market data for paper: a paper account only gets real-time data if you turn on market-data sharing from your live
      account (Client Portal -> Settings -> Paper Trading Account -> share real-time market data; check IBKR's current
      wording). For real-time SPX options you need **OPRA (US Options)** and **CBOE index data**; without them expect
      delayed or empty data. Note what you have: ______
- [ ] IB Gateway (or TWS) installed. Gateway is lighter and is the default here (port 4002).
- [ ] Repo is up to date: `git pull`, then `.venv\Scripts\python -m pytest` ends with "passed".

## 1. Configure Gateway
- [ ] Start IB Gateway, choose **IB API**, **Paper Trading**, log in.
- [ ] *Configure -> Settings -> API -> Settings*:
  - [ ] **Enable ActiveX and Socket Clients**: ticked
  - [ ] **Read-Only API**: **ticked** (leave it on; this app must never be able to trade)
  - [ ] Socket port: **4002** (paper Gateway). TWS paper would be 7497.
  - [ ] Trusted IPs: leave **127.0.0.1**; do not add other addresses
- [ ] Apply, and leave Gateway running. Gateway restarts itself on a daily schedule and needs a fresh login periodically; note when it does.

## 2. Configure and start the backend
```powershell
Set-Location "<repo folder>"
Copy-Item .env.example .env        # skip if .env already exists
```
Edit `.env` (never paste it anywhere):
```
SBS_PROVIDER=ibkr
IBKR_HOST=127.0.0.1
IBKR_PORT=4002
IBKR_CLIENT_ID=17
```
Start the backend in its own terminal and leave it running:
```powershell
.venv\Scripts\python -m backend
```
- [ ] Startup prints no error.

## 3. Check each step, in order
Run these in a second terminal. Stop at the first failure and go to "If something fails".

**3a. Health.** This only checks the settings (host is loopback); it does **not** contact Gateway.
```powershell
Invoke-RestMethod http://127.0.0.1:8780/api/health
```
- [ ] `ok` is true and the provider is `ibkr`.

**3b. One narrow snapshot** (SPXW, one expiry window, +/- 50 points, so about 9 strikes x 2 contracts):
```powershell
$r = Invoke-RestMethod "http://127.0.0.1:8780/api/snapshot?chain=SPXW&dteMin=30&dteMax=45&range=50&mult=25"
$r | Select-Object provider, spot, warnings, newest_quote_ms
$r.chains | ForEach-Object { "{0} {1} {2} dte={3} rows={4}" -f $_.root, $_.settle, $_.expiry, $_.dte, $_.strikes.Count }
```
- [ ] Returns in well under 25 seconds (note the time: ______ s)
- [ ] `spot` looks like the SPX level (compare with any quote screen)
- [ ] `chains` is not empty; each row count matches the strikes you expect
- [ ] `warnings` is empty, or says delayed data (note the exact text: ______)

**3c. Quote sanity.** Prints counts and one sample, no account data exists in the response:
```powershell
$rows = $r.chains | ForEach-Object { $_.strikes }
"rows: $($rows.Count)"
"calls without bid/ask: $(($rows | Where-Object { $null -eq $_.call.bid -or $null -eq $_.call.ask }).Count)"
"puts without bid/ask:  $(($rows | Where-Object { $null -eq $_.put.bid  -or $null -eq $_.put.ask  }).Count)"
$rows | Select-Object -First 1 | ConvertTo-Json -Depth 4
```
- [ ] Bids are below asks, prices look plausible for the strike
- [ ] `quote_time_ms` is a recent time (convert: `[DateTimeOffset]::FromUnixTimeMilliseconds(<value>)`); note if it is
      stale or in the future (a timezone bug): ______
- [ ] `open_interest` is null (expected for IBKR snapshots)

**3d. Both roots and the real window.**
```powershell
$r2 = Invoke-RestMethod "http://127.0.0.1:8780/api/snapshot?chain=BOTH&dteMin=90&dteMax=130&range=150&mult=25"
$r2.warnings
$r2.chains | ForEach-Object { "{0} {1} {2} dte={3} rows={4}" -f $_.root, $_.settle, $_.expiry, $_.dte, $_.strikes.Count }
```
- [ ] Both `SPX` (AM) and `SPXW` (PM) appear. If SPX is missing, note it: it tells us whether the option-parameter call
      returns both trading classes.
- [ ] Time taken for this full request: ______ s (the backend gives up at 25 s per call)
- [ ] Gateway did not show an error about market data lines

**3e. The page.**
```powershell
python -m http.server 8080 --bind 127.0.0.1
```
Open http://localhost:8080 -> Data source **Local backend** -> **Refresh from local backend**.
- [ ] Source line reads "Interactive Brokers"; cards appear; a ThinkorSwim order string builds
- [ ] AM/PM labels match the root (SPX = AM, SPXW = PM)

**3f. Reconnect.** In Gateway, log out (or wait for its daily restart), log back in, then repeat 3b.
- [ ] The next request works without restarting the backend. If the first one after a drop fails, does the second work?

## 4. What to record
Copy this block into a note and fill it in (nothing here is private):
```
Date / time of test:
Gateway or TWS, version:
Subscriptions (OPRA? CBOE index?):
3a health: ok / failed
3b: seconds ___, spot ___, chains ___, warnings: ___
3c: calls w/o quotes ___, puts w/o quotes ___, quote time plausible? ___
3d: SPX present? ___  SPXW present? ___  seconds ___
3e page: ok / problems: ___
3f reconnect: ok / needed restart / failed
Error messages (exact text, no account ids):
```

## 5. If something fails
| Symptom | Likely cause |
|---|---|
| "Cannot reach TWS / IB Gateway on port ..." | Gateway not running or not logged in, wrong `IBKR_PORT`, "Enable ActiveX and Socket Clients" off |
| Hangs, then "did not answer in time" | Gateway is waiting on a dialog (accept the API connection prompt), or a client-id clash: change `IBKR_CLIENT_ID` and restart the backend |
| "returned no SPX level" | No CBOE index subscription, or market closed with no prior close available |
| Chains empty, no error | Missing OPRA, strikes outside what is listed, or snapshot rows came back without quotes (check `warnings`) |
| Warning "Data type: delayed" | Account lacks real-time subscriptions; data is 15-20 minutes old and not for trading decisions |
| Only SPXW, no SPX (or the reverse) | Report it; the option-parameter lookup or contract qualification needs a fix |
| Errors mentioning an order or account | Stop and report. The backend should never touch either |

## 6. Afterwards
- Stop the backend and the page server with `Ctrl+C`; log out of Gateway.
- Send the filled-in block from section 4 (and any exact error text) back to the assistant. Fixes will come as small
  commits with a regression test built from a made-up payload, never from your real output.
- Update the IBKR rows of the "Live-connection status" table in [PROGRESS.md](PROGRESS.md) once results are in.
