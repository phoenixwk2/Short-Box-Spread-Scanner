"""The contract every data source implements. Read-only by construction: there is no order method here,
and adapters must not add one."""
from __future__ import annotations

from typing import Protocol

from ..models import Snapshot, SnapshotRequest


class QuoteProvider(Protocol):
    name: str

    def fetch_snapshot(self, req: SnapshotRequest) -> Snapshot:
        """SPX/SPXW call and put quotes for the requested window. Raises ProviderError subclasses."""

    def status(self) -> dict:
        """Non-sensitive readiness info for the UI: {"ok": bool, "detail": str, ...}. No account data."""
