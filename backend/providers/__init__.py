"""Provider registry. Add a broker by implementing QuoteProvider and registering it here."""
from __future__ import annotations

from ..errors import NotConfigured
from .base import QuoteProvider


def get_provider(name: str) -> QuoteProvider:
    if name == "schwab":
        from .schwab.provider import SchwabProvider
        return SchwabProvider()
    if name == "ibkr":
        from .ibkr.provider import IbkrProvider
        return IbkrProvider()
    if name == "demo":
        from .demo import DemoProvider
        return DemoProvider()
    raise NotConfigured(f"Unknown provider {name!r}. Available: schwab, ibkr, demo.")
