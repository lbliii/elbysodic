"""Exercise local drafts and long writing on disposable accounts only."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import Page, async_playwright
from visual_qa import BASE, REALM, SCENE, demo, login


async def check(page: Page, reader: Path | None) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(6500)
    await login(page, "writer")
    await page.goto(BASE + REALM + SCENE)
    reply = page.locator("#reply-body")
    picker = page.locator("#reply-character")
    feedback = page.locator("#reply-composer .rb-draft-feedback")
    status = feedback.get_by_role("status")
    await reply.fill("The first page.")
    await status.filter(has_text="Saved locally").wait_for()
    await page.evaluate("""() => {
        window.writeDraft=Storage.prototype.setItem;
        Storage.prototype.setItem=function(k,v){
            if(k.startsWith('elbysodic:draft:'))throw new DOMException('Full','QuotaExceededError');
            window.writeDraft.call(this,k,v)
        };
    }""")
    original = await picker.input_value()
    body = "Her hand hesitated. " + ("A long winter. " * 1200) + "雨" * 200 + "X" * 450
    await reply.fill(body)
    await status.filter(has_text="unavailable").wait_for()
    await picker.select_option(label="Storm")
    if await reply.input_value():
        raise AssertionError("Storage failure leaked the outgoing draft")
    await picker.select_option(value=original)
    if await reply.input_value() != body:
        raise AssertionError("An older local copy replaced current edits")
    retry = feedback.get_by_role("button", name="Retry save")
    await retry.wait_for()
    if reader:
        await page.evaluate(reader.read_text())
        phrases = await feedback.evaluate("""async el=>{
            const reader=window.testReader;
            await reader.start({container:el});
            try{
              for(let i=0;i<22;i++)await reader.next();
              return await reader.spokenPhraseLog();
            }finally{await reader.stop()}
        }""")
        print("Virtual reader", phrases[:14], flush=True)
        if not all(
            word in " ".join(phrases) for word in ("Retry save", "Copy draft", "unavailable")
        ):
            raise AssertionError("Draft recovery could not be read")
    await page.evaluate("() => { Storage.prototype.setItem=window.writeDraft; }")
    await retry.press("Enter")
    await status.filter(has_text="Saved locally").wait_for()
    await feedback.locator("[role=status]:focus").wait_for()
    await page.reload()
    await status.filter(has_text="Draft restored").wait_for()
    if await reply.input_value() != body:
        raise AssertionError("Long restored draft was truncated")
    await page.locator("#reply-composer .rb-switch label").last.click()
    await page.locator("#reply-composer .elbysodic-composer-preview:visible").wait_for()
    await page.evaluate("""()=>{
      document.documentElement.style.fontSize='200%';
      document.querySelector('.elbysodic-post-content').textContent='X'.repeat(5000);
    }""")
    for width in (320, 390, 768):
        await page.set_viewport_size({"width": width, "height": 640})
        await page.evaluate("document.fonts.ready")
        if await page.evaluate("document.documentElement.scrollWidth>innerWidth+1"):
            raise AssertionError(f"Overflow at {width}")
    await page.locator("#reply-composer .rb-switch label").first.click()
    other = await page.context.new_page()
    await other.goto(BASE + REALM + SCENE)
    await (
        other.locator("#reply-composer [role=status]").filter(has_text="Draft restored").wait_for()
    )
    await other.locator("#reply-body").fill("Their revision")
    await other.locator("#reply-composer [role=status]").filter(has_text="Saved locally").wait_for()
    await reply.fill("My revision")
    await feedback.locator("summary").click()
    await feedback.locator("details p").filter(has_text="Their revision").wait_for()
    await feedback.get_by_role("button", name="Replace saved copy with my edits").click()
    await status.filter(has_text="Saved locally").wait_for()
    await other.reload()
    await (
        other.locator("#reply-composer [role=status]").filter(has_text="Draft restored").wait_for()
    )
    if await other.locator("#reply-body").input_value() != "My revision" or errors:
        raise AssertionError(errors or "Draft choice was lost")
    await other.close()


async def run(reader: Path | None) -> None:
    with demo():
        async with async_playwright() as playwright:
            for engine in [playwright.chromium, playwright.webkit]:
                browser = await engine.launch()
                try:
                    context = await browser.new_context(
                        ignore_https_errors=True,
                        has_touch=True,
                        viewport={"width": 320, "height": 700},
                    )
                    page = await context.new_page()
                    await check(page, reader if engine.name == "chromium" else None)
                    print(engine.name, "OK", flush=True)
                finally:
                    await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reader",
        type=Path,
        help="Optional local bundle exposing Guidepup virtual as window.testReader",
    )
    asyncio.run(run(parser.parse_args().reader))
