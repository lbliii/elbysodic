"""Cross-browser, separate session recovery on an isolated realm."""

import asyncio
import secrets
import tempfile
from contextlib import closing
from pathlib import Path

from playwright.async_api import Page, Route, async_playwright, expect
from visual_qa import BASE, local_server

from elbysodic.services.forum import AppServices, bootstrap_first_realm, create_services

SCENE = BASE + "/c/low-tide/boards/harbor/threads/before-dawn"


def setup_realm(db: Path, password: str) -> None:
    first = bootstrap_first_realm(
        db,
        realm_name="Low Tide",
        realm_slug="low-tide",
        director_email="keeper@example.com",
        director_password=password,
        director_username="keeper",
        director_display_name="Keeper",
    )
    with closing(create_services(db, seed_demo=False)) as root:
        _, identity = root.login(first.user.email, password)
        director = AppServices(root.repo, None, identity_context=identity, owns_repo=False)
        director.apply_guided_realm_builder_minimum(
            scene_hub_name="Harbor",
            premise_summary="A port returns from the depths.",
            application_summary="Give a reason to stay.",
        )
        director.update_realm_launch_status("invite-only")
        issued = director.create_writer_invitation("north@example.com")
        writer = root.accept_invitation(
            issued.token,
            username="north",
            display_name="North",
            password=password,
            first_face_name="Iris",
        )
        member = AppServices(root.repo, None, identity_context=writer.identity, owns_repo=False)
        member.update_application_draft("iris", summary="Sailor", body="To find her sister.")
        member.submit_character_application("iris")
        iris = director.accept_character_application("iris")
        member.start_thread_with_post(
            board_slug="harbor",
            character_id=iris.id,
            title="Before dawn",
            body="The bell.",
            status="open",
            visibility="members",
        )


async def login(page: Page, password: str) -> None:
    page.set_default_timeout(8000)
    await page.goto(BASE + "/login")
    await page.locator('input[name="email"]').first.fill("north@example.com")
    await page.locator('input[name="password"]').first.fill(password)
    async with page.expect_navigation():
        await page.locator("form:has(input[name=email]) button[type=submit]").first.click()
    async with page.expect_response("**/notifications/drafts") as reply:
        await page.goto(SCENE)
    result = await reply.value
    if not result.ok or "no-store" not in result.headers.get("cache-control", ""):
        raise AssertionError(f"Draft privacy check failed {result.status}")


async def journey(password: str) -> None:
    async with async_playwright() as pw:
        chrome = await pw.chromium.launch()
        safari = await pw.webkit.launch()
        try:
            desktop = await chrome.new_page(ignore_https_errors=True)
            phone = await safari.new_page(
                ignore_https_errors=True, viewport={"width": 320, "height": 760}
            )
            errors = []
            for page in [desktop, phone]:
                page.on("pageerror", lambda exc: errors.append(str(exc)))
            await login(desktop, password)
            await desktop.locator("#reply-body").fill("Tide turned.")
            await desktop.get_by_text("Synced privately", exact=True).wait_for()
            await login(phone, password)
            await expect(phone.locator("#reply-body")).to_have_value("Tide turned.")
            await desktop.locator("#reply-body").fill("Desktop changed.")
            await desktop.get_by_text("Synced privately", exact=True).wait_for()
            await phone.locator("#reply-body").fill("Phone changed.")
            await phone.get_by_text("Compare drafts").click()
            await expect(phone.locator(".rb-draft-feedback details p")).to_have_text(
                "Desktop changed."
            )
            if await phone.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
                raise AssertionError("Conflict comparison overflowed on a small screen")
            await phone.get_by_text("Keep my edits").click()
            await phone.get_by_text("Synced privately", exact=True).wait_for()
            await desktop.reload()
            await expect(desktop.locator("#reply-body")).to_have_value("Phone changed.")
            # Hold one save across submission. The phone must publish the same
            # bytes, then retire exactly the version that the server accepted.
            saving = asyncio.Event()
            release = asyncio.Event()

            async def in_flight(route: Route) -> None:
                saving.set()
                await release.wait()
                await route.continue_()

            await phone.route("**/notifications/drafts", in_flight, times=1)
            await phone.locator("#reply-body").fill("Final phone edit.")
            await asyncio.wait_for(saving.wait(), timeout=5)
            async with phone.expect_navigation():
                await phone.locator('button[aria-label="Reply to scene"]').click()
                release.set()
            await expect(phone.locator(".elbysodic-post").last).to_contain_text("Final phone edit.")
            async with desktop.expect_response("**/notifications/drafts"):
                await desktop.reload()
            await expect(desktop.locator("#reply-body")).to_have_value("")
            await desktop.locator("#reply-body").fill("Never sent")
            await desktop.get_by_text("Synced privately", exact=True).wait_for()
            await desktop.get_by_text("Draft options").click()
            await desktop.get_by_text("Discard from all devices").click()
            await expect(desktop.locator("#reply-body")).to_have_value("")
            if errors:
                raise AssertionError(errors)
            print("Cross-device restore, conflict, post and discard OK")
        finally:
            await chrome.close()
            await safari.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "fixture.db"
        password = secrets.token_hex(16)
        setup_realm(path, password)
        with local_server(path, seed_demo=False):
            asyncio.run(journey(password))
