"""Verify real key issuance and board publication on the isolated QA server."""

from __future__ import annotations

import asyncio
from typing import Any

from playwright.async_api import Page, async_playwright
from visual_qa import BASE, REALM, demo, login


async def check(page: Page, engine: str) -> None:
    page.set_default_timeout(9000)
    await login(page, "director")
    await page.goto(BASE + REALM + "/studio/structure")
    await page.locator("a[href$='/studio/agents']").click()
    await page.wait_for_url(BASE + REALM + "/studio/agents")
    forbidden = await page.request.post(
        BASE + REALM + "/studio/agents",
        form={"intent": "issue", "label": "No CSRF", "scope": "propose"},
    )
    if forbidden.status != 403:
        raise AssertionError(f"Expected CSRF rejection, got {forbidden.status}")
    await page.locator("#agent-manual summary").click()
    await page.get_by_label("Key name").fill("Atlas")
    await page.get_by_label("Access", exact=True).select_option("propose")
    async with page.expect_response(
        lambda resp: resp.request.method == "POST" and resp.url.endswith("/studio/agents")
    ) as response:
        await page.get_by_role("button", name="Create key").click()
    if "no-store" not in (await response.value).headers.get("cache-control", ""):
        raise AssertionError("Key response must not be cached")
    await page.locator("#agent-key").wait_for()
    key = await page.locator("#agent-key").input_value()
    if not (key.startswith("eb_board_")):
        raise AssertionError("No board key issued")
    await page.get_by_role("link", name="Done", exact=True).click()
    await page.get_by_role("button", name="Revoke Atlas").wait_for()
    if not (key not in await page.content()):
        raise AssertionError("Key remained in HTML")

    async def rpc(
        method: str, params: dict[str, object], status: int = 200, token: str = key
    ) -> dict[str, Any]:
        res = await page.request.post(
            BASE + "/mcp/admin",
            headers={"Authorization": "Bearer " + token},
            data={"jsonrpc": "2.0", "method": method, "id": 1, "params": params},
        )
        if not (res.status == status):
            raise AssertionError("Unexpected MCP status")
        return (await res.json())["result"] if status == 200 else {}

    await rpc("tools/list", {}, 401, token=key[:-1])
    if not (len((await rpc("tools/list", {}))["tools"]) == 2):
        raise AssertionError("Proposal key lacks board tools")
    boards = (await rpc("tools/call", {"name": "list_boards"}))["structuredContent"]["boards"]
    parent = next(b["slug"] for b in boards if not b["parent"] and b["kind"] == "location")
    changes = {
        "name": "The Observatory",
        "image_url": "https://example.org/" + "l" * 135 + ".jpg",
        "image_alt": "A telescope at dusk",
    }
    args = {
        "board": parent,
        "changes": changes,
        "subzones": [
            {"slug": s, "name": s.title(), "description": "Empty at dusk."}
            for s in ["dome-" + engine, "terrace-" + engine]
        ],
    }
    proposal = await rpc("tools/call", {"name": "propose_board_changes", "arguments": args})
    if proposal["isError"]:
        raise AssertionError("Proposal failed")
    await page.goto(BASE + proposal["structuredContent"]["review_path"])
    await page.get_by_role("button", name="Publish changes").wait_for()
    if not (await page.evaluate("document.documentElement.scrollWidth <= innerWidth")):
        raise AssertionError("Review overflowed phone width")
    await page.get_by_role("button", name="Publish changes").click()
    await page.get_by_text("Board changes published.").wait_for()
    result = (await rpc("tools/call", {"name": "list_boards"}))["structuredContent"]["boards"]
    if not (
        {b["slug"] for b in result if b["parent"] == parent}
        >= {"dome-" + engine, "terrace-" + engine}
    ):
        raise AssertionError("Missing child boards")
    if not (next(b["name"] for b in result if b["slug"] == parent) == "The Observatory"):
        raise AssertionError("Board name was not updated")
    await page.get_by_role("button", name="Revoke Atlas").click()
    await page.get_by_text("Access revoked.", exact=False).wait_for()
    await rpc("tools/list", {}, 401)


async def run() -> None:
    with demo():
        async with async_playwright() as pw:
            for engine in (pw.chromium, pw.webkit):
                browser = await engine.launch()
                try:
                    p = await browser.new_page(
                        ignore_https_errors=True,
                        viewport={"width": 320, "height": 700},
                        has_touch=True,
                    )
                    await check(p, engine.name)
                    print(engine.name, "OK", flush=True)
                finally:
                    await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
