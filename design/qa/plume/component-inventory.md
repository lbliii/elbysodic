# Component inventory and page review

**Verdict — strong reading and writing interactions, uneven reuse across workflows.** A reader can switch one post to its character’s recent scenes, inspect a hook and return without losing a reply draft. Building a new list still requires a developer to decide how to compose the title, metadata, counters, link and optional actions. That second decision keeps producing different answers.

The simplicity has two sources. The quiet reading surface is deliberate. The repeated button rows came from using the same general purpose action for navigation, inspection and submission. Plume owns the workspace and several typed views. Kida supplies form and list slots. Three class families still style actions, `eb-`, `elbysodic-` and `rb-`. A shared palette alone cannot determine which action matters. The app decides how to assemble these controls. Plume already supports the richer post interaction.

The [interactive component gallery](gallery.md) adds isolated examples and a searchable source index to this page review.

## What a reader sees

[Read the post](state-reading.webp) · [Reach its footer](state-post-footer.webp) · [Inspect the snapshot](state-character-note.webp) · [Open the profile](public-character-phone-light.webp)

| Layer | Current maturity | Evidence | Next gap |
| --- | --- | --- | --- |
| Color, type, spacing, motion | Shared | The theme entry point loads 23 style sheets. Tokens set focus, type, ink, control sizes and marker thickness. | Family rules still override one another. Retire duplicate selectors when moving each family. |
| Primitives | Shared, multiple spellings | A named icon action, secondary link, primary submit, selected marker, native summary and picker support keyboard and touch. | Make emphasis explicit on one action API. Keep danger, errors and decisions legible. |
| Reading and writing | Integrated | Profile links, independent two-panel posts, public timeline, role-aware editing, cast suggestions, per-character drafts and preview work together. | The snapshot symbol needs a findability study with new readers. Retain titles and accessible names. |
| Lists and context | Partial | Inbox, roster, scene queues and Studio now use titles or counts as destinations. The inbox still posts a checked form to mark an item read. | Extract a common row with linked title, optional status, metadata and explicit permission slot. Do not nest actions inside a clickable card. |
| Editors and feedback | Partial | Inline errors, save guards, empty states, native disclosures, preview and palette controls exist. | Standardize pending, retry, stale data and long-content fixtures per family. Prioritize recovery of unsaved edits after a failed submission. |
| Coverage | Page-led | The route exercise records roles, panels, viewports, themes and interaction states. | A page snapshot cannot guarantee every isolated state. Extend the gallery when an interaction or fallback lacks an isolated example. |

## Hierarchy decisions

| Level | Structure and task | Experience | Signal and disclosure |
| --- | --- | --- | --- |
| Primitive | A common operation can use one named glyph. Decisions keep words. | Thin ink, clear focus, larger touch target. Limit motion to feedback and respect reduced motion. | Search keeps its field label. Clear appears for a query. Selection has a visible rule independent of color. |
| Component | Put author and prose first. Group date, permalink, revisions, view and edit underneath. | Keep the footer in reach across height changes. The portrait and name lead directly to the profile. | Guests get the public timeline. Members get permitted activity. Editing follows server permissions. Without enhancement the post remains readable. |
| Section | Make the item itself open the destination. Keep distinct actions separate. | Use typography and space before outlining another container. Preserve text contrast over art. | A nonzero count can open its work. A zero remains a fact. Staff can expand task details. A form error stays visible. |
| Page | Lead with one current task. Put optional work beside the relevant field. | Art leads discovery, prose leads reading, pending decisions lead moderation. | Search filters, optional quizzes, style preview and Blueprint import wait for intent. Reopen editors for returned state or a targeted link. |
| Cross-page | Preserve identity, scope, route and draft across view changes. | Shared navigation stays quieter than the page title. A narrow screen replaces the wide inspector with context on demand. | Switching the composer affects this draft. Switching the account identity changes the default. Returning from a public profile restores the source post. |

## Page ledger

64 seeded page and role cases, compared at 390 CSS pixels in light mode. **Controls** counts visible links, buttons, summaries and form widgets across the document including navigation, before opening disclosures. **Filled** counts visible links, summaries and buttons in the main content with a nontransparent background, including linked art. **Closed** counts visible collapsed summaries in the main content. These two columns describe the current render. The counts flag screens to inspect and carry no target. Cases repeat some routes.

The thread retains its actions while moving them below the story. Four identical Open buttons in the seeded inbox became four named titles. The roster’s optional post editor accounts for much of its smaller initial footprint. Intake fell from 84 to 27 visible controls. Each claim or field shows its name and status until selected. Board structure still has the most controls, even with individual placement editors closed. Review grouping by parent and separating the spotlight library next.

Case names match `scripts/visual_qa.py`. In Controls an arrow compares the previous and current render. Equal counts are shown once. The priority column is a design decision, independent of the count.

| Role | Case | Lead first | Secondary or on demand | Controls | Filled | Closed |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Guest | home | Realm premise and art | Cast, samples and saved realms | 47 | 3 | 0 |
| Guest | catalog | Query, results or recovery | Browse by fit beside search | 85 | 40 | 13 |
| Guest | results | Query, results or recovery | Browse by fit beside search | 20 | 7 | 2 |
| Guest | empty-catalog | Query, results or recovery | Browse by fit beside search | 14 | 4 | 1 |
| Guest | global | Matching realms | Revise query | 9 | 1 | 0 |
| Guest | login | Credentials and sign in | Keep rejection next to form | 10 | 1 | 0 |
| Guest | access | Access terms and admission | Identity and next step | 15 | 1 | 0 |
| Guest | public | Realm identity and invitation | Public cast, scene and guide | 30 | 3 | 0 |
| Guest | preview | Public story | Footer timeline and profile links | 22 | 1 | 0 |
| Guest | public-character | Character identity | Return to originating post | 11 | 1 | 0 |
| Guest | guide | Public guide | Browse material | 14 | 0 | 0 |
| Guest | recovery | Missing content | Return to a valid destination | 2 | 2 | 0 |
| Guest | other | Realm identity and invitation | Public cast, scene and guide | 29 | 3 | 0 |
| Guest | harbor | Realm identity and invitation | Public cast, scene and guide | 29 | 3 | 0 |
| Guest | invite | Access terms and admission | Identity and next step | 13 | 1 | 0 |
| Writer | realm | Realm and current story | Places, cast and navigation | 33 | 4 | 0 |
| Writer | desk | Work awaiting a reply | Activity and shortcuts | 33 | 4 | 0 |
| Writer | queue | Scenes for selected character | Filter by heading, jump by count | 57 | 1 | 2 |
| Writer | filtered | Scenes for selected character | Filter by heading, jump by count | 57 | 1 | 2 |
| Writer | inbox | Notification title | Actor, date, snippet and bulk read | 21 | 0 | 0 |
| Writer | people | Writer identity | Characters and recent activity | 39 | 6 | 0 |
| Writer | member | Writer identity | Characters and recent activity | 92 | 6 | 0 |
| Writer | roster | Character and story | Scene counts, optional post styling | 53 → 38 | 4 | 1 |
| Writer | face | Identity and status | Linked traits, plotter, permitted editing | 79 | 2 | 2 |
| Writer | hook | Plot invitation | Response and linked character | 13 | 1 | 1 |
| Writer | claims | Availability or no match | Search, status and eligibility help | 24 → 25 | 0 | 1 |
| Writer | claimed | Availability or no match | Search, status and eligibility help | 22 → 23 | 0 | 1 |
| Writer | empty-claims | Availability or no match | Search, status and eligibility help | 20 → 21 | 0 | 1 |
| Writer | plot | Planning conversation | Linked hook and participants | 20 → 19 | 2 | 0 |
| Writer | room | Planning conversation | Linked hook and participants | 32 | 5 | 0 |
| Writer | discovery | Potential connections | Filter by facets | 29 | 5 | 1 |
| Writer | casting | Role and story invitation | Conditions and application | 21 | 4 | 0 |
| Writer | wanted | Role and story invitation | Conditions and application | 29 | 3 | 0 |
| Writer | ad | Role and story invitation | Conditions and application | 24 | 3 | 1 |
| Writer | applications | Submission and status | History and next decision | 17 | 0 | 0 |
| Writer | apply | Name, concept and required fields | Guide, optional quiz and after approval | 41 → 39 | 1 | 2 |
| Writer | application | Submission and status | History and next decision | 16 | 5 | 0 |
| Writer | world | World material | Related places and entries | 20 | 0 | 0 |
| Writer | lore | World material | Related places and entries | 68 | 3 | 0 |
| Writer | places | Place or conversation | Recent activity and scene links | 46 | 11 | 0 |
| Writer | community | Place or conversation | Recent activity and scene links | 45 | 4 | 0 |
| Writer | board | Place or conversation | Recent activity and scene links | 54 | 1 | 0 |
| Writer | new | Posting identity and opening | Cast, formatting and preview | 20 | 1 | 1 |
| Writer | thread | Character and prose | Footer, snapshot, edit and reply | 39 | 2 | 0 |
| Writer | edit | Current text or revision | Save or return | 21 | 2 | 0 |
| Writer | history | Current text or revision | Save or return | 11 | 0 | 0 |
| Writer | artifacts | Activity and question | Options and outcome | 9 | 1 | 0 |
| Writer | quiz | Activity and question | Options and outcome | 15 | 1 | 0 |
| Writer | search | Match or recovery | Change query | 12 | 1 | 0 |
| Writer | empty-search | Match or recovery | Change query | 12 | 0 | 0 |
| Writer | identity | Account and active identity | Other characters | 10 | 1 | 0 |
| Other writer | outside-thread | Read and assess participation | Participation options allowed by this scene | 38 | 2 | 0 |
| Admin | admin-thread | Read the scene | Moderation and authorized edits | 40 | 2 | 0 |
| Admin | studio | Pending decisions | Linked task title and details | 30 | 1 | 5 |
| Admin | boards | Board structure | Individual board configuration | 235 | 2 | 23 |
| Admin | appearance | Palette and preview | Alternate mode and saving | 119 | 5 | 0 |
| Admin | content | World content | Item editors | 33 → 28 | 1 | 0 |
| Admin | launch | Readiness | Resolve blockers before opening | 39 | 6 | 0 |
| Admin | intake | Claim types and field names | Edit one row or preview a Blueprint | 84 → 27 | 0 | 9 |
| Admin | manage | Board structure | Individual board configuration | 34 | 1 | 0 |
| Admin | profile | Public listing | Discovery settings | 43 | 7 | 1 |
| Admin | review | Application or access decision | Evidence and permitted actions | 23 → 24 | 2 | 0 |
| Admin | operations | Operational work | Individual queues | 30 | 1 | 5 |
| Admin | request | Application or access decision | Evidence and permitted actions | 20 | 2 | 0 |

## Source index

The application has 18 Plume view files and 20 shared template files containing 114 named helpers. Another 47 definitions remain local to 20 shell or route templates. These are source units with different responsibilities, not interchangeable widgets. The 44 page templates include the development persona selector, which is excluded from the deployed review.

### Plume views

* **Shell and navigation** — [workspace.plume](../../../src/elbysodic/web/views/workspace.plume), [navigation.plume](../../../src/elbysodic/web/views/navigation.plume), [login.plume](../../../src/elbysodic/web/views/login.plume), [search.plume](../../../src/elbysodic/web/views/search.plume)
* **Discovery and entry** — [home.plume](../../../src/elbysodic/web/views/home.plume), [preview.plume](../../../src/elbysodic/web/views/preview.plume), [opening.plume](../../../src/elbysodic/web/views/opening.plume), [realm.plume](../../../src/elbysodic/web/views/realm.plume), [public_character.plume](../../../src/elbysodic/web/views/public_character.plume), [guide.plume](../../../src/elbysodic/web/views/guide.plume)
* **Writing and reading** — [desk.plume](../../../src/elbysodic/web/views/desk.plume), [board.plume](../../../src/elbysodic/web/views/board.plume), [scene.plume](../../../src/elbysodic/web/views/scene.plume), [post.plume](../../../src/elbysodic/web/views/post.plume), [panel_switch.plume](../../../src/elbysodic/web/views/panel_switch.plume), [composer.plume](../../../src/elbysodic/web/views/composer.plume)
* **Administration** — [studio.plume](../../../src/elbysodic/web/views/studio.plume), [tasks.plume](../../../src/elbysodic/web/views/tasks.plume)

### Shared Kida templates

| Template | Definitions |
| --- | --- |
| _rate_limited.html | Response fragment |
| access.html | `product_identity`, `access_account_notice` |
| boards.html | `board_media_image`, `board_media_classes`, `board_poster`, `board_latest`, `subboard_strip`, `board_stat_row`, `board_signal`, `community_board_icon`, `community_board_row`, `subboard_card` |
| character_picker.html | `character_picker`, `character_options` |
| composer.html | `composer_view_toggle`, `composer_toolbar`, `draft_feedback` |
| director_controls.html | `director_context_panel`, `director_action_menu` |
| facets.html | `facet_pills`, `facet_filter_link`, `character_traits` |
| icons.html | `icon`, `icon_counter` |
| network_catalog.html | `program_summary`, `compact_link_action`, `program_card` |
| plot_hooks.html | `plot_hook_card` |
| post_style_preview.html | `post_style_preview` |
| posts.html | `post_frame` |
| realm_gateway.html | `gateway_action`, `gateway_section_header`, `gateway_section`, `gateway_premise_stage`, `gateway_signal_band`, `gateway_continuation`, `gateway_account_status`, `gateway_scene_hubs`, `gateway_scene_previews`, `gateway_lore`, `gateway_wanted`, `realm_gateway_home` |
| ribbon.html | `container`, `stack`, `cluster`, `section_header`, `surface`, `detail_header`, `badge`, `stat`, `avatar`, `avatar_stack`, `breadcrumbs`, `chip_group`, `chip`, `filter_group`, `filter_chip`, `facet_chip`, `timeline`, `tooltip`, `sidebar`, `sidebar_section`, `drawer_trigger`, `drawer`, `theme_toggle`, `thread_reader_layout`, `route_layout` |
| scene_context.html | `scene_management_controls`, `scene_reader_actions`, `scene_grounding_inspector`, `scene_lane_row_link`, `scene_writer_activity_trigger`, `scene_writer_activity_row`, `scene_writer_activity_drawer`, `location_scene_lane`, `scene_context_shell` |
| sidebar.html | `sidebar_svg_icon`, `sidebar_count`, `sidebar_link`, `sidebar_destination`, `rail_icon_link`, `rail_platform_link`, `primary_icon_rail`, `shell_nav_item`, `shell_nav_section`, `inner_sidebar_shell`, `sidebar_attention_link`, `sidebar_plain_link`, `sidebar_location_tree` |
| thread_summary.html | `thread_card`, `compact_thread_card`, `activity_item`, `activity_log_item` |
| ui.html | `page_section`, `empty_policy_block`, `latest_line`, `studio_facts`, `continuity_timeline`, `event_bridge`, `cast_faces`, `scene_state_badges`, `scene_reader_context_strip` |
| vocabulary.html | `local_rail`, `local_rail_link`, `preview_row`, `metric_item`, `command_action`, `command_panel`, `page_pulse`, `lane_preview`, `production_room_card`, `room_header` |
| wanted.html | `thread_signal`, `wanted_card` |

### Local definitions

| Template | Definitions |
| --- | --- |
| _layout.html | `program_theme_css`, `product_shell_css`, `sidebar_content` |
| applications/page.html | `application_card` |
| boards/{board_slug}/page.html | `thread_filter_chip`, `next_unread_link` |
| boards/{board_slug}/threads/{thread_slug}/page.html | `thread_nav_link`, `thread_attention_link`, `scene_location_link`, `after_scene_continuation` |
| casting/page.html | `casting_label`, `reserve_card` |
| characters/{character_slug}/page.html | `character_thread_item` |
| dev/personas/page.html | `persona_card` |
| login/page.html | `login_panel` |
| members/{username}/page.html | `profile_thread_item` |
| my/threads/page.html | `thread_item`, `compact_thread_item`, `thread_section`, `compact_thread_section` |
| network/page.html | `explore_tag`, `explore_filter_group`, `explore_lane`, `network_access_posture` |
| page.html | `home_section_header` |
| plotting/page.html | `room_card`, `plot_interest_card`, `wanted_interest_card` |
| plotting/{room_id}/page.html | `room_message_item`, `participant_card` |
| search/page.html | `scoped_search_form` |
| studio/discovery/page.html | `select_field`, `preview_metric` |
| studio/operations/_desk.html | `operations_desk` |
| studio/page.html | `studio_signal`, `studio_lane`, `navigation_health`, `theme_select`, `theme_mode_palette`, `spotlight_item`, `spotlight_selected_lane`, `spotlight_library_section`, `spotlight_preview` |
| world/page.html | `material_card`, `material_section` |
| world/{material_slug}/page.html | `scene_link`, `event_action_card` |

## Maintaining the review

Use the [browser review commands](README.md) on a disposable seeded database. Compare the same case, role, size and theme before and after a change. The report includes `controls` and a broader `hierarchy` breakdown for all visible main actions, filled surfaces including artwork and collapsed summaries. Keep counts as diagnostics. Inspect screenshots for the actual reading order and try the action with a keyboard and touch.

A component is ready to reuse when it has a named owner, an accessible name, a clear default and selected treatment, focus and dismissal behavior, and examples of every applicable empty, failure, permission and narrow state. A local mode change needs no invented network state. A saving form needs a real failure and recovery example.

This inventory covers the checked-in fixtures. Arbitrary tenant content, every permission combination, hardware testing and manual screen-reader navigation remain outside the automated evidence.
