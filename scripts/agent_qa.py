"""Verify real key issuance and board publication on the isolated QA server."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import patch
from zipfile import ZipFile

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
    claude = page.locator('[data-agent-launch="claude"]')
    if await claude.get_attribute("href") != (
        "https://claude.ai/customize/connectors?modal=add-custom-connector"
        "&connectorName=Elbysodic&connectorUrl=https%3A%2F%2Fstudio.example%2Fmcp%2Fadmin"
    ):
        raise AssertionError("Unexpected Claude connector")
    await page.locator("#chatgpt-setup summary").press("Enter")
    if not await page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
        raise AssertionError("Provider setup overflowed phone width")
    async with page.expect_download() as download:
        await page.get_by_role("link", name="Download plugin").click()
    package = await download.value
    if package.suggested_filename != "elbysodic.zip":
        raise AssertionError("ChatGPT import filename changed")
    with ZipFile(await package.path()) as archive:
        server = json.loads(archive.read("mcp.json"))["mcpServers"]["elbysodic"]
        if server["url"] != "https://studio.example/mcp/admin":
            raise AssertionError("Plugin points to unexpected deployment")
    await page.context.route("https://chatgpt.com/**", lambda route: route.fulfill(body="Plugins"))
    async with page.expect_popup() as popup:
        await page.get_by_role("link", name="Open ChatGPT").click()
    provider = await popup.value
    await provider.wait_for_url("https://chatgpt.com/plugins")
    await provider.close()
    await page.bring_to_front()
    await page.evaluate("window.dispatchEvent(new Event('focus'))")
    await page.locator("#agent-return").get_by_text("No new connection", exact=False).wait_for()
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
    await page.goto(BASE + REALM + "/studio/intake")
    await page.get_by_text("Program Blueprint", exact=True).click()
    await page.get_by_text("Draft with an agent", exact=True).click()
    await page.locator("#chatgpt-setup summary").click()
    if not await page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
        raise AssertionError("Draft provider setup overflowed phone width")
    async with page.expect_download() as download:
        await page.get_by_role("link", name="Download plugin").click()
    package = await download.value
    if package.suggested_filename != "elbysodic-drafts.zip":
        raise AssertionError("Expected the standalone drafting plugin")
    with ZipFile(await package.path()) as archive:
        server = json.loads(archive.read("mcp.json"))["mcpServers"]["elbysodic-drafts"]
        if server["url"] != "https://studio.example/mcp":
            raise AssertionError("Drafts must use the public endpoint")


async def run() -> None:
    with (
        patch.dict(
            "os.environ",
            {
                "ELBYSODIC_OAUTH_ORIGIN": "https://studio.example",
                "ELBYSODIC_CHATGPT_PLUGIN_URL": "",
            },
        ),
        demo(),
    ):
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
