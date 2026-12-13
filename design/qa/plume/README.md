# Elbysodic interface review

The first screen answers a different question for each visitor. Where would I write? Which scene needs my reply? Which request needs my decision? Compare [Explore](home-phone-light.webp), [Writer Desk](desk-phone-light.webp) and [Studio](studio-phone-light.webp) at the same width.

See the [component inventory and page review](component-inventory.md) for coverage, decisions and remaining gaps.

[Open the component gallery](gallery.md) to compare two states in isolation or inspect the size and timing of a control.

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

## Reading and writing review

| Level | Signal | Structure | Experience |
| --- | --- | --- | --- |
| Primitive | Which mode is active? | One [appearance selector](state-appearance-choice.webp) with a named option for each mode | A symbol and check mark show selection. Escape dismisses one menu at a time. |
| Control | Can I change this here? | The [character row](new-phone-light.webp) is a single native selector. Its portrait, summary and chevron all open the same picker. The [queue heading](queue-phone-light.webp) switches the filter and nonzero counts lead to their sections. | Keep one accessible name per control. Switching characters in the account menu changes the default character. Switching in the composer changes only this draft. |
| Component | Who wrote this, and what can I do here? | Lead with portrait, author and prose. Move the date, permalink and permitted edits below the text. [Snapshot](state-character-note.webp) shows an invitation and recent contributions. | [Reading](state-reading.webp) leads to a [footer](state-post-footer.webp) with named book and character icons. A short line identifies the active view. Check the hit area independently of the type size. Escape returns focus to Post. Arrow keys change only the current post. Portrait and name always open the profile. |
| Layout | Can I still read comfortably on a narrow screen? | The portrait rail becomes a compact byline. Brackets sit outside the text. The context drawer replaces the desktop inspector. | Check [phone](thread-phone-light.webp) and [desktop](thread-desktop-dark.webp) for wrapping, focus rings, motion preferences and usable targets. |
| View | Whose reply am I writing? | A [profile](face-phone-light.webp) leads to filtered plots or a character-specific reply. The heading and [composer](state-preview.webp) name the same character. | Formatting applies in Write. Preview preserves text. Change character and return to recover the original draft without changing the account default. |

The isolated fixture adds an open plot invitation. A hook already being plotted stays out of the post. Pixel runs give the reply badge a stable time because variable minute widths can move a whole row. Ordinary layout and accessibility runs keep real timestamps. Browser automation does not establish physical-device usability or screen reader comprehension.

## Same scene, four readers

Use the Danger Room scene in each role. Guests can switch to a timeline of the preview, open a [public character](public-character-phone-light.webp) from a portrait or name, read the character’s excerpts and get back to the same post. The profile is scoped to public cast and authors. Changing the query cannot reveal another character, a fifth post, writer ownership or a private hook.

The participating writer can edit their own post and open the full profile. The other writer (Simon) can read the same scene, visit its profiles and reply, with no edit or moderation controls. The director has moderation. The interactive walkthrough exercises all four sessions separately.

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

The layout sweep resizes pages across 320, 390, 820, 844 and 1440 CSS pixels. Reviewing the rerenders exposed a WebKit legend that retained its previous width, a nested border color mix that crashed the mobile drawer, a squeezed save icon, overflowing guidebook and location content, and undersized native selects. Keep device testing, assistive technology, unusually long community content and real network interruptions in the release review. A browser viewport cannot certify those conditions.

## Mobile and accessibility review

### Text, controls and icons

* **Structure** — Give links inside sentences an underline. Show the active character once. Keep “Reply as” as the native selector’s accessible name. Use the same focus treatment for buttons and links.
* **Experience** — Deepen quiet text and the ribbon on paper. Over photography, keep the light ribbon and put status text on a dark backing. Use the theme tokens for focus rings and honor reduced motion.
* **Signal** — A reader following a credit needs to distinguish links without color. A writer choosing a face needs its name, including when the field has focus. Visitors need a recognizable home link on every background.

### Search, cast picker and scene controls

* **Structure** — Keep submit, clear and dismiss separate because they have different effects. A single combobox owns the cast options and active suggestion. One status region announces carousel and queue changes.
* **Experience** — Keep the writer in the field while moving between suggestions. A selected option, keyboard outline and spoken result give feedback without an extra panel. Forced colors retain system outlines and native selects.
* **Signal** — When results open, a writer needs the highlighted name before confirming. When filtering, the selected filter and remaining count matter. A failed form needs its error announced.

### Header, menus and panels

* **Signal** — Visitors need Explore, theme and sign-in. Writers need the realm, desk and identity. Directors also need Studio. The compact Desk link keeps its full accessible name and the switcher retains the realm mark.
* **Structure** — Size navigation to available text space. Let tab links scroll as whole items. Give drawer labels room to wrap and menus their own vertical scrolling.
* **Experience** — The high-contrast mark anchors the row. Escape restores the opener and tabbing away from a nonmodal panel uncovers the next focus target. The theme picker stays native on narrow screens.

### Reading, writing and directing

* **Structure** — Group each poster and scene’s metadata with its content. Use ordered items for lore and named rows and cells for claim maintenance. Preserve the draft through preview.
* **Experience** — Keep titles distinct from actions, preserve the reading column, and let enlarged text reflow in Explore, reviews and board previews. Validate muted text and status colors on the actual saved palette.
* **Signal** — A reader needs the order of events. A writer needs the posting identity and draft status. Directors need the claim name beside each edit action and the effect of a palette change before saving.

### Running the accessibility checks

Use a trusted local copy of axe-core. The script injects it only into the isolated browser fixture. Run these commands in sequence.

```sh
npm install --prefix /tmp/elbysodic-qa --ignore-scripts --no-audit --no-fund axe-core@4.11.1
AXE=/tmp/elbysodic-qa/node_modules/axe-core/axe.min.js
uv run python -X gil=1 scripts/visual_qa.py --touch --interact --sizes phone --axe "$AXE" --out var/axe-phone
uv run python -X gil=1 scripts/visual_qa.py --sizes desktop --axe "$AXE" --out var/axe-desktop
uv run python -X gil=1 scripts/visual_qa.py --engine webkit --touch --interact --sizes compact phone landscape --out var/touch
uv run python -X gil=1 scripts/visual_qa.py --large-text --sizes compact phone tablet desktop --themes light --out var/large
uv run python -X gil=1 scripts/visual_qa.py --forced-colors --interact --sizes phone desktop --themes light --out var/forced
```

The axe sweep includes WCAG A and AA rules through 2.2 and best practices. It fails on reported violations. Review artwork, reading order, focus visibility and spoken output manually. The large-text sweep doubles the root font size on each route. It does not simulate browser zoom or change the reference images.
