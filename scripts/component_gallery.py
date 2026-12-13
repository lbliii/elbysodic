"""Build the public component gallery from disposable fixtures only.

Run with the visual QA extras installed. No hosted URL, tenant or user data
is accepted. The browser parses server responses before enhancement.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import tomllib
from pathlib import Path

from kida import Environment, FileSystemLoader
from playwright.async_api import async_playwright
from plume import Page
from visual_qa import BASE, ROOT, demo, login

from elbysodic.web.writer_views import sample_preview

WEB = ROOT / "src/elbysodic/web"
GALLERY = WEB / "static/gallery"

# Each sample is a deliberately bounded fragment. Never export a whole page.
FRAGMENTS = {
    "post": ("thread", ".elbysodic-post-shell"),
    "guest": ("preview", ".elbysodic-post-shell"),
    "outside": ("outside-thread", ".elbysodic-post-shell"),
    "admin": ("admin-thread", ".elbysodic-post-shell"),
    "moderation": (
        "admin-thread",
        "details:has(> summary #scene-context-docked-thread-staff-controls)",
    ),
    "scene": ("thread", ".elbysodic-thread-stage"),
    "publicScene": ("preview", ".elbysodic-thread-stage"),
    "context": ("thread", ".elbysodic-scene-grounding"),
    "filtered": ("filtered", ".elbysodic-queue-focus"),
    "activity": ("thread", ".elbysodic-scene-activity-row"),
    "composer": ("thread", "#reply-composer"),
    "profile": ("face", ".elbysodic-profile-hero"),
    "traits": ("face", ".rb-character-traits"),
    "publicProfile": ("public-character", ".elbysodic-profile-hero"),
    "roster": ("roster", ".elbysodic-roster-card"),
    "member": ("people", ".elbysodic-member-card"),
    "wanted": ("wanted", ".elbysodic-wanted-card-shell"),
    "hook": ("face", ".elbysodic-wanted-card-shell"),
    "message": ("room", ".elbysodic-room-message"),
    "claim": ("claims", ".elbysodic-claim-record"),
    "lenses": ("claims", ".elbysodic-claim-lenses"),
    "application": ("review", ".elbysodic-application-card"),
    "invite": ("ad", ".elbysodic-wanted-detail"),
    "guide": ("guide", ".rb-mast"),
    "material": ("world", ".elbysodic-world-guide-card-shell"),
    "event": ("world", ".elbysodic-current-event-card"),
    "board": ("board", ".elbysodic-board-stage"),
    "place": ("places", ".elbysodic-board-poster"),
    "community": ("community", ".elbysodic-community-row"),
    "thread": ("board", ".elbysodic-thread-card-shell"),
    "queue": ("queue", ".elbysodic-queue-focus"),
    "tabs": ("desk", ".rb-room-tabs"),
    "desk": ("desk", ".rb-queue"),
    "resume": ("desk", ".elbysodic-continue__card"),
    "alert": ("inbox", ".elbysodic-notification-card"),
    "empty": ("applications", ".elbysodic-empty-policy"),
    "task": ("studio", ".rb-task:has(details)"),
    "studio": ("studio", ".rb-mast"),
    "edit": ("intake", ".rb-edit-row:has([name=claim_type_id])"),
    "field": ("intake", ".rb-edit-row:has([name=field_id])"),
    "placement": ("boards", ".elbysodic-board-taxonomy-row"),
    "palette": ("appearance", ".elbysodic-theme-token-field:has([name=theme_light_accent])"),
    "art": ("artifacts", ".elbysodic-interaction-card"),
    "choice": ("quiz", ".elbysodic-interaction-question"),
    "login": ("login", ".rb-login"),
    "search": ("search", ".elbysodic-scoped-search"),
    "result": ("search", ".elbysodic-search-result"),
    "noMatch": ("empty-search", ".elbysodic-search-empty"),
    "explore": ("catalog", ".elbysodic-network-filter-drawer"),
    "catalog": ("catalog", ".elbysodic-network-card"),
    "feature": ("home", ".rb-feature"),
    "realm": ("public", ".rb-realm"),
    "cast": ("public", ".rb-ensemble"),
    "sample": ("public", ".elbysodic-realm-scene-row"),
    "appearance": ("home", ".rb-appearance"),
    "nav": ("home", ".rb-header"),
    "guidePanel": ("thread", "#ribbon-search"),
    "guideButton": ("thread", "button[data-reference-guide]"),
    "crumbs": ("board", ".eb-breadcrumbs"),
    "facet": ("board", ".elbysodic-facet-pills"),
    "faces": ("queue", ".eb-avatar-stack"),
    "tooltip": ("queue", ".eb-tooltip"),
}


def sources() -> dict[str, list[str]]:
    api = {}
    for path in sorted((WEB / "views").glob("*.plume")):
        data = tomllib.loads(path.read_text().split("@data")[1].split("@layout")[0])
        api[path.name] = [f"{k} · {v['type']}" for k, v in data.items() if v.get("input")]
    for path in sorted((WEB / "pages/_components").glob("*.html")):
        api[path.name] = [
            " ".join(signature.split())
            for signature in re.findall(r"{%\s*def\s+(.+?)\s*%}", path.read_text(), re.S)
        ]
    return api


def fingerprint() -> str:
    digest = hashlib.sha256()
    for directory in ("views", "pages"):
        for path in sorted((WEB / directory).rglob("*")):
            if path.suffix in {".plume", ".html"}:
                digest.update(path.read_bytes())
    digest.update(Path(__file__).read_bytes())
    digest.update((WEB / "static/icons/sidebar.svg").read_bytes())
    return digest.hexdigest()


EXTRACT = """([markup, selectors])=>{
 const html=new DOMParser().parseFromString(markup,'text/html'),out={};
 for(const [key,sel] of Object.entries(selectors)){
    const node=html.querySelector(sel)?.cloneNode(true);
    if(!node){out[key]=null;continue}
    for(const e of node.querySelectorAll('script,style,iframe,object,embed,input[type=hidden],noscript,link'))e.remove();
    if(key==='context')node.querySelectorAll('form,template,.elbysodic-management-disclosure').forEach(e=>e.remove());
    if(key==='login')node.querySelectorAll('p:has(code)').forEach(e=>e.remove());
    for(const e of [node,...node.querySelectorAll('*')]){
       for(const a of [...e.attributes]){
          const n=a.name;
          if(/^(on|hx-|nonce|action|formaction|target|ping|srcset|data-save|data-realm|data-elbysodic-)/.test(n)
             || (key!=='composer' && /^(x-|:|@)/.test(n)))e.removeAttribute(n);
       }
       if(e.matches('a')){e.dataset.to=e.getAttribute('href')||''; e.setAttribute('href','#')}
       if(e.matches('input[type=password],input[type=email]')){e.disabled=true;e.removeAttribute('value')}
       if(e.matches('img'))e.loading='eager';
       if(e.matches('time'))e.dateTime='2026-05-11T19:00:00Z';
    }
    out[key]=node.outerHTML;
    if(key==='composer'){
       const {characters,selectedCharacterId}=JSON.parse(html.querySelector('#reply-composer-config').textContent);
       out.config={characters,selectedCharacterId};
    }
 }
 return out;
}"""


async def build() -> None:
    fragments = {}
    with demo() as routes:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            for role, urls in routes.items():
                page = await browser.new_page(ignore_https_errors=True)
                await login(page, role)
                for name, url in urls.items():
                    selectors = {k: s for k, (route, s) in FRAGMENTS.items() if route == name}
                    if not selectors:
                        continue
                    response = await page.request.get(BASE + url)
                    if response.status != 200:
                        raise RuntimeError(name)
                    fragments.update(
                        await page.evaluate(EXTRACT, [await response.text(), selectors])
                    )
                await page.close()
            await browser.close()
    missing = [k for k in FRAGMENTS if not fragments.get(k)]
    if missing:
        raise ValueError(missing)
    for key, html in fragments.items():
        if isinstance(html, str):
            html = re.sub(
                r"(Today|Yesterday|[A-Z][a-z]{2} \d+, \d{4}), \d+:\d+ [AP]M", "May 11, 7 PM", html
            )
            fragments[key] = re.sub(r">\s+<", "><", html).strip()
    env = Environment(loader=FileSystemLoader(str(WEB / "pages")))
    fragments["limit"] = env.get_template("_components/_rate_limited.html").render(retry_after=30)
    fragments["badges"] = env.from_string(
        """
        {% from "_components/ribbon.html" import badge %}
        <div class="eb-cluster">
        {% for name, tone in [("Draft","neutral"),("Watching","info"),("Accepted","success"),("Revision requested","warning"),("Closed","muted")] %}
        {{ badge(name,tone) }}{% end %}</div>""",
        name="gallery-badges",
    ).render()
    fragments["staff"] = env.from_string(
        """
        {% from "_components/director_controls.html" import director_context_panel, director_action_menu %}
        {% call director_context_panel("Staff", "Scene permissions", "Only invited writers can reply.") %}
        {% call director_action_menu("Manage") %}
        <button type="button" class="eb-btn">Edit cast</button>
        <button type="button" class="eb-btn eb-btn--danger">Lock scene</button>
        {% end %}{% end %}""",
        name="gallery-staff",
    ).render()
    provider_example = env.from_string(
        """
        {% from "_components/agent_providers.html" import agent_providers %}
        {{ agent_providers(providers, drafts=drafts) }}""",
        name="gallery-agent-providers",
    )
    for key in ("providers", "draftProviders", "listedProviders"):
        drafts = key == "draftProviders"
        markup = provider_example.render(
            drafts=drafts,
            providers={
                "claude": "#",
                "listing": "#" if key == "listedProviders" else "",
                "package": "#",
                "plugins": "#",
                "filename": "elbysodic-drafts.zip" if drafts else "elbysodic.zip",
            },
        )
        fragments[key] = re.sub(r' (?:hx-boost|target|download)="[^"]*"', "", markup)
    fragments["sampleRealm"] = str(sample_preview())
    fragments["opening"] = Page.load(WEB / "views/opening.plume").render(
        {
            "heading": "The first story is still unwritten.",
            "summary": "Explore a sample realm while submissions are closed.",
            "kicker": "Explore",
            "anonymous": True,
        }
    )
    fragments["opening"] = fragments["opening"].replace(' hx-boost="false"', "")
    raw = json.dumps(fragments, ensure_ascii=False)
    if match := re.search(
        r"(csrf|nonce=|idempotency|draft_token|@example\.|/invite/|<script|https?://(?!www.w3.org))",
        raw,
        re.I,
    ):
        raise ValueError(
            (match[0], [k for k, v in fragments.items() if match[0].lower() in str(v).lower()])
        )
    sprite = (WEB / "static/icons/sidebar.svg").read_text()
    data = {
        "source": fingerprint(),
        "api": sources(),
        "fragments": fragments,
        "icons": re.findall('id="elbysodic-icon-([^"]+)"', sprite),
    }
    (GALLERY / "fixtures.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    asyncio.run(build())
