"""Render budget: cap the Kida work each main page does per request.

The Dec 31 render probe found Kida re-running imports and wrapping callables on
every render. These tests count operations, not wall time, through Chirp's
TestClient against the in-memory demo seed.
"""

from __future__ import annotations

import asyncio
from typing import NamedTuple

import pytest
from chirp.testing import TestClient
from kida import render_stats

from elbysodic.services import create_services
from elbysodic.web import create_app


class Counts(NamedTuple):
    templates_executed: int
    uncached_imports: int
    macro_wrappers_built: int


# Measured on Kida 0.17.0 with a fresh in-memory app, plus 10-20% headroom.
# (templates executed, imports requested minus imports cached, macro wrappers)
BUDGETS: dict[str, Counts] = {
    "/": Counts(23, 14, 44),  # measured 20, 12, 38
    "/network": Counts(22, 14, 44),  # measured 19, 12, 38
    "/characters/rogue": Counts(29, 21, 59),  # measured 25, 18, 51
    "/boards/danger-room": Counts(26, 18, 64),  # measured 23, 16, 56
    "/boards/danger-room/threads/sentinel-drill": Counts(34, 20, 74),  # measured 30, 17, 64
}


@pytest.fixture(scope="module")
def measured() -> dict[str, Counts]:
    async def run() -> dict[str, Counts]:
        results: dict[str, Counts] = {}
        app = create_app(debug=False, services=create_services(path=":memory:"))
        async with TestClient(app) as client:
            for path in BUDGETS:
                with render_stats() as stats:
                    response = await client.get(path)
                assert response.status == 200, f"{path} returned {response.status}"
                results[path] = Counts(
                    templates_executed=stats.templates_executed,
                    uncached_imports=stats.imports_requested - stats.imports_cached,
                    macro_wrappers_built=stats.macro_wrappers_built,
                )
        return results

    return asyncio.run(run())


@pytest.mark.parametrize("path", list(BUDGETS))
def test_main_page_stays_within_render_budget(measured: dict[str, Counts], path: str) -> None:
    actual = measured[path]
    # A collector that records nothing would make every ceiling pass.
    assert actual.templates_executed > 0, f"{path}: kida.render_stats() recorded no rendering"
    over = {
        name: f"{value} > {limit}"
        for name, value in actual._asdict().items()
        if value > (limit := getattr(BUDGETS[path], name))
    }
    assert not over, (
        f"{path} exceeded its render budget: {over}. All counts: {actual._asdict()}. "
        "Investigate repeated rendering first; raise a ceiling only with a reason (see AGENTS.md)."
    )
