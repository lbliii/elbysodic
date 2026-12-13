"""Exercise gallery states in an isolated production-mode app on port 8001."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import Page, async_playwright
from visual_qa import BASE, demo

URL = BASE + "/elbysodic-static/gallery/index.html"


def check(condition: object, message: str) -> None:
    if not condition:
        raise AssertionError(message)


async def exercise(p: Page) -> None:
    async def visit(key: str) -> None:
        await p.goto(URL + "#" + key)
        await p.locator('#list [aria-current][href="#' + key + '"]').wait_for(state="attached")
        await p.frame_locator("iframe").first.locator("[data-ready]").wait_for(state="attached")

    await p.set_viewport_size({"width": 1440, "height": 940})
    await visit("post")
    frame = p.frame_locator("iframe").first
    await p.locator("#inspect").click()
    await frame.locator('[data-view-tab="1"]').click()
    await frame.locator(".rb-cast-note:visible").wait_for()
    check(
        "px" in await p.locator("#probe").inner_text(),
        '"px" in await p.locator("#probe").inner_text()',
    )
    await p.keyboard.press("Escape")
    await frame.locator('[data-view-tab="0"][aria-selected=true]').wait_for()
    await p.locator("#inspect").click()
    await p.locator("#compare").click()
    await p.frame_locator("iframe").last.locator(".rb-cast-note:visible").wait_for()
    check(
        await frame.locator(".rb-cast-note:visible").count() == 0,
        'await frame.locator(".rb-cast-note:visible").count() == 0',
    )
    await p.locator("#theme").click()
    check(
        await p.frame_locator("iframe").last.locator("html").get_attribute("data-theme") == "light",
        'await p.frame_locator("iframe").last.locator("html").get_attribute("data-theme") == "light"',
    )
    await p.locator("#width").click()
    check(
        await p.locator("iframe").first.evaluate("e=>e.offsetWidth") == 390,
        'await p.locator("iframe").first.evaluate("e=>e.offsetWidth") == 390',
    )
    await p.locator("#motion").click()
    check(
        await frame.locator("html[data-still]").count(),
        'await frame.locator("html[data-still]").count()',
    )
    await p.locator("#width").click()
    await visit("composer")
    await frame.locator("#reply-body").fill("The first morning")
    await frame.locator("#reply-character").select_option(label="Storm")
    check(
        await frame.locator("#reply-body").input_value() == "",
        'await frame.locator("#reply-body").input_value() == ""',
    )
    await frame.locator("#reply-character").select_option(label="Rogue")
    await frame.locator(".rb-switch input[value=preview]").check()
    await frame.get_by_text("The first morning", exact=True).last.wait_for()
    await p.locator("#compare").click()
    check(
        await frame.locator("#reply-body").input_value() == "The first morning",
        'await frame.locator("#reply-body").input_value() == "The first morning"',
    )
    await visit("intake")
    await frame.locator("summary").first.click()
    await frame.locator("form button").first.click()
    await frame.locator("details:not([open])").wait_for()
    await visit("scene")
    await frame.locator(".elbysodic-scene-context-inspector-toggle").click()
    await frame.locator("#scene-inspector:popover-open").wait_for()
    await p.keyboard.press("Escape")
    await visit("references")
    await frame.locator("[data-reference-list] button").first.click()
    await frame.locator("[data-reference-content] h2").wait_for()
    await frame.locator("[data-reference-back]").click()
    await p.locator("#states button").last.click()
    await frame.locator("[data-reference-retry]").click()
    await frame.locator("[data-reference-content] h2").wait_for()
    await p.keyboard.press("Escape")
    await visit("draft")
    await p.locator("#states button").last.click()
    await frame.get_by_role("button", name="Retry").click()
    await frame.get_by_role("button", name="Saved").wait_for()
    await visit("search")
    await frame.locator("input").fill("unavailable")
    await frame.locator("input").press("Enter")
    await frame.locator(".elbysodic-search-empty").wait_for()
    await p.set_viewport_size({"width": 390, "height": 800})
    await p.locator("#menu").click()
    await p.locator("#filter").fill("post_frame")
    await p.locator("#filter").press("Enter")
    await p.locator("#title").filter(has_text="Scene post").wait_for()
    check(
        await p.evaluate("Object.keys(localStorage)") == [],
        'await p.evaluate("Object.keys(localStorage)") == []',
    )


async def review(engine: str, axe: Path | None) -> None:
    async with async_playwright() as pw:
        browser = await getattr(pw, engine).launch()
        p = await browser.new_page(ignore_https_errors=True, has_touch=engine == "webkit")
        p.set_default_timeout(7000)
        errors = []
        p.on("pageerror", lambda e: errors.append(f"{p.url} {e}"))
        p.on(
            "request",
            lambda r: errors.append(r.method + " " + r.url) if r.method != "GET" else None,
        )
        p.on(
            "response",
            lambda r: (
                errors.append(str(r.status) + " " + r.url) if r.status >= 400 and not axe else None
            ),
        )
        await p.goto(URL)
        await p.locator("#list a").first.wait_for()
        keys = await p.locator("#list a").evaluate_all("links=>links.map(l=>l.hash)")
        check(len(keys) == len(set(keys)) and keys, "len(keys) == len(set(keys)) and keys")
        for width in [1440, 320]:
            await p.set_viewport_size({"width": width, "height": 920})
            if width == 320:
                await p.locator("#theme").click()
            for key in keys:
                await p.goto(URL + key)
                await p.locator('#list [aria-current][href="' + key + '"]').wait_for(
                    state="attached"
                )
                states = p.locator("#states button")
                for i in range(await states.count()):
                    if i:
                        await states.nth(i).click()
                    fr = p.frame_locator("iframe").first
                    await fr.locator("[data-ready]").wait_for(state="attached")
                    await fr.locator("main").evaluate("el=>document.fonts.ready.then(()=>true)")
                    info = await fr.locator(
                        "main"
                    ).evaluate("""el=>[
                        el.scrollWidth-el.clientWidth,el.offsetHeight,el.innerText.includes('undefined'),
                        [...el.querySelectorAll('img[src]')].some(i=>i.complete&&!i.naturalWidth)]""")
                    if (
                        info[0] > 1
                        or info[1] < 40
                        or any(info[2:])
                        or await p.evaluate("document.documentElement.scrollWidth>innerWidth")
                    ):
                        errors.append(f"{width} {key} state {i} {info}")
                    if axe:
                        await fr.locator("main").evaluate("""async el=>{
                            await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
                            await Promise.allSettled(el.getAnimations({subtree:true})
                                .filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished))
                        }""")
                        for view in (
                            [p, p.frames[1]] if key == "#post" and i == 0 else [p.frames[1]]
                        ):
                            if not await view.evaluate("!!window.axe"):
                                await view.add_script_tag(path=str(axe))
                            issues = await view.evaluate("""async()=> (await axe.run(document,{
                            runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']},
                            resultTypes:['violations']})).violations.map(v=>[v.id,v.nodes.map(n=>n.target[0]).slice(0,3)])""")
                            if issues:
                                errors.append(f"{width} {key} state {i} {issues}")
                if errors and errors[-1].startswith(f"{width} {key} "):
                    print(errors[-1], flush=True)
            print(f"Reviewed {width}", flush=True)
        await p.locator("#theme").click()
        await exercise(p)
        check(not errors, str(errors))
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--axe", type=Path)
    args = parser.parse_args()
    with demo():
        asyncio.run(review(args.engine, args.axe))
