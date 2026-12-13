# Component gallery

[Open the gallery on staging](https://elbysodic-staging.up.railway.app/elbysodic-static/gallery/index.html) · [Compare Post and Snapshot](https://elbysodic-staging.up.railway.app/elbysodic-static/gallery/index.html#post/post/post.note) · [Compare guest and admin](https://elbysodic-staging.up.railway.app/elbysodic-static/gallery/index.html#roles/guest/admin)

Use the gallery to decide what a reader, writer or director needs to notice first. The first screen pairs the actual character portrait and writing with the post controls below it. The reference is the live reading room. A grid of unrelated controls gives little evidence about whether a button competes with a story.

## Review a change

1. Press `/` to find a component by name, state, input or template helper. On a phone open the menu. Choose a starting state and exercise the sample itself.
2. Select **Compare** to keep the current example and change a second one independently. Copy the URL to share the two starting states. Edits, theme, inspection and focus stay local.
3. Use **Inspect** and hover, press or focus an element. The readout shows its current target dimensions, text size and first computed CSS transition duration. A child animation or native popover can have a different duration.
4. Try phone width, both themes and reduced motion. The phone control changes layout width. Use the touch test for pointer behavior. **Reset** rebuilds the selected examples.
5. Open **Component contract** for state presets and the source files, typed Plume inputs and Kida signatures for the family. The section links related helpers, including some that only appear on full pages.

## Scene guide

[Try the guide](https://elbysodic-staging.up.railway.app/elbysodic-static/gallery/index.html#references) or compare [the index](state-reference-list.webp) and [a character](state-reference-writer.webp). The gallery runs the production panel with offline samples. In a realm, focus an eligible link and press Alt+Enter. Enter alone follows the link.

| Level | Structure | Experience | Signal |
| --- | --- | --- | --- |
| Primitive | One named button with an independent hit target | Preserve ordinary links when scripting is unavailable. | Muted ink at rest. Visible focus and link color on hover. |
| Component | A linked title, optional status and adjacent actions share one row. | Back restores the chosen row. Escape dismisses. | Text carries status. The reveal respects reduced motion. |
| Layout | The search popover hosts one index and one detail. | Keep the draft and reading position on the underlying page. | Portraits support names. An absent image leaves no placeholder. |
| View | Reader, reply box and Studio share the panel. | Guest scene details come from the public preview. Member responses reuse authorized page reads. | Retry and full-page navigation are separate choices. |

Exercise a network failure, back during loading, successful retry and keyboard dismissal. Never replay a submission when delivery is uncertain. In Studio, preview a change and remove it without saving. The source library reopens with the item focused.

## Scope

The gallery is a public, unlisted, no-index static review tool within the existing static prefix. No user menu or routing change is needed. It reads a checked-in bundle of disposable demo content and uses the shipped styles, icon sprite, shell, composer and Alpine version. It accepts no tenant, credential, HTML, account or remote URL. Every preview has separate in-memory storage. Submission is prevented and its document disallows form destinations and connections. Login fields are disabled. Follow application links on staging for real navigation or service behavior.

The preset numbers describe representative examples. The source index includes every shared Kida file and Plume view. It does not imply that every helper, combination of options, staff permission, server failure or transition has an isolated fixture. The API listings show caller signatures. Nested data definitions and slot markup remain in the linked source.

| Family | Real behavior | Preview boundary |
| --- | --- | --- |
| Reading | Post switch, local keyboard navigation, focus, disclosures and public versus member markup | The four roles use separate renders. Admin moderation is shown adjacent for comparison. Edited, missing-image and treatment variants are local overrides. |
| Writing | Character picker, formatting, per-character draft behavior and preview | No mention service or publishing. Save, retry, unavailable storage and read receipts exercise local outcomes. |
| Characters and discovery | Linked portraits, traits, cards, cast popovers, lists and inputs | Navigation maps to related examples or reports the intended link. Search has one local match. |
| Studio | Task details, board placement, application editors, controls and native constraints | Changes are disposable. A real policy decision, validation response or persisted edit requires route testing. |
| Foundations | Actual tokens, sprite, controls, hover and keyboard states | Pinned pointer states replay the matching shared rules. Timing samples demonstrate theme values. Contrast readouts are relative to the base surface, not proof of accessibility over art. |

## Design review

| Level | Structure | Experience | Signal |
| --- | --- | --- | --- |
| Primitive | Named controls use existing glyphs. Keep a word where meaning is ambiguous. | Thin ink, visible selection and independent focus share theme tokens. Retain touch targets and respect reduced motion. | A reviewer inspecting a tap needs dimensions and timing only while Inspect is enabled. |
| Component | The two buttons of `.rb-switch` in `views/panel_switch.plume` are one local choice. Profile links remain separate destinations. | The selected mark changes immediately. The 180 ms reveal identifies new context. No movement is required to read the result. | Readers can inspect one author without disturbing the next post. Editors see permitted controls. No remote pending state exists for a local toggle. |
| Layout | One specimen by default. Compare adds an independent instance and a single second selector. | The reading typeface leads. A quiet rule separates the example from notes. Two narrow examples stack vertically. | Compare preserves the writer’s current draft. Reset discards local changes. The contract remains collapsed until requested. |
| View | One searchable list, one primary example and next / previous navigation. | Support dark and light palettes without a second brand system. Keep color for links, focus and state. | A reviewer can bookmark a pair, recover from no matches and share a starting point without sharing entered text. |

**Contract verdict — built.** The post switch takes a group label and two names defaulting to Post and Snapshot. It has no HTML slots. Its two sibling panels belong to the containing post. Missing enhancement leaves the story visible. Left and Right, Home and End, Up and Escape are documented in [Plume](../../../PLUME.md). Native focus, selection, disabled handling and independent panels are implemented. The 16-pixel SVG dimensions still provide literal fallback sizes. Screen reader usability and symbol recognition with new readers remain open. The same caution applies to the wider catalogue.

## Refresh and verify

With the visual QA dependencies installed, run these separately from the repository root. Each command owns a temporary production-mode demo on loopback port 8001 and releases it on exit.

```sh
uv run python -X gil=1 scripts/component_gallery.py
uv run pytest tests/test_component_gallery.py
uv run python -X gil=1 scripts/gallery_qa.py
uv run python -X gil=1 scripts/gallery_qa.py --engine webkit
uv run python -X gil=1 scripts/gallery_qa.py --axe "$AXE"
```

After template changes refresh the bundle and review the generated diff. Source digests catch stale fixtures, including changes in the shared template tree. Update `catalog.js` to register examples and state labels. Keep live requests out of `specimen.js`. Run the [full page checks](README.md) for integration changes. Automated browsers do not replace physical-device or screen-reader review.

## Draft recovery

The shared composer feedback in replies, opening posts and edits reads the selected character’s draft state and word count. Idle, saved locally and restored use polite status text. A failed write keeps the current text in this tab, warns before leaving and reveals **Retry save** and **Copy draft**. Copy uses the clipboard only on request. A competing edit requires reviewing the stored text before explicit replacement. A change during review requires another decision. A successful retry returns focus to the status. The composer uses shared buttons and theme tokens, with no sound or vibration.

Run the disposable browser check with `python scripts/draft_qa.py`. To include a virtual reader, bundle `import {virtual} from "@guidepup/virtual-screen-reader"; window.testReader=virtual` for the browser and pass the local bundle with `--reader`. The test uses the reader only on synthetic fixtures. This is a recovery aid for one browser. Clearing storage or closing a tab with unsaved changes can still lose text.
