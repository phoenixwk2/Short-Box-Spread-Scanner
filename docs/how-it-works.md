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
1. **Fetch**: SPX level, option chains, instruments and quotes through the
   Robinhood Trading connector (`refresh()`).
2. **Benchmarks**: SOFR and 3m/6m/1y Treasury yields via the FRED MCP
   connector (`loadBenchmarks()`). SOFR can be converted from act/360 to
   act/365 to compare like with like.
3. **Compute**: `computeRows()` prices each strike pair at mid, applies your
   slippage and optional tick rounding, filters by leg size and SOFR band,
   and sorts.
4. **Render**: expandable cards with legs, natural-side credit, spread to
   SOFR, and a ThinkorSwim order string to copy.

## Runtime requirement
The page calls `window.claude.use("mcp")`, so it only fetches data when
opened inside claude.ai or the Claude app with the connectors above.
Outside that, it loads and shows any saved snapshot but cannot refresh.
