"""Static guard for the read-only rule: no backend source file may mention an order, account-data or position
call. Provider allowlists are tested separately; this catches a new code path that never reaches them."""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
FORBIDDEN = re.compile(
    r"place_?order|cancel_?order|replace_?order|preview_?order|modify_?order|"
    r"account_details|linked_accounts|account_?summary|reqAccount|reqPositions|reqExecutions|"
    r"reqOpenOrders|reqCompletedOrders|transfer|withdraw|streamer", re.IGNORECASE)


def test_backend_has_no_order_account_or_position_code():
    hits = []
    for f in sorted(BACKEND.rglob("*.py")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN.search(line):
                hits.append(f"{f.relative_to(BACKEND.parent)}:{n}")
    assert not hits, f"order/account/position names found (read-only rule): {hits}"


def test_pinned_requirements_have_no_trading_sdks():
    text = (BACKEND.parent / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "ibapi" not in text           # ib_async speaks the protocol itself; the official SDK is not needed
