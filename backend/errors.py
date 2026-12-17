"""Errors raised by providers. Messages are safe to show: they never carry response bodies or secrets."""
from __future__ import annotations


class ProviderError(Exception):
    """A provider could not answer. `status` is the HTTP status the local API returns."""

    def __init__(self, message: str, status: int = 502, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class AuthExpired(ProviderError):
    """The broker login is missing, expired or about to expire. Sign in again (done by the user, in a terminal)."""

    def __init__(self, message: str):
        super().__init__(message, status=401)


class NotConfigured(ProviderError):
    """Credentials or settings are missing."""

    def __init__(self, message: str):
        super().__init__(message, status=503)
