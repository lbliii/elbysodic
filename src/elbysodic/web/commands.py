"""Rendered command helpers."""

from __future__ import annotations

import secrets
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_fixed_idempotency_key: str | None = None


def idempotency_key() -> str:
    if _fixed_idempotency_key is not None:
        return _fixed_idempotency_key
    return secrets.token_urlsafe(24)


def set_fixed_idempotency_key(value: str | None) -> None:
    """Return value from every idempotency_key call, or restore random keys with None.

    Only tests and snapshot tooling fix the key; production leaves it random.
    """
    global _fixed_idempotency_key
    _fixed_idempotency_key = value


def draft_ack_path(path: str, token: str) -> str:
    if not token:
        return path
    parts = urlsplit(path)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.append(("draft_ack", token))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
