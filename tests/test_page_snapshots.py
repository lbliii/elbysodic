"""Normalized golden snapshots of the five main pages.

Each page is rendered through Chirp's TestClient against the in-memory demo
seed with the app clock frozen and idempotency keys fixed, then CSRF tokens and
CSP nonces (which Chirp generates per session and request) are replaced by
placeholders. The result is compared byte for byte with the stored snapshot in
`tests/snapshots/pages/`.

When a page changes on purpose, refresh the snapshots and review the diff:

    make snapshots-update
    git diff tests/snapshots/pages

make snapshots-update runs this file with ELBYSODIC_UPDATE_SNAPSHOTS=1.
Review every changed line before committing; an unexplained diff is a bug,
not a snapshot to refresh.

The frozen instant is 2027-01-15 12:00 UTC. Demo posts are stamped with the
seed time, so freezing the clock before the app seeds its database pins every
stored timestamp and every "Today" label.
"""

from __future__ import annotations

import asyncio
import difflib
import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from chirp.testing import TestClient

from elbysodic import clock
from elbysodic.services import create_services
from elbysodic.web import create_app
from elbysodic.web.commands import set_fixed_idempotency_key

SNAPSHOT_DIR = Path(__file__).parent / "snapshots" / "pages"
FROZEN_NOW = datetime(2027, 1, 15, 12, 0, tzinfo=UTC)
FIXED_IDEMPOTENCY_KEY = "snapshot-idempotency-key"
UPDATE = os.environ.get("ELBYSODIC_UPDATE_SNAPSHOTS") == "1"

PAGES = {
    "home": "/",
    "network": "/network",
    "character": "/characters/rogue",
    "board": "/boards/danger-room",
    "thread": "/boards/danger-room/threads/sentinel-drill",
}

# Chirp owns CSRF tokens and CSP nonces and offers no injection point, so the
# snapshot normalizes them. Everything else that varies is injected above.
_NORMALIZERS = (
    (re.compile(r'(name="csrf-token" content=")[^"]*'), r"\1CSRF_TOKEN"),
    (re.compile(r'(name="_csrf_token" value=")[^"]*'), r"\1CSRF_TOKEN"),
    (re.compile(r'nonce="[^"]*"'), 'nonce="CSP_NONCE"'),
)


def normalize(html: str) -> str:
    for pattern, replacement in _NORMALIZERS:
        html = pattern.sub(replacement, html)
    return html


@pytest.fixture(autouse=True)
def _frozen_clock_and_keys() -> Iterator[None]:
    clock.freeze_clock(FROZEN_NOW)
    set_fixed_idempotency_key(FIXED_IDEMPOTENCY_KEY)
    try:
        yield
    finally:
        clock.freeze_clock(None)
        set_fixed_idempotency_key(None)


def _render_pages() -> dict[str, str]:
    async def run() -> dict[str, str]:
        app = create_app(debug=False, services=create_services(path=":memory:"))
        pages: dict[str, str] = {}
        async with TestClient(app) as client:
            for name, path in PAGES.items():
                response = await client.get(path)
                assert response.status == 200, f"{path} returned {response.status}"
                pages[name] = normalize(response.text)
        return pages

    return asyncio.run(run())


@pytest.fixture(scope="module")
def rendered() -> dict[str, str]:
    clock.freeze_clock(FROZEN_NOW)
    set_fixed_idempotency_key(FIXED_IDEMPOTENCY_KEY)
    try:
        return _render_pages()
    finally:
        clock.freeze_clock(None)
        set_fixed_idempotency_key(None)


@pytest.mark.parametrize("name", list(PAGES))
def test_main_page_matches_snapshot(rendered: dict[str, str], name: str) -> None:
    snapshot = SNAPSHOT_DIR / f"{name}.html"
    actual = rendered[name]
    if UPDATE:
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(actual, encoding="utf-8")
        return
    assert snapshot.exists(), (
        f"missing snapshot {snapshot}; create it with ELBYSODIC_UPDATE_SNAPSHOTS=1"
    )
    expected = snapshot.read_text(encoding="utf-8")
    if actual != expected:
        diff = "\n".join(
            difflib.unified_diff(
                expected.splitlines(),
                actual.splitlines(),
                fromfile=f"snapshot/{name}.html",
                tofile=f"rendered/{name}.html",
                lineterm="",
                n=2,
            )
        )
        pytest.fail(
            f"{PAGES[name]} differs from its snapshot. If the change is intended, refresh with "
            f"ELBYSODIC_UPDATE_SNAPSHOTS=1 and review the diff.\n{diff[:6000]}"
        )


def test_snapshots_are_stable_across_renders(rendered: dict[str, str]) -> None:
    assert _render_pages() == rendered


def test_normalization_leaves_no_live_tokens(rendered: dict[str, str]) -> None:
    for name, html in rendered.items():
        assert FIXED_IDEMPOTENCY_KEY in html or name != "thread"
        assert not re.search(r'nonce="(?!CSP_NONCE")', html), name
        assert not re.search(r'name="_csrf_token" value="(?!CSRF_TOKEN")', html), name
