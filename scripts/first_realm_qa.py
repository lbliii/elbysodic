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
        "arrival",
        "in-review",
        "revision",
        "joining",
        "resume",
        "first-exchanges",
        "director-phone",
        "application",
        "review",
        "ready",
        "play",
        "return",
        "reporting",
        "moderation",
        "pickup",
        "compare",
        "undo",
        "returned",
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
    await director.locator("[data-copy-message]").click()
    message = await director.evaluate("window.copied")
    if not message.endswith(link) or "Low Tide" not in message or "@example.com" in message:
        raise AssertionError("Expected a private invitation message without the address")
    opened = await writer.goto(link)
    if (
        not opened
        or "no-store" not in opened.headers.get("cache-control", "")
        or opened.headers.get("referrer-policy") != "no-referrer"
    ):
        raise AssertionError("Invitation page must stay private")
    if not face:
        await writer.get_by_text("Use your existing password", exact=True).click()
        await expect(writer.locator('input[name="password"]')).to_have_attribute(
            "autocomplete", "current-password"
        )
        await writer.get_by_text("New to Elbysodic?", exact=True).click()
        await check(writer, "arrival")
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
    if not face:
        replay = await director.request.get(link)
        document = await replay.text()
        if (
            replay.status != 403
            or "no-store" not in replay.headers.get("cache-control", "")
            or replay.headers.get("referrer-policy") != "no-referrer"
            or "This invitation is unavailable" not in document
            or link.split("/")[-1] in document
        ):
            raise AssertionError(
                "Spent invitation must point to sign-in without passing on its token"
            )
    await writer.goto(BASE + "/")
    await expect(writer.locator(".rb-arrival")).to_contain_text("is in review")
    if not face:
        await check(writer, "in-review")
    await director.goto(BASE + LAUNCH)
    await expect(director.locator("#first-exchanges")).to_contain_text("Awaiting review")
    await expect(director.locator("#first-exchanges")).not_to_contain_text(
        "The tide brought a letter."
    )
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
        await check(writer, "revision")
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


async def rescue(page: Page, username: str, password: str, destination: str) -> None:
    await page.goto(BASE + "/identity")
    await fields(page, current_password=password)
    await submit(page, 'button[value="generate"]')
    code = (await page.locator("#recovery-code").inner_text()).strip()
    await page.context.clear_cookies()
    await page.goto(BASE + "/login")
    await page.locator('a[href="/login/recover"]').first.click()
    if (out := os.getenv("FIRST_REALM_SCREENSHOTS")) and username == "north":
        await page.locator('input[name="recovery_code"]').wait_for()
        await page.screenshot(path=Path(out) / "recovery.png")
    fresh = secrets.token_hex(18)
    await fields(
        page,
        email=f"{username}@example.com",
        recovery_code=code,
        new_password=fresh,
        confirm_password=fresh,
    )
    await submit(page, 'form:has(input[name="recovery_code"]) button[type="submit"]')
    await expect(page).to_have_url(BASE + "/login")
    await fields(page, email=f"{username}@example.com", password=fresh)
    await submit(page, 'form:has(input[name="email"]) button[type="submit"]')
    await page.goto(BASE + REALM + destination)
    await check(page, "recovered-" + username)


async def protection(d: Page, first: Page, second: Page, guest: Page, password: str) -> None:
    await rescue(first, "north", password, SCENE)
    await expect(first.locator("body")).to_contain_text("Iris reached for the bell.")
    await rescue(d, "keeper", password, "/studio")
    await first.get_by_role("link", name="Report post 2", exact=True).click()
    await fields(first, concern="Please review the harbor exchange.")
    await check(first, "reporting")
    await submit(first, 'form:has(textarea[name="concern"]) button')
    await expect(first.locator("body")).to_contain_text("Awaiting review")
    reports_url = BASE + REALM + "/notifications/reports"
    await expect(first).to_have_url(reports_url)
    receipt = await first.reload()
    if not receipt or "no-store" not in receipt.headers.get("cache-control", ""):
        raise AssertionError("Private report receipt must not be cached")
    for page in (guest, second):
        await page.goto(reports_url)
        await expect(page.locator("body")).not_to_contain_text("Please review the harbor exchange.")
    await d.get_by_role("link", name="Review private reports").click()
    await expect(d.locator("body")).to_contain_text("Please review the harbor exchange.")
    await d.locator('select[name="decision"]').select_option("suspended")
    await fields(d, note="Internal follow-up with the writer.")
    await d.locator('input[name="confirm"]').check()
    await check(d, "moderation")
    await submit(d, 'form:has(input[name="case_id"]) button')
    await expect(d.locator("body")).to_contain_text("Realm access suspended")
    await second.goto(BASE + REALM + SCENE)
    await expect(second.locator("body")).not_to_contain_text("Iris reached for the bell.")
    await first.reload()
    await expect(first.locator("body")).to_contain_text("Reviewed · action taken")
    await expect(first.locator("body")).not_to_contain_text("Internal follow-up")
    await d.locator('select[name="decision"]').select_option("restored")
    await fields(d, note="Review completed.")
    await d.locator('input[name="confirm"]').check()
    await submit(d, 'form:has(input[name="case_id"]) button')
    await expect(d.locator("body")).to_contain_text("Realm access restored")
    await second.goto(BASE + REALM + SCENE)
    await expect(second.locator("body")).to_contain_text("A second bell rang across the harbor.")
    await check(second, "restored")


async def continuity(phone: Page, laptop: Page, reader: Page, password: str) -> None:
    scene = BASE + REALM + SCENE
    await phone.goto(scene)
    await phone.locator("#reply-body").fill("Iris stood in the doorway, listening.")
    await expect(phone.get_by_text("Synced privately", exact=True)).to_be_visible()
    await laptop.goto(BASE + "/login?next=" + REALM + SCENE)
    await fields(laptop, email="north@example.com", password=password)
    await submit(laptop, 'form:has(input[name="email"]) button[type="submit"]')
    await expect(laptop.locator("#reply-body")).to_have_value(
        "Iris stood in the doorway, listening."
    )
    await laptop.locator("#reply-body").focus()
    await check(laptop, "pickup")
    await laptop.locator("#reply-body").fill("Iris crossed the threshold.")
    await expect(laptop.get_by_text("Synced privately", exact=True)).to_be_visible()
    await phone.locator("#reply-body").fill("Iris waited for the tide to turn.")
    await phone.get_by_text("Compare drafts", exact=True).click()
    await phone.get_by_text("Use synced draft", exact=True).scroll_into_view_if_needed()
    await check(phone, "compare")
    await phone.get_by_text("Use synced draft", exact=True).click()
    await expect(phone.locator("#reply-body")).to_have_value("Iris crossed the threshold.")
    await submit(phone, 'button[aria-label="Reply to scene"]')
    await expect(phone.locator("#post-3")).to_contain_text("Iris crossed the threshold.")
    await laptop.reload()
    await expect(laptop.locator("#reply-body")).to_have_value("")
    await phone.goto(scene + "/posts/3/edit")
    await phone.locator("summary").filter(has_text="Withdraw post").click()
    await phone.locator('input[name="confirm"]').check()
    await submit(phone, 'form:has(input[value="withdraw"]) button[type="submit"]')
    await reader.goto(scene)
    await expect(reader.locator("#post-3")).not_to_contain_text("Iris crossed the threshold.")
    await expect(reader.locator("#post-3")).to_contain_text("withdrawn")
    history = await phone.goto(scene + "/posts/3/revisions")
    if not history or "no-store" not in history.headers.get("cache-control", ""):
        raise AssertionError("Post history must not be cached")
    await phone.get_by_text("Restore this version", exact=True).first.click()
    await phone.locator('input[name="confirm"]').first.check()
    await phone.locator('button[value="restore"]').first.scroll_into_view_if_needed()
    await check(phone, "undo")
    await submit(phone, 'button[value="restore"]')
    await reader.reload()
    await expect(reader.locator("#post-3")).to_contain_text("Iris crossed the threshold.")
    await reader.locator("#post-3").scroll_into_view_if_needed()
    await check(reader, "returned")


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
            await expect(first.get_by_text("Synced privately", exact=True)).to_be_visible()
            await first.goto(BASE + "/")
            await expect(first.locator(".rb-arrival")).not_to_contain_text("Iris reached")
            await check(first, "resume")
            await first.get_by_role("link", name="Resume draft").click()
            await expect(first.locator("#thread-body")).to_have_value("Iris reached for the bell.")
            await expect(first.locator("#thread-status")).to_have_value("open")
            await submit(first, 'form:has(input[name="title"]) button[type="submit"]')
            await check(first, "play")
            await expect(first.locator("body")).to_contain_text("Iris reached for the bell.")
            await invite(d, second, "south", password, "June")
            await expect(second.locator(".rb-arrival")).to_contain_text(
                "Iris reached for the bell."
            )
            await second.locator(f'a[href$="{SCENE}"]:visible').first.click()
            await second.locator("#reply-body").fill("A second bell rang across the harbor.")
            await submit(second, 'button[aria-label="Reply to scene"]')
            await expect(second.locator("body")).to_contain_text(
                "A second bell rang across the harbor."
            )
            await d.goto(BASE + REALM + "/studio")
            await d.get_by_role("link", name="First exchanges", exact=True).click()
            await d.locator("#first-exchanges summary").click()
            await expect(d.locator("#first-exchanges li")).to_have_count(2)
            await expect(
                d.locator("#first-exchanges li").filter(has_text="First exchange")
            ).to_have_count(2)
            await check(d, "first-exchanges")
            await d.set_viewport_size({"width": 320, "height": 740})
            await d.locator("#first-exchanges").scroll_into_view_if_needed()
            await check(d, "director-phone")
            await d.set_viewport_size({"width": 1366, "height": 900})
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
            laptop = await chrome.new_page(
                ignore_https_errors=True, viewport={"width": 1280, "height": 880}
            )
            laptop.set_default_timeout(8500)
            await continuity(first, laptop, second, password)
            await protection(d, first, second, guest, password)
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
