"""Dummy Schwab-shaped payloads. Every number is invented; nothing here comes from a real account or response."""
from __future__ import annotations


def occ(root: str, ymd: str, cp: str, strike: float) -> str:
    return f"{root:<6}{ymd}{cp}{int(round(strike * 1000)):08d}"


def contract(root, day, cp, strike, bid=10.0, ask=10.5, dte=100, **extra):
    ymd = day[2:4] + day[5:7] + day[8:10]
    c = {"symbol": occ(root, ymd, cp, strike), "strikePrice": strike, "bid": bid, "ask": ask, "bidSize": 5,
         "askSize": 7, "totalVolume": 12, "openInterest": 340, "daysToExpiration": dte,
         "quoteTimeInLong": 1_800_000_000_000, "multiplier": 100.0}
    c.update(extra)
    return c


def chain_body(day="2027-03-19", dte=100, roots=("SPXW",), strikes=(7500.0, 7525.0, 7550.0, 7575.0, 7600.0)):
    body = {"symbol": "$SPX", "callExpDateMap": {}, "putExpDateMap": {}}
    for side, key, cp in (("call", "callExpDateMap", "C"), ("put", "putExpDateMap", "P")):
        by_k: dict = {}
        for root in roots:
            for k in strikes:
                by_k.setdefault(f"{k:.1f}", []).append(contract(root, day, cp, k, dte=dte))
        body[key][f"{day}:{dte}"] = by_k
    return body


def expirations_body(*pairs):
    return {"expirationList": [{"expirationDate": d, "daysToExpiration": n, "expirationType": "W"} for d, n in pairs]}


def quote_body(level=7550.0):
    return {"$SPX": {"quote": {"lastPrice": level, "mark": level}}}


class FakeResponse:
    def __init__(self, body=None, status=200, headers=None):
        self._body, self.status_code, self.headers = body, status, headers or {}

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeSchwab:
    """Stands in for the allowlisted client. Records calls; never touches the network."""

    def __init__(self, spot=7550.0, exps=(("2027-03-19", 100),), chains=None, status=200):
        self.calls = []
        self.spot, self.exps, self.status = spot, exps, status
        self.chains = chains or {}

    def quotes(self, **kw):
        self.calls.append(("quotes", kw))
        return FakeResponse(quote_body(self.spot), self.status)

    def option_expiration_chain(self, symbol):
        self.calls.append(("option_expiration_chain", {"symbol": symbol}))
        return FakeResponse(expirations_body(*self.exps), self.status)

    def option_chains(self, symbol, **kw):
        self.calls.append(("option_chains", {"symbol": symbol, **kw}))
        day = kw["fromDate"]
        return FakeResponse(self.chains.get(day, chain_body(day, dict(self.exps).get(day, 100))), self.status)
