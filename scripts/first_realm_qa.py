"""Exercise real onboarding and multi-writer play on disposable loopback HTTPS.

Run from the repository root with python scripts/first_realm_qa.py.
"""

import asyncio
import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import Page, async_playwright, expect
from visual_qa import BASE, local_server

from elbysodic.services.forum import bootstrap_first_realm

REALM = "/c/low-tide"
LAUNCH = REALM + "/studio/launch"
DESK = REALM + "/desk"
SCENE = "/boards/harbor/threads/before-dawn"


async def check(page: Page, step: str) -> None:
    await page.wait_for_load_state("domcontentloaded")
    path = urlsplit(page.url).path
    print(step, path if not path.startswith("/invite/") else "invitation", flush=True)
    await expect(page.locator("body")).to_contain_text("Low Tide")
    if await page.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
        raise AssertionError(f"Horizontal overflow at {step}")
    if (out := os.getenv("FIRST_REALM_SCREENSHOTS")) and step in {
        "setup",
        "application",
        "review",
        "ready",
        "play",
        "return",
    }:
        root = Path(out)
        root.mkdir(exist_ok=True, parents=True)
        await page.screenshot(path=root / f"{step}.png")


async def fields(page: Page, **values: str) -> None:
    for name, value in values.items():
        await page.locator(f'[name="{name}"]:visible').first.fill(value)


async def submit(page: Page, selector: str) -> None:
    async with page.expect_navigation(wait_until="domcontentloaded"):
        await page.locator(selector).first.click()


async def invite(
    director: Page, writer: Page, username: str, password: str, face: str = ""
) -> None:
    await director.goto(BASE + LAUNCH)
    await fields(director, email=f"{username}@example.com")
    await submit(director, 'form:has(input[value="create_invite"]) button')
    link = await director.locator('a[href^="/invite/"]').evaluate("a=>a.href")
    # Exercise the copy control without replacing the developer's clipboard.
    await director.evaluate(
        "() => Object.defineProperty(navigator, 'clipboard', {value: {writeText: async text => { window.copied = text; }}})"
    )
    await director.locator("[data-copy-invite]").click()
    await expect(director.locator("#invitation-feedback")).to_have_text("Invitation link copied.")
    if await director.evaluate("window.copied") != link:
        raise AssertionError("Invitation must copy an absolute URL")
    await writer.goto(link)
    await expect(writer.locator("body")).to_contain_text("A port rises from the depths.")
    await fields(
        writer,
        username=username,
        display_name=username.title(),
        password=password,
        first_face_name=face,
    )
    await submit(writer, 'form:has(input[name="first_face_name"]) button')
    if face:
        await writer.locator(f'a[href$="/applications/{face.lower()}"]:visible').first.click()
    else:
        await fields(writer, name="Iris", summary="Retired sailor", body="A bell called her back.")
        await check(writer, "application")
        await submit(writer, 'form:has(input[name="name"]) button[type="submit"]')
    await expect(writer.locator("body")).to_contain_text("Name someone waiting on shore.")
    await fields(writer, summary="Looking for the lighthouse", body="The tide brought a letter.")
    await submit(writer, 'button[value="submit_application"]')
    await check(writer, "submitted")
    await director.goto(BASE + REALM + "/studio")
    await director.locator(
        f'a[href$="/applications/{face.lower() or "iris"}"]:visible'
    ).first.click()
    await expect(director.locator("body")).to_contain_text("The tide brought a letter.")
    await fields(director, staff_notes="Private casting decision")
    if not face:
        await fields(director, revision_notes="Who sent the letter?")
        await check(director, "review")
        await submit(director, 'button[value="request_revision"]')
        await writer.goto(BASE + DESK)
        await writer.locator('a[href$="/applications/iris"]:visible').first.click()
        await expect(writer.locator("body")).to_contain_text("Who sent the letter?")
        await expect(writer.locator("body")).not_to_contain_text("Private casting decision")
        await fields(writer, body="Her sister signed it in salt.")
        await submit(writer, 'button[value="submit_application"]')
        await director.reload()
        await expect(director.locator("body")).to_contain_text("Her sister signed it in salt.")
    await submit(director, 'button[value="accept_application"]')
    await writer.goto(BASE + DESK)
    await check(writer, "ready" if not face else "joining")


async def journey(password: str) -> None:
    async with async_playwright() as pw:
        chrome = await pw.chromium.launch()
        safari = await pw.webkit.launch()
        d = await chrome.new_page(ignore_https_errors=True, viewport={"width": 1366, "height": 900})

        def mobile(width: int):
            return safari.new_page(
                ignore_https_errors=True,
                viewport={"width": width, "height": 844},
                has_touch=True,
                is_mobile=True,
            )

        first = await mobile(390)
        second = await mobile(360)
        guest = await chrome.new_page(ignore_https_errors=True)
        errors = []
        for page in (d, first, second, guest):
            page.set_default_timeout(6500)
            page.on("pageerror", lambda error: errors.append(str(error)[:100]))
            page.on(
                "response",
                lambda response: (
                    errors.append(str(response.status)) if response.status >= 500 else None
                ),
            )
        try:
            await d.goto(BASE + "/login?next=" + REALM + "/studio")
            await fields(d, email="keeper@example.com", password=password)
            await submit(d, 'form:has(input[name="email"]) button[type="submit"]')
            await check(d, "setup")
            await expect(d).to_have_url(BASE + LAUNCH)
            await d.get_by_role("link", name="Operations", exact=True).first.click()
            await check(d, "operations")
            await d.locator("details.elbysodic-operations-diagnostics summary").click()
            await expect(d.locator("#hosted-inspection-heading")).to_be_visible()
            await expect(d.locator('[name="scene_hub_name"]')).to_have_count(0)
            await d.goto(BASE + LAUNCH)
            await fields(
                d,
                scene_hub_name="Harbor",
                premise_summary="A port rises from the depths.",
                application_summary="Name someone waiting on shore.",
            )
            await submit(d, 'form:has(input[value="apply_builder"]) button')
            await d.locator('select[name="launch_status"]').select_option("invite-only")
            await submit(d, 'form:has(select[name="launch_status"]) button')
            await invite(d, first, "north", password)
            start = first.locator('a[href$="/boards/harbor/threads/new?open=1"]:visible')
            await expect(start).to_have_count(1)
            await start.click()
            await expect(first.locator('[name="status"]')).to_have_value("open")
            await expect(first.locator('[name="visibility"]')).to_have_value("members")
            await fields(first, title="Before dawn", body="Iris reached for the bell.")
            await submit(first, 'form:has(input[name="title"]) button[type="submit"]')
            await check(first, "play")
            await expect(first.locator("body")).to_contain_text("Iris reached for the bell.")
            await invite(d, second, "south", password, "June")
            await second.locator(f'a[href$="{SCENE}"]:visible').first.click()
            await second.locator("#reply-body").fill("A second bell rang across the harbor.")
            await submit(second, 'button[aria-label="Reply to scene"]')
            await expect(second.locator("body")).to_contain_text(
                "A second bell rang across the harbor."
            )
            await first.context.clear_cookies()
            await first.goto(BASE + "/login?next=/")
            await fields(first, email="north@example.com", password=password)
            await submit(first, 'form:has(input[name="email"]) button[type="submit"]')
            await first.goto(BASE + "/")
            await check(first, "return")
            await expect(first.locator("#active-realm")).to_have_text("Low Tide")
            if await first.evaluate(
                "document.querySelector('#active-realm').getBoundingClientRect().top < document.querySelector('.rb-header').getBoundingClientRect().bottom"
            ):
                raise AssertionError("Return heading overlaps site navigation")
            await expect(first.locator("body")).to_contain_text("Needs reply")
            await first.locator(f'a[href*="{SCENE}"]:visible').first.click()
            await expect(first.locator("body")).to_contain_text(
                "A second bell rang across the harbor."
            )
            await first.goto(BASE + DESK)
            await expect(first.locator("body")).to_contain_text("Needs reply")
            await second.goto(BASE + DESK)
            await expect(second.locator("body")).to_contain_text("Waiting on others")
            for dest in ("", "/community", "/search?q=Harbor"):
                await first.goto(BASE + REALM + dest)
                await check(first, "member")
                await expect(first.locator("body")).to_contain_text("Harbor")
            for dest in (
                "/",
                REALM,
                REALM + "/community",
                REALM + SCENE,
                REALM + "/search?q=Harbor",
            ):
                await guest.goto(BASE + dest)
                for private in (
                    "A port rises from the depths.",
                    "Before dawn",
                    "A second bell rang",
                ):
                    await expect(guest.locator("body")).not_to_contain_text(private)
            if errors:
                raise AssertionError(errors)
            print("Private realm journey complete")
        finally:
            await chrome.close()
            await safari.close()


def main() -> None:
    with tempfile.TemporaryDirectory() as work:
        db = Path(work) / "empty.sqlite3"
        password = secrets.token_hex(16)
        bootstrap_first_realm(
            db,
            realm_name="Low Tide",
            realm_slug="low-tide",
            director_email="keeper@example.com",
            director_password=password,
            director_username="keeper",
            director_display_name="Keeper",
        )
        with local_server(db, seed_demo=False):
            asyncio.run(journey(password))


if __name__ == "__main__":
    main()
