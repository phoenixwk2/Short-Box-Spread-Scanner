from backend.providers.schwab.parse import (num, option_root, parse_chain, parse_expirations, parse_spot)
from helpers import chain_body, contract, expirations_body, quote_body


def test_num_handles_missing_markers():
    assert num(-999) is None and num("x") is None and num(float("inf")) is None and num(None) is None
    assert num("12.5") == 12.5 and num(5, 0, 4) is None


def test_option_root():
    assert option_root("SPXW  270319C07500000") == "SPXW"
    assert option_root("SPX   270319P07500000") == "SPX"
    assert option_root("garbage") is None and option_root(None) is None


def test_parse_expirations_sorted_and_filtered():
    body = expirations_body(("2027-04-16", 128), ("2027-03-19", 100))
    body["expirationList"].append({"expirationDate": "bad", "daysToExpiration": 1})
    assert parse_expirations(body) == [("2027-03-19", 100), ("2027-04-16", 128)]


def test_parse_spot():
    assert parse_spot(quote_body(7123.4)) == 7123.4
    assert parse_spot({}) is None


def test_chain_groups_by_root_and_settlement():
    ch = parse_chain(chain_body(roots=("SPX", "SPXW")), ("SPX", "SPXW"))
    assert [(c.root, c.settle) for c in ch] == [("SPX", "AM"), ("SPXW", "PM")]
    assert all(len(c.strikes) == 5 and c.dte == 100 for c in ch)
    row = ch[1].strikes[0]
    assert row.strike == 7500.0 and row.call.bid == 10.0 and row.put.ask == 10.5
    assert row.call.bid_size == 5 and row.call.open_interest == 340


def test_chain_filters_roots_and_nonstandard():
    body = chain_body(roots=("SPX", "SPXW"))
    only = parse_chain(body, ("SPXW",))
    assert [c.root for c in only] == ["SPXW"]
    body["callExpDateMap"]["2027-03-19:100"]["7500.0"].append(
        contract("SPXW", "2027-03-19", "C", 7500.0, multiplier=10.0, bid=1.0))
    assert parse_chain(body, ("SPXW",))[0].strikes[0].call.bid == 10.0


def test_missing_values_become_none_not_zero():
    body = chain_body()
    for cs in body["callExpDateMap"]["2027-03-19:100"].values():
        cs[0]["bid"] = -999.0
        del cs[0]["ask"]
    c = parse_chain(body, ("SPXW",))[0].strikes[0].call
    assert c.bid is None and c.ask is None


def test_empty_and_garbage_bodies():
    assert parse_chain({}, ("SPXW",)) == [] and parse_chain(None, ("SPXW",)) == []
    assert parse_chain({"callExpDateMap": {"notadate:5": {"1": [{"symbol": "x"}]}}}, ("SPXW",)) == []
