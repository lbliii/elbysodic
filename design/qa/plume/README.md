# Elbysodic interface review

The first screen answers a different question for each visitor. Where would I write? Which scene needs my reply? Which request needs my decision? Compare [Explore](home-phone-light.webp), [Writer Desk](desk-phone-light.webp) and [Studio](studio-phone-light.webp) at the same width.

## Structure

* The realm poster and premise carry the first five seconds on Explore. A named cast member opens a profile. The scene and its writer take priority once someone starts reading. A generic dashboard of equally weighted counts would bury both.
* Keep the next action close to the relevant text. On the desk, a queue filter changes the scene list. In Studio, a request links to its review. Secondary details live in menus, drawers and the desktop inspector. Long menus scroll inside their panel.
* A single Plume search form owns the label, query, submit action and optional clear link. Its inputs include the scope and the claims status. Full realm names replace abbreviated badges. Repeated controls use the same hit area, corner shape, type, focus and disabled states.

## Experience

* Use editorial titles for the realm, face and scene. Keep form labels, section navigation and dates quiet. The reading column stays clear of operational controls. Tabs move sideways on small screens while the document stays within the viewport.
* The shared token file supplies light, dark and system colors. A director can preview either palette while editing the hex value or swatch. The server derives ink for accent fills and adjusts link contrast separately. Check the actual post and role card whenever artwork or a palette changes.
* Search takes focus on open. Escape returns to the trigger. Reply preview preserves the draft. The mobile scene drawer and desktop inspector expose the same context. Reduced motion keeps feedback immediate. Review [search](state-finder.webp), [draft preview](state-preview.webp), [inspector](state-inspector.webp) and [palette](state-palette.webp).

## Signals and limits

| Actor | State | What stays visible | What can wait |
| --- | --- | --- | --- |
| Visitor | Choosing a realm | Premise, access, open calls | Member queues |
| Writer | Needs reply | Face, scene, unread position, reply | Context, cast details, other scenes |
| Writer | No matches | Scope, current query, recovery | Unrelated results |
| Director | Reviewing requests | Applicant, role, next action | Palette and board tools |
| Director | Editing a palette | Selected mode, hex, swatch, preview | Other mode and saved health report |

The checks cover the seeded visitor, writer and director paths in `scripts/visual_qa.py`. They inspect visible headings, control names and sizes, alignment on shared rows, page width, expanded panels, loaded images and script errors. Interactions exercise login failure, saved realms, navigation, filters, keyboard focus, searches, cast selection, scene tools, preview and a saved palette including isolation from the network. A failed comparison writes the actual view and its difference image under the output directory.

The reference images cover selected desktop dark and phone light views and opened states. They use Chromium on macOS, local fonts, reduced motion and seeded artwork. Timestamps in selected components are hidden. Seeded wanted ads share an update time so their sort order is stable. The active room tab stays visible when the page resizes. A change in more than 0.4% of pixels at a luminance difference of at least 32 triggers review. Browser and font upgrades can require review too.

## Reproduce

Run from the repository root with the project Python and a free loopback port 8001. The process generates a short-lived local certificate and an isolated SQLite database. All role sessions and edits stay local.

```sh
uv sync --locked
uv run playwright install chromium webkit
uv run poe visual-qa
uv run python -X gil=1 scripts/visual_qa.py --interact --compare --themes dark light system-dark system-light
uv run python -X gil=1 scripts/visual_qa.py --engine webkit --interact --out var/visual-webkit
```

Inspect `report.json` under `var/visual-qa` or the chosen output directory. Use `--capture` with `--only desk thread studio` to inspect full pages. To update approved references, run `uv run python -X gil=1 scripts/visual_qa.py --interact --record --sizes phone desktop`, inspect the changed images and rerun the comparison.

The layout sweep resizes pages across 320, 390, 820 and 1440 CSS pixels. Reviewing the rerenders exposed a WebKit legend that retained its previous width, a nested border color mix that crashed the mobile drawer, a squeezed save icon, overflowing guidebook and location content, and undersized native selects. Keep device testing, assistive technology, unusually long community content and real network interruptions in the release review. A browser viewport cannot certify those conditions.
