"""Scrub secrets and account identifiers out of text before it reaches a log, an error or a response."""
from __future__ import annotations

import logging
import re

_RULES = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [redacted]"),
    (re.compile(r"(?i)\b(access_token|refresh_token|id_token|client_secret|app_secret|app_key|code|authorization)"
                r"([\"']?\s*[:=]\s*[\"']?)[^\s\"'&,}]+"), r"\1\2[redacted]"),
    (re.compile(r"(?i)\b(accountNumber|accountId|hashValue|account)([\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9]{6,}"),
     r"\1\2[redacted]"),
    (re.compile(r"\b[A-Za-z0-9_-]{32,}\b"), "[redacted]"),       # long opaque strings: tokens, keys, hashes
    (re.compile(r"\b\d{8,}\b"), "[redacted]"),                    # account-number-length digit runs
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[redacted-email]"),
]


def redact(text) -> str:
    out = str(text)
    for pattern, repl in _RULES:
        out = pattern.sub(repl, out)
    return out


class RedactingFilter(logging.Filter):
    """Attach to a handler or logger: every record is scrubbed, including its arguments."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        return True
