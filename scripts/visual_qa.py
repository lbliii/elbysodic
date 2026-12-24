"""Run local, seeded visual checks. No hosted URL or user data is accepted."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import io
import ipaddress
import json
import multiprocessing
import os
import secrets
import socket
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from PIL import Image, ImageChops
from playwright.async_api import Page, async_playwright

from elbysodic.db.seed import DemoSeed, resolve_seed_persona
from elbysodic.services import AppServices, create_services

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://127.0.0.1:8001"
REALM = "/c/x-men-apocalypse"
SCENE = "/boards/danger-room/threads/sentinel-drill"
MEASURE = Path(__file__).with_name("measure_ui.js").read_text()
SIZES = {
    "landscape": (844, 390),
    "compact": (320, 700),
    "phone": (390, 844),
    "tablet": (820, 1050),
    "desktop": (1440, 962),
}
WRITER = {
    "realm": "",
    "desk": "/desk",
    "queue": "/my/threads",
    "filtered": "/my/threads?character=rogue",
    "inbox": "/notifications",
    "people": "/members",
    "member": "/members/starlane",
    "roster": "/characters",
    "face": "/characters/rogue",
    "hook": "/characters/rogue/hooks/old-ghosts-new-lines",
    "claims": "/claims",
    "claimed": "/claims?status=claimed&q=Rogue",
    "empty-claims": "/claims?q=zznonexistent",
    "plot": "/plotting",
    "room": "/plotting/2",
    "discovery": "/discover",
    "casting": "/casting",
    "wanted": "/wanted",
    "ad": "/wanted/brotherhood-rival-for-rogue",
    "applications": "/applications",
    "apply": "/applications/new",
    "application": "/applications/rogue",
    "world": "/world",
    "lore": "/world/b-24-winter",
    "places": "/locations",
    "community": "/community",
    "board": "/boards/danger-room",
    "new": "/boards/danger-room/threads/new",
    "thread": SCENE,
    "edit": SCENE + "/posts/1/edit",
    "history": SCENE + "/posts/1/revisions",
    "artifacts": "/interactions",
    "quiz": "/interactions/pressure-lane-finder",
    "search": "/search?q=Rogue",
    "empty-search": "/search?q=zznonexistent",
}
DIRECTOR = {
    "studio": "/studio",
    "boards": "/studio/structure",
    "appearance": "/studio/appearance",
    "content": "/studio/content",
    "launch": "/studio/launch",
    "intake": "/studio/intake",
    "manage": "/studio/boards/danger-room",
    "profile": "/studio/discovery",
    "review": "/applications",
    "operations": "/studio/operations",
}
PUBLIC = {
    "home": "/",
    "catalog": "/network",
    "results": "/network?q=small+town",
    "empty-catalog": "/network?q=zznonexistent",
    "global": "/search?q=small+town",
    "login": "/login",
    "access": REALM + "/request-access",
    "public": REALM,
    "preview": REALM + SCENE,
    "public-character": REALM + SCENE + "?profile=rogue&from=post-1",
    "guide": REALM + "/world",
    "recovery": REALM + "/world/no-such-material",
    "other": "/c/wayfarer-station",
    "harbor": "/c/harbor-society",
}


def serve(db: Path, env: dict[str, str]) -> None:
    import pounce

    from elbysodic.web.app import create_app

    os.environ.update(env)
    with (db.parent / "serve.log").open("w") as stream:
        os.dup2(stream.fileno(), 1)
        os.dup2(stream.fileno(), 2)
        # Disposable loopback TLS keeps the production Secure cookie policy in both browsers.
        key, cert = db.parent / "key.pem", db.parent / "cert.pem"
        now = dt.datetime.now(dt.UTC)
        private = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
        signed = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(private.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=1))
            .not_valid_after(now + dt.timedelta(hours=1))
            .add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                critical=False,
            )
            .sign(private, hashes.SHA256())
        )
        key.write_bytes(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        cert.write_bytes(signed.public_bytes(serialization.Encoding.PEM))
        app = create_app(debug=False, db_path=db, seed_demo=env["ELBYSODIC_DEMO_MODE"] == "1")
        pounce.run(
            app,
            host="127.0.0.1",
            port=8001,
            workers=1,
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
        )


@contextmanager
def demo() -> Iterator[dict[str, dict[str, str]]]:
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 8001))
    with tempfile.TemporaryDirectory() as work:
        db = Path(work) / "isolated.sqlite3"
        services = create_services(db)
        staff = resolve_seed_persona(services.repo, "xmen_staff")
        # Demo inserts can span two clock seconds. Tie timestamps so the existing
        # title tiebreaker consistently orders ads in this temporary realm.
        with services.repo.transaction():
            services.repo.connection.execute(
                "UPDATE wanted_ads SET updated_at = ? WHERE community_id = ?",
                ("2026-01-01T00:00:00+00:00", staff.community.id),
            )
        admin = AppServices(
            services.repo, DemoSeed(staff.community, staff.user, staff.membership, staff.character)
        )
        request = admin.create_access_request(
            "x-men-apocalypse",
            email="prospect@example.com",
            display_name="Taylor",
            face_concept="A new student",
            wanted_hook="A first scene",
            notes="Meet at the gates.",
        )
        invitation = admin.create_writer_invitation("newcomer@example.com")
        routes = {
            "visitor": {**PUBLIC, "invite": invitation.path},
            "writer": {**{k: REALM + v for k, v in WRITER.items()}, "identity": "/identity"},
            "observer": {"outside-thread": REALM + SCENE},
            "director": {
                "admin-thread": REALM + SCENE,
                **{k: REALM + v for k, v in DIRECTOR.items()},
                "request": REALM + f"/studio/access-requests/{request.id}",
            },
        }
        # The seeded relationship is already in progress. Exercise a distinct open hook.
        rogue = services.repo.get_character_by_slug(staff.community.id, "rogue")
        services.repo.create_character_plot_hook(
            staff.community.id,
            rogue.membership_id,
            rogue.id,
            "borrowed-memories",
            "Borrowed memories",
            summary="Someone else remembers the night the perimeter failed, right down to the song on the radio.",
        )
        services.close()
        with local_server(db, seed_demo=True):
            yield routes


@contextmanager
def local_server(db: Path, *, seed_demo: bool) -> Iterator[None]:
    env = {
        **os.environ,
        "ELBYSODIC_ENV": "production",
        "ELBYSODIC_SECRET_KEY": secrets.token_hex(32),
        "ELBYSODIC_ALLOWED_HOSTS": "127.0.0.1,localhost",
        "ELBYSODIC_DEMO_MODE": "1" if seed_demo else "0",
        "ELBYSODIC_AUTO_SEED_DEMO": "0",
    }
    process = multiprocessing.get_context("spawn").Process(target=serve, args=(db, env))
    process.start()
    try:
        for _ in range(150):
            if not process.is_alive():
                raise RuntimeError((db.parent / "serve.log").read_text()[-1300:])
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", 8001)) == 0:
                    break
            time.sleep(0.1)
        else:
            raise TimeoutError("Demo startup timed out")
        yield
    finally:
        process.terminate()
        process.join(timeout=15)
        if process.is_alive():
            process.kill()
            process.join()


async def login(p: Page, role: str) -> None:
    if role == "visitor":
        return
    dest = REALM + ("/studio" if role == "director" else "/desk")
    await p.goto(BASE + "/login?next=" + dest)
    await p.locator("input[name=email]").fill(
        {"writer": "writer", "observer": "simon", "director": "moira"}[role] + "@example.com"
    )
    await p.locator("input[name=password]").fill("password")
    await p.locator("form:has(input[name=email]) button[type=submit]").click()
    await p.wait_for_url(BASE + dest)
    if await p.locator(".rb-studio-link").count() != int(role == "director"):
        raise AssertionError(f"Wrong Studio navigation for {role}")


BASELINES = ROOT / "design/qa/plume"
ANCHORS = {
    "queue",
    "applications",
    "casting",
    "plot",
    "intake",
    "profile",
    "launch",
    "home",
    "studio",
    "desk",
    "realm",
    "thread",
    "catalog",
    "search",
    "claims",
    "apply",
    "appearance",
    "boards",
    "places",
    "login",
    "wanted",
    "face",
    "public-character",
    "new",
    "public",
    "guide",
    "roster",
}


async def stabilize_scene_clock(p: Page) -> None:
    # The minute in the seeded reply badge changes line wrapping at phone width.
    await (
        p.locator(".elbysodic-reader-chip strong")
        .filter(has_text="Needs reply")
        .evaluate_all(
            """labels => labels.forEach(label => {
            const stamp = label.nextSibling;
            if (stamp?.nodeType === Node.TEXT_NODE && stamp.data.includes('since ')) {
                stamp.data = ' since Today, 10:45 AM';
            }
        })"""
        )
    )


async def snapshot(p: Page, key: str, args: argparse.Namespace, data: dict[str, Any]) -> None:
    """Compare current pixels to a reviewed, stable viewport. Never refresh on failure."""
    # A Playwright mask creates a native popover, which activates the app's backdrop.
    raw = await p.screenshot(
        animations="disabled",
        caret="hide",
        style="""
      time,.elbysodic-continue__author small,.elbysodic-thread-stage__signals {
        visibility: hidden !important;
      }
    """,
    )
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image.thumbnail((800, 650))
    target = BASELINES / (key + ".webp")
    if args.record:
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target, lossless=True)
        return
    if not target.exists():
        data["issues"].append("missing reference " + key)
        return
    with Image.open(target) as reference:
        if image.size != reference.size:
            data["issues"].append("viewport baseline changed")
            return
        diff = ImageChops.difference(image, reference.convert("RGB")).convert("L")
    changed = sum(diff.histogram()[32:]) / (image.width * image.height)
    data["changed"] = round(changed, 5)
    if changed > 0.004:
        image.save(args.out / (key + "-actual.png"))
        diff.save(args.out / (key + "-diff.png"))
        data["issues"].append(f"visual change {changed:.2%}")


async def set_theme(p: Page, theme: str) -> None:
    await p.evaluate(
        """theme=>{
      const choice=document.querySelector('[data-ribbon-theme="'+theme+'"]');
      if (choice) choice.click();
      else document.documentElement.dataset.theme=theme;
      if (document.documentElement.dataset.theme!==theme) throw new Error('Theme did not change');
    }""",
        theme,
    )


async def check_accessibility(p: Page, args: argparse.Namespace, data: dict[str, Any]) -> None:
    if args.axe:
        findings = await p.evaluate("""async () => {
          await document.fonts.ready;
          await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
          const {violations} = await axe.run(document, {
            runOnly: {type:'tag', values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']},
            resultTypes: ['violations']
          });
          return violations.map(rule => rule.id + ' ' + rule.nodes.map(n=>n.target.join(' ')).join(', '));
        }""")
        data["issues"].extend(findings)


async def interactions(
    p: Page, role: str, args: argparse.Namespace, report: dict[str, Any]
) -> None:
    async def visit(url: str) -> None:
        await p.goto(BASE + url)
        await set_theme(p, "light")

    async def state(name: str) -> None:
        key = "state-" + name
        await p.evaluate("document.fonts.ready")
        # Avoid changing the very disclosure the interaction just opened.
        data = await p.evaluate(MEASURE, False)
        data["role"] = role
        await check_accessibility(p, args, data)
        report[key] = data
        if args.capture:
            await p.screenshot(path=args.out / (key + ".png"), animations="disabled")
        if (args.record or args.compare) and name in {
            "appearance-choice",
            "character-note",
            "reading",
            "post-footer",
            "finder",
            "switcher",
            "menu",
            "palette",
            "preview",
            "error",
            "opened-cast",
            "inspector",
            "reference-writer",
            "reference-list",
        }:
            await snapshot(p, key, args, data)
        if data["issues"]:
            print(key, data["issues"], flush=True)

    async def guide() -> None:
        if args.record or args.compare:
            await stabilize_scene_clock(p)
        trigger = p.locator("[data-reference-guide]").first
        await trigger.focus()
        start = await p.evaluate("scrollY")
        await trigger.press("Enter")
        rows = p.locator("[data-reference-list] button")
        await rows.first.wait_for()
        await rows.filter(has_text="Rogue").first.click()
        await p.locator("[data-reference-content] h2").first.wait_for()
        await state("reference-" + role)
        await p.locator("[data-reference-back]").click()
        await rows.first.wait_for()
        if role == "writer":
            await state("reference-list")
            await p.route(
                "**/boards/danger-room?view=reference",
                lambda route: route.fulfill(status=503),
                times=1,
            )
            await rows.filter(has_text="Danger Room").first.click()
            await p.locator("[data-reference-retry]").click()
            await p.locator("[data-reference-content] h2").wait_for()
        await p.keyboard.press("Escape")
        await p.locator("[data-reference]").wait_for(state="hidden")
        if (
            not await trigger.evaluate("el=>el===document.activeElement")
            or abs(start - await p.evaluate("scrollY")) > 2
        ):
            raise AssertionError("The guide lost the reader's focus or place")

    async def submit(selector: str, query: str) -> None:
        field = p.locator(selector)
        await field.fill(query)
        await field.press("Enter")
        await p.wait_for_load_state()
        if await p.locator(selector).input_value() != query:
            raise AssertionError(f"Search lost its query in {selector}")

    await p.set_viewport_size({"width": 390, "height": 844})
    if role == "visitor":
        await visit(REALM + SCENE)
        await guide()
        for selector in (
            ".rb-public-cast",
            ".elbysodic-post__poster-media",
            ".elbysodic-post__poster-name a",
            "[data-view-tab='1']",
        ):
            trigger = p.locator(selector).first
            if args.touch:
                await trigger.tap()
            else:
                await trigger.press("Enter")
            if selector == "[data-view-tab='1']":
                note = p.locator(".rb-cast-note:visible").first
                await note.wait_for()
                await state("guest-note")
                await p.keyboard.press("Escape")
                await p.locator("#post-1 [data-view-tab='0'][aria-selected=true]:focus").wait_for()
                await trigger.click()
                await p.locator("#post-1 .elbysodic-post__poster-name a").click()
            await p.locator("[data-plume=public-character]").wait_for()
            if await p.locator(
                "a[href*='/members/'], #reply-composer, [data-view-tab='1']"
            ).count():
                raise AssertionError("Member controls appeared on a public character")
            back = p.locator("[data-back-to-scene]")
            if selector != ".rb-public-cast":
                await state("guest-character")
                if not (await back.get_attribute("href") or "").endswith("#post-1"):
                    raise AssertionError("Guest lost the originating post")
            await back.click()
            await p.locator("#post-1").wait_for()
        await visit("/")
        picker_button = p.locator(".rb-appearance summary")
        for mode in ("dark", "system", "light"):
            if args.touch:
                await picker_button.tap()
            else:
                await picker_button.press("Enter")
            await p.locator(f'[data-ribbon-theme="{mode}"]').click()
            await p.reload()
            await p.locator(f'html[data-theme="{mode}"] .rb-mode--{mode}').wait_for()
            if not await p.locator(f'[data-ribbon-theme="{mode}"][aria-pressed=true]').count():
                raise AssertionError(f"Theme selection did not persist for {mode}")
        await picker_button.press("Enter")
        await state("appearance-choice")
        await p.keyboard.press("Escape")
        await p.locator(".rb-appearance summary:focus").wait_for()
        await visit("/login")
        await p.locator("input[name=email]").fill("absent@example.com")
        await p.locator("input[name=password]").fill("invalid")
        await p.locator(".rb-login button[type=submit]").click()
        await p.locator(".rb-login [role=alert]:visible").wait_for()
        await state("error")
        await visit("/network")
        filters = p.locator(".elbysodic-network-filter-drawer summary")
        await filters.click()
        await p.locator(".elbysodic-network-explore-tag:visible").first.wait_for()
        await state("fit")
        await filters.click()
        await submit("#network-search", "small town")
        if not await p.locator(".elbysodic-network-card").count():
            raise AssertionError("Expected a matching realm")
        await submit("#network-search", "zznonexistent")
        if not await p.locator(".elbysodic-network-empty").count():
            raise AssertionError("Missing empty search result")
        await state("no-match")
        await visit("/")
        next_realm = p.locator("[data-step='1']")
        if args.touch:
            await next_realm.tap()
        else:
            await next_realm.click()
        title = await p.locator("[data-feature]:visible h1").inner_text()
        if title not in await p.locator("#ribbon-status").inner_text():
            raise AssertionError("Carousel did not announce the new realm")
        save = p.locator("[data-save]:visible").first
        await save.click()
        await p.reload()
        await p.locator(".rb-saved a").first.wait_for()
        await state("saved")
    if role != "visitor":
        await visit(REALM + SCENE)
        await p.locator("#reply-composer").wait_for()
        await guide()
        moderation = await p.locator("input[name=intent][value=move]").count()
        edits = await p.locator(".elbysodic-post__meta a[href$='/edit']").count()
        if bool(moderation) != (role == "director") or bool(edits) != (role != "observer"):
            raise AssertionError(f"Wrong moderation or edit access for {role}")
        toggle = p.locator("[data-view-tab='1']").first
        await toggle.click()
        await p.locator(".rb-cast-note:visible").first.wait_for()
        await state(role + "-profile")
        if role == "observer":
            beat = p.locator(".rb-cast-note:visible .rb-beats a").first
            destination = await beat.get_attribute("href")
            if not destination or "#post-" not in destination:
                raise AssertionError("Snapshot lost the character's post anchor")
            await beat.click()
            await p.wait_for_url(BASE + destination)
            await p.locator("#" + destination.split("#")[1]).wait_for()
            await visit(REALM + SCENE)
            await toggle.click()
        await p.locator(
            "#post-1 .elbysodic-post__poster-name a[href$='/characters/rogue']"
        ).first.click()
        await p.locator(".elbysodic-profile-hero").wait_for()
        if role == "observer" and await p.locator("#character-studio").count():
            raise AssertionError("Uninvolved reader received character management")

    async def check_character_picker(field, label):
        control = p.get_by_role("combobox", name=label, exact=True)
        await control.scroll_into_view_if_needed()
        if not await control.evaluate(
            """(select, id) => {
                const row = select.closest('.rb-picker');
                return select.id === id &&
                    row.querySelector("strong").innerText === select.selectedOptions[0].text &&
                    [".rb-picker-avatar","strong","small",".rb-picker-caret"].every(selector => {
                        const rect = row.querySelector(selector).getBoundingClientRect();
                        return rect.width && rect.height &&
                            document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2) === select;
                    });
            }""",
            field,
        ):
            raise AssertionError(f"{field} does not cover its identity row")

    if role == "writer":
        await visit(REALM + "/desk")
        await p.locator(".rb-skip").focus()
        await p.keyboard.press("Enter")
        await p.locator("main:focus").wait_for()
        for name, selector in [
            ("menu", ".rb-directions"),
            ("identity", ".elbysodic-identity-menu__summary"),
            ("switcher", ".elbysodic-realm-switcher__summary"),
        ]:
            trigger = p.locator(selector).first
            await trigger.focus()
            await trigger.press("Enter")
            opened = p.locator(
                "#ribbon-map:popover-open" if name == "menu" else "header details[open]"
            ).first
            await opened.wait_for()
            await state(name)
            if name == "identity":
                await check_character_picker("active-character", "Playing as")
            await p.keyboard.press("Escape")
            await opened.wait_for(state="hidden")
            if not await trigger.evaluate("el=>el===document.activeElement"):
                raise AssertionError(f"Escape did not restore focus to {name}")
            if name != "menu":
                await trigger.click()
                await opened.wait_for()
                await p.locator("h1").first.click()
                await opened.wait_for(state="hidden")
        await p.locator(".elbysodic-identity-menu__summary").first.click()
        await p.locator(".rb-appearance summary").click()
        await state("member-theme")
        await p.keyboard.press("Escape")
        await p.locator(
            ".elbysodic-identity-menu[open] .rb-appearance:not([open]) summary:focus"
        ).wait_for()
        await p.keyboard.press("Escape")
        for filter_name in ["reply", "waiting", "unread", "all"]:
            button = p.locator(f"[data-filter={filter_name}]").first
            if args.touch:
                await button.tap()
            else:
                await button.click()
            count = await p.locator("[data-turn]:visible").count()
            if f"{count} scene" not in await p.locator("#ribbon-status").inner_text():
                raise AssertionError("Missing scene count")
            if await button.get_attribute("aria-pressed") != "true":
                raise AssertionError(f"Desk filter {filter_name} did not activate")
        opener = p.locator("button[popovertarget=ribbon-search]:not([popovertargetaction])")
        await opener.focus()
        await opener.press("Enter")
        field = p.locator("#elbysodic-topbar-search-input")
        await field.wait_for()
        if not await field.evaluate("el=>el===document.activeElement"):
            raise AssertionError("Search did not get focus")
        if not await field.evaluate("el=>parseFloat(getComputedStyle(el).outlineWidth) >= 2"):
            raise AssertionError("Missing search focus indicator")
        await state("finder")
        await p.keyboard.press("Escape")
        await field.wait_for(state="hidden")
        if not await opener.evaluate("el=>el===document.activeElement"):
            raise AssertionError("Escape did not restore focus")
        await opener.press("Enter")
        await field.wait_for()
        for _ in range(6):
            await p.keyboard.press("Tab")
            if not await field.is_visible():
                break
        if await field.is_visible():
            raise AssertionError("Tab left search covering the page")
        if args.touch:
            await opener.tap()
        else:
            await opener.click()
        await field.fill("Rogue")
        await field.press("Enter")
        await p.wait_for_url(BASE + REALM + "/search?q=Rogue")
        await submit("#scoped-search-input", "zznonexistent")
        await state("empty")
        await visit(REALM + "/claims?status=claimed")
        await submit("#claim-search", "Rogue")
        if "status=claimed" not in p.url:
            raise AssertionError('"status=claimed" in p.url')
        await p.locator("[data-search=claim] a").click()
        await p.wait_for_url(BASE + REALM + "/claims")
        await visit(REALM)
        role_card = p.locator(".rb-role").first
        if args.touch:
            await role_card.tap()
        else:
            await role_card.click()
        await p.locator(".rb-dialog:popover-open").wait_for()
        await state("opened-cast")
        await p.keyboard.press("Escape")
        await visit(REALM + SCENE)
        if args.record or args.compare:
            await stabilize_scene_clock(p)
        trigger = p.locator("[data-view-tab='1']").first
        await p.locator("#post-1").evaluate("el=>el.scrollIntoView({block:'start'})")
        await p.mouse.move(0, 0)
        await state("reading")
        await trigger.evaluate("el=>el.scrollIntoView({block:'center'})")
        await state("post-footer")
        if args.touch:
            await trigger.tap()
        else:
            await trigger.press("Enter")
        await p.locator(".rb-cast-note:visible").first.wait_for()
        await trigger.evaluate("el=>el.scrollIntoView({block:'end'})")
        await state("character-note")
        if await p.locator(".rb-cast-note:visible .rb-beats li").count() != 2:
            raise AssertionError("Missing recent scenes")
        if await p.locator("#post-2 [data-view-tab='0'][aria-selected=true]").count() != 1:
            raise AssertionError("Changing one post changed its neighbor")
        await trigger.press("Home")
        post_tab = p.locator("#post-1 [data-view-tab='0']")
        await post_tab.press("ArrowRight")
        await trigger.press("ArrowLeft")
        await post_tab.press("End")
        await trigger.evaluate(
            "el => {if (el !== document.activeElement) throw Error('Tab lost focus')}"
        )
        await trigger.press("ArrowUp")
        await p.locator("#post-1 [data-view-panel]:focus").wait_for()
        hook = p.locator(".rb-cast-note:visible .rb-hook summary").first
        await hook.click()
        await hook.focus()
        await state("open-hook")
        await p.keyboard.press("Escape")
        await p.locator("[data-view-tab='0'][aria-selected=true]:focus").wait_for()
        await p.locator(".elbysodic-post-content").first.wait_for()
        await p.evaluate("window.scrollTo(0,0)")
        context = p.locator(".elbysodic-scene-context-trigger:visible").first
        if args.touch:
            await context.tap()
        else:
            await context.click()
        await p.locator("#elbysodic-scene-context-drawer:popover-open").wait_for()
        await state("drawer")
        await p.keyboard.press("Escape")
        reply = p.locator("#reply-body")
        bold = p.locator("#reply-composer button[aria-label=Bold]")
        await reply.fill("Quiet")
        await reply.select_text()
        await bold.click()
        if await reply.input_value() != "**Quiet**":
            raise AssertionError("Formatting did not apply to the selected text")
        await reply.fill("A quiet moment by the lake.")
        await p.locator("#reply-composer [data-reference-guide]").click()
        await p.locator("[data-reference-list] button").first.click()
        await p.locator("[data-reference-content] h2").wait_for()
        await p.keyboard.press("Escape")
        await p.locator(".elbysodic-post__poster-name a").first.press("Alt+Enter")
        await p.locator("[data-reference-content] h2").wait_for()
        await p.keyboard.press("Escape")
        await trigger.click()
        await post_tab.click()
        if await reply.input_value() != "A quiet moment by the lake.":
            raise AssertionError("Changing post panels altered the draft")
        await p.locator("#reply-composer .elbysodic-composer-toggle label").last.click()
        await p.wait_for_function(
            "document.querySelector('#reply-composer').innerText.includes('A quiet moment')"
        )
        if not await bold.evaluate("el => !!el.closest('[inert]')"):
            raise AssertionError("Preview left the formatting toolbar active")
        await p.locator("#reply-composer").evaluate("el=>el.scrollIntoView({block:'center'})")
        await state("preview")
        await p.locator("#reply-composer .rb-word-count").filter(has_text="6 words").wait_for()
        await check_character_picker("reply-character", "Reply as")
        selector = p.locator("#reply-character")
        first_face = await selector.input_value()
        await selector.select_option(label="Storm")
        await reply.wait_for()
        if await reply.input_value():
            raise AssertionError("A draft crossed character boundaries")
        await p.locator("[data-reply-label]").filter(has_text="Reply as Storm").wait_for()
        await selector.select_option(value=first_face)
        await p.wait_for_function(
            "document.getElementById('reply-body').value.includes('A quiet moment')"
        )
        await p.locator("#reply-composer .elbysodic-composer-toggle label").first.click()
        if await reply.input_value() != "A quiet moment by the lake.":
            raise AssertionError("Preview discarded the draft")
        if await bold.evaluate("el => !!el.closest('[inert]')"):
            raise AssertionError("Returning to write left the toolbar inactive")
        await p.set_viewport_size({"width": 1440, "height": 962})
        await p.evaluate("window.scrollTo(0,0)")
        more = p.locator(".elbysodic-scene-context-inspector-toggle")
        await more.click()
        await p.wait_for_function(
            "document.activeElement.classList.contains('elbysodic-scene-grounding__close-panel')"
        )
        await p.locator("#scene-inspector details summary").first.click()
        await state("inspector")
        await p.keyboard.press("Escape")
        await p.wait_for_function(
            "document.activeElement.classList.contains('elbysodic-scene-context-inspector-toggle')"
        )
        await visit(REALM + "/characters/rogue")
        await p.locator("a[href='#character-studio']").click()
        await p.locator("#character-studio").evaluate(
            "el=>el.closest('details[open]') || Promise.reject('Editor closed')"
        )
        await p.locator(".rb-character-traits a").first.click()
        await p.wait_for_url(BASE + REALM + "/discover?facets=*")
        await visit(REALM + "/characters")
        await p.locator("[data-reference-action]:visible").first.click()
        await p.locator("[data-reference-content] h2").wait_for()
        await p.locator("[data-reference-close]").click()
        customize = p.locator(".rb-customize")
        if not await customize.evaluate("el=>el.open"):
            await customize.locator("summary").click()
        await p.locator("#character-post-style-preset:visible").wait_for()
        await state("post-style")
        await customize.locator("summary").click()
        await visit(REALM + "/my/threads?character=rogue")
        await p.locator(".elbysodic-queue-lens summary").click()
        await p.locator('.elbysodic-queue-lens a[href$="character=all"]').wait_for()
        await p.locator(".elbysodic-queue-lens summary").click()
        for anchor in ("needs-reply", "waiting", "started", "all"):
            await p.locator(f'.elbysodic-queue-focus__metrics a[href="#scenes-{anchor}"]').click()
            await p.locator(f"#scenes-{anchor}:target").wait_for()
        await visit(REALM + "/boards/danger-room/threads/new")
        await check_character_picker("thread-character", "Post as")
        author = p.locator("#thread-character")
        original = await author.input_value()
        opening = p.locator("#thread-body")
        await opening.fill("A storm on the horizon.")
        await author.select_option(label="Storm")
        await p.locator(".elbysodic-composer .rb-picker strong").filter(has_text="Storm").wait_for()
        if await opening.input_value():
            raise AssertionError("Opening draft crossed character boundaries")
        await author.select_option(value=original)
        await p.wait_for_function(
            "document.getElementById('thread-body').value === 'A storm on the horizon.'"
        )
        await opening.fill("")
        picker = p.locator("#thread-cast-search")
        if not await picker.is_visible():
            await picker.evaluate("el=>el.closest('details').open=true")
        await picker.fill("Charles")
        await p.locator(".elbysodic-mention-picker__result:visible").first.wait_for()
        await state("suggestions")
        await picker.press("ArrowDown")
        await p.wait_for_function("""() => {
            const input = document.getElementById("thread-cast-search");
            const selected = document.getElementById(input.getAttribute("aria-activedescendant"));
            return input.getAttribute("aria-expanded")==="true" &&
                selected?.getAttribute("aria-selected")==="true" &&
                document.getElementById(input.getAttribute("aria-controls")).contains(selected);
        }""")
        await picker.press("Enter")
        await p.locator(".elbysodic-mention-token:visible").first.wait_for()
        await p.locator('#thread-cast-search[aria-expanded="false"]').wait_for()
        await visit(REALM + "/notifications")
        await p.locator(".rb-open-title").filter(has_text="Sentinel drill").first.click()
        await p.wait_for_url(BASE + REALM + SCENE + "*")
        await p.locator("#post-1").wait_for()
    if role == "director":
        await visit(REALM + "/studio")
        breakdown = p.locator(".rb-task .rb-help summary").first
        if await breakdown.count():
            await breakdown.click()
            await state("breakdown")
        await visit(REALM + "/studio/structure")
        library = p.locator(".elbysodic-spotlight-library-section")
        if (
            await library.locator("summary:visible").count() == 0
            or await library.locator("button:visible").count()
        ):
            raise AssertionError("Studio libraries must start collapsed")
        section = library.filter(has=p.locator("[data-elbysodic-spotlight-item]")).first
        await section.locator("summary").click()
        link = section.locator("[data-reference-inline]").first
        await link.click()
        await p.locator("[data-reference-content] h2").wait_for()
        await p.keyboard.press("Escape")
        before = await section.locator("[data-library-count]").inner_text()
        await section.locator("[data-elbysodic-spotlight-add]").first.click()
        if before == await section.locator("[data-library-count]").inner_text():
            raise AssertionError("Spotlight count did not update")
        added = await p.locator(
            "[data-elbysodic-spotlight-item]:focus [data-elbysodic-spotlight-remove]"
        ).element_handle()
        await section.locator("summary").click()
        if not added:
            raise AssertionError("Studio lost focus after adding")
        await added.click()
        if (
            not await link.is_visible()
            or before != await section.locator("[data-library-count]").inner_text()
        ):
            raise AssertionError("Removing an item must reopen its library and restore its count")
        await visit(REALM + "/studio/structure")
        placement = p.locator(".elbysodic-board-taxonomy-row__editor").first
        await placement.locator("summary").click()
        await placement.locator("select[name=parent_board_id]:visible").wait_for()
        await state("placement")
        await visit(REALM + "/studio/intake")
        for intent in (
            "create_claim_type",
            "claim_type",
            "create_template_field",
            "template_field",
        ):
            row = p.locator(".rb-edit-row").filter(has=p.locator(f'input[value="{intent}"]')).first
            if await row.evaluate("el=>el.open"):
                raise AssertionError("An intake editor opened before selection")
            await row.locator("summary").click()
            await row.locator("button[type=submit]:visible").wait_for()
            await state(intent)
            await row.locator("summary").click()
        await visit(REALM + "/studio/intake#program-blueprint-preview")
        await p.locator("textarea[name=blueprint_yaml]:visible").first.wait_for()
        await state("blueprint")
        await p.get_by_text("Draft with an agent", exact=True).click()
        if await p.locator("[data-authoring-url]").input_value() != BASE + "/mcp":
            raise AssertionError("Studio offered a realm-scoped authoring URL")
        await state("agent-intake")
        draft = await p.request.post(
            BASE + "/mcp",
            data={
                "jsonrpc": "2.0",
                "method": "tools/call",
                "id": 1,
                "params": {
                    "name": "draft_realm",
                    "arguments": {
                        "slug": "x-men-apocalypse",
                        "name": "X-Men Apocalypse",
                        "characters": [
                            {
                                "slug": "review-face",
                                "name": "Nadia",
                                "summary": "A stranger arrives.",
                            }
                        ],
                        "boards": [
                            {
                                "slug": "review-place",
                                "name": "The pier",
                                "kind": "location",
                                "description": "The tide is turning.",
                            }
                        ],
                        "materials": [
                            {
                                "slug": "review-guide",
                                "title": "Before dawn",
                                "type": "premise",
                                "summary": "A bell rings.",
                                "body": "An island appears.",
                            }
                        ],
                    },
                },
            },
        )
        source = (await draft.json())["result"]["structuredContent"]["blueprint_yaml"]
        await p.locator("textarea[name=blueprint_yaml]:visible").first.fill(source)
        await p.get_by_role("button", name="Preview blueprint", exact=True).click()
        await p.get_by_text("valid dry run", exact=True).first.wait_for()
        await visit(REALM + "/studio/appearance")
        if args.touch:
            await p.locator("[name=theme_light_accent]").tap()
        await p.locator("[name=theme_light_accent]").fill("#eeccff")
        if await p.locator("[data-preview-mode]").input_value() != "light":
            raise AssertionError("Editing the light palette did not select its preview")
        preview = p.locator(".elbysodic-theme-preview")
        accent = await preview.evaluate(
            "el=>el.style.getPropertyValue('--elbysodic-preview-accent')"
        )
        if accent != "#eeccff":
            raise AssertionError("Light preview did not reflect the edited accent")
        await p.locator("[data-preview-mode]").scroll_into_view_if_needed()
        await state("palette")
        await p.locator("[name=theme_dark_accent]").fill("#e0fdfa")
        await p.locator("#appearance-theme button[type=submit]").first.click()
        await p.wait_for_load_state()
        await visit(REALM + "/claims")
        accent_css = (
            "getComputedStyle(document.documentElement).getPropertyValue('--eb-accent').trim()"
        )
        if await p.evaluate(accent_css) != "#eeccff":
            raise AssertionError("The light accent was not saved")
        await state("custom")
        await set_theme(p, "dark")
        if await p.evaluate(accent_css) != "#e0fdfa":
            raise AssertionError("The dark accent was not saved")
        await visit("/network")
        if await p.evaluate(accent_css) == "#eeccff":
            raise AssertionError("Realm accent leaked into network search")


async def run(args: argparse.Namespace) -> int:
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {}
    with demo() as routes:
        if args.only and (unknown := set(args.only).difference(*routes.values())):
            raise ValueError(f"Unknown snapshots: {sorted(unknown)}")
        async with async_playwright() as pw:
            browser = await getattr(pw, args.engine).launch()
            for role, paths in routes.items():
                p = await browser.new_page(
                    ignore_https_errors=True,
                    reduced_motion="reduce",
                    is_mobile=args.touch,
                    has_touch=args.touch,
                    forced_colors="active" if args.forced_colors else "none",
                    viewport={"width": 390, "height": 844},
                )
                if args.axe:
                    await p.add_init_script(path=args.axe)
                p.set_default_timeout(6000)
                p.set_default_navigation_timeout(20000)
                errors: list[str] = []
                p.on(
                    "pageerror", lambda error, collected=errors: collected.append(str(error)[:120])
                )
                print("Checking", role, flush=True)
                await login(p, role)
                # Keep the sign-in click from hovering a portrait after a resize.
                await p.mouse.move(0, 0)
                print("Session ready", role, flush=True)
                for name, path in paths.items():
                    if args.only and name not in args.only:
                        continue
                    response = await p.goto(BASE + path)
                    if name == "thread" and (args.record or args.compare):
                        await stabilize_scene_clock(p)
                    if args.large_text:
                        await p.evaluate("document.documentElement.style.fontSize='200%'")
                    status = response.status if response else 0
                    expected_status = 404 if name == "recovery" else 200
                    redirect = urlsplit(p.url).path != (
                        REALM + "/studio" if name == "operations" else urlsplit(path).path
                    )
                    if status != expected_status or redirect:
                        print(
                            "route",
                            name,
                            status,
                            urlsplit(p.url).path if name != "invite" else "invite",
                            flush=True,
                        )
                    for size in args.sizes:
                        width, height = SIZES[size]
                        await p.set_viewport_size({"width": width, "height": height})
                        for mode in args.themes:
                            await p.evaluate("window.scrollTo(0,0)")
                            await p.emulate_media(
                                color_scheme="light"
                                if mode in ("light", "system-light")
                                else "dark"
                            )
                            await set_theme(p, mode.split("-")[0])
                            await p.evaluate(
                                "async()=>{await document.fonts.ready; await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))}"
                            )
                            key = f"{name}-{size}-{mode}"
                            data = await p.evaluate(MEASURE, True)
                            await check_accessibility(p, args, data)
                            data["role"] = role
                            if status != expected_status or redirect:
                                data["issues"].append(f"unexpected route or HTTP {status}")
                            if errors:
                                data["issues"].extend(errors)
                                errors.clear()
                            if (
                                (args.record or args.compare)
                                and name in ANCHORS
                                and (size, mode) in {("phone", "light"), ("desktop", "dark")}
                            ):
                                await snapshot(p, key, args, data)
                            report[key] = data
                            if data["issues"]:
                                print(key, data["issues"], flush=True)
                            if args.capture:
                                await p.screenshot(
                                    path=out / (key + ".png"), animations="disabled", full_page=True
                                )
                    (out / "report.json").write_text(json.dumps(report, indent=2))
                if args.interact:
                    print("Interactions", role, flush=True)
                    await interactions(p, role, args, report)
                    if errors:
                        raise RuntimeError(errors)
                    (out / "report.json").write_text(json.dumps(report, indent=2))
                await p.close()
            await browser.close()
    if args.compare and not any("changed" in data for data in report.values()):
        raise ValueError("No reference images compared. Include desktop dark or phone light.")
    for key, data in report.items():
        if data["warnings"]:
            print(key, data["warnings"])
    return int(any(item["issues"] or item["warnings"] for item in report.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("var/visual-qa"))
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--sizes", nargs="+", choices=tuple(SIZES), default=list(SIZES))
    parser.add_argument(
        "--themes",
        nargs="+",
        choices=("light", "dark", "system-light", "system-dark"),
        default=["dark", "light"],
    )
    parser.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--axe", type=Path, help="Local axe-core distribution (axe.min.js)")
    parser.add_argument("--touch", action="store_true", help="Mobile viewport and touch input")
    parser.add_argument("--forced-colors", action="store_true")
    parser.add_argument("--large-text", action="store_true", help="Double root text on route sweep")
    parser.add_argument("--interact", action="store_true")
    saved = parser.add_mutually_exclusive_group()
    saved.add_argument("--compare", action="store_true")
    saved.add_argument("--record", action="store_true")
    options = parser.parse_args()
    if (options.record or options.compare) and options.engine != "chromium":
        parser.error("Pixel references use Chromium. Use --capture for WebKit.")
    if (options.record or options.compare) and (
        options.touch or options.large_text or options.forced_colors
    ):
        parser.error("Use standard pointer, text size and colors for pixel references.")
    sys.exit(asyncio.run(run(options)))
