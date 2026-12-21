# How it works

## The trade
A **short box spread** is four SPX/SPXW options at strikes K1 < K2:

| Action | Leg |
|---|---|
| Sell | K1 call |
| Buy  | K2 call |
| Sell | K2 put  |
| Buy  | K1 put  |

You receive a credit `c` today and owe the width `W = K2 - K1` at
expiration. That makes it a loan, and the implied borrowing rate is:

- **Annual (effective):** `(W / c)^(365 / days) - 1`
- **Simple:** `(W / c - 1) * 365 / days`

## Pipeline (`index.html`)
1. **Fetch** (`refresh()`): SPX level, expirations and quotes, either through the Robinhood Trading connector or from
   the local backend (Schwab, IBKR or demo data). If **Strikes within** is below your largest spread width, it is first
   raised to that width (not with Specific strikes). Both legs of a pair must be within that distance of SPX.
2. **Benchmarks** (`loadBenchmarks()`): SOFR and 3m/6m/1y Treasury yields from the FRED MCP connector or the FRED API
   through the backend. SOFR can be converted from act/360 to act/365 to compare like with like. A SOFR override, when
   typed, replaces FRED for that page visit; each card names which one it used.
3. **Compute** (`computeRows()`): prices each pair at mid, applies your slippage, costs and optional tick rounding,
   filters by leg size and SOFR band, adds data-quality flags and sorts.
4. **Render**: expandable cards with legs, natural-side credit, spread to SOFR, and a ThinkorSwim order string to copy.

## Runtime requirement
The connector sources call `window.claude.use("mcp")`, so they only fetch inside claude.ai or the Claude app. The local
backend source works in an ordinary browser on your own computer (`python -m backend`). Without either, the page loads
and shows any saved snapshot but cannot refresh.
