# Elbysodic on Plume

## Ribbon

Every page body, including its fragment response, uses a typed Plume
workspace. The workspace supplies section navigation and page titles or
lets a dedicated view own its heading. Plume renders the global navigation,
sign-in panel, catalog, sample, realm opening, cast, desk, scene entry,
post profiles and prose, composer controls, board and guidebook headers,
Studio overview and director queues.

Chirp owns routes, sessions, scoped URLs, form handling and permissions.
Kida supplies the document shell, form fields, lists and detail sections
as rendered slots. Keep inputs in the route templates so Chirp can check
them against the form models. Pass plain text through Plume's autoescaping
and keep sanitized rich prose as markup. Only compiled layouts are shared
between requests. The standalone design study remains independent.

## Product behavior

Home renders the featured realm and catalog shelves from the public catalog.
Writer Desk draws up to four scenes from the current membership, with replies
first. Each card shows the last character this writer used in that scene.
Resuming from the desk preselects that face in the reply composer. A direct
visit uses the active face. Changing the composer does not switch the writer's
default. Each face has its own local draft for the scene.
Members with a face and permission to reply can jump to the composer directly
from the scene heading. A character's next reply uses `?as=<slug>`. The
server resolves the slug against the current membership and realm, then
checks ownership again when posting. An unknown character leaves the
usual active or resumed character selected. Switching characters returns
to Write and refreshes the portrait, draft, count and jump link.

## Identity as a control

Use the shared `character_picker` around one labeled native select. The
portrait, name, short description and chevron form its hit area. The HTML
select stays visible until the account handler or composer is ready. Keep
the label in the form so assistive technology announces the action and
Chirp can verify the submitted field. Only the account menu changes the
default character. A composer switch restores that character’s local draft.

In My scenes the heading opens the roster filter. Nonzero counts jump
to their sections, opening history where needed. Continuing a filtered
scene carries the selected character into the composer.

## Component gallery

[Compare components](design/qa/plume/gallery.md) before reviewing the complete
page. Use the gallery to inspect the real theme at different widths and to
rehearse keyboard, touch, role and feedback states with disposable examples.

## Component inventory

The [inventory](design/qa/plume/component-inventory.md) maps the shared views,
template helpers and screen states to the tasks they support. Start there
before adding a control, row, badge or disclosure.

## Post and Snapshot

The author name and portrait link to the profile. Post and Snapshot change
only one post. The writer's draft, selected character, reading position and
other posts stay independent. On a full profile each trait opens discovery.

Members see the character’s post count here, traits, latest open plot hook
and their own most recent contribution to each of up to two other active
scenes. The page reuses authorized scene history and excludes private boards,
private scenes, locked scenes and inactive authors. The excerpt comes from
the rendered post. Other writers’ later replies do not replace that excerpt.

Guests see only the public scene's setting, premise and timeline. The
timeline links to the posts in the preview. A name, portrait or cast link
leads to a scene-scoped public profile. Its return link matches an author
and post inside the same preview.

### Control emphasis

Choose emphasis from the effect of the action. Keep the character and prose
first in a scene, even when a control is repeated on every post.

| Intent | Treatment | Examples |
| --- | --- | --- |
| Read or change a view in place | Mark the current icon or label with a short rule, preserve the hit area | Post and Snapshot, Write and Preview |
| Use a nearby tool | A named icon with a visible focus ring and hover feedback | Edit, formatting |
| Navigate or choose an identity | Linked content or a labeled picker with a chevron | Portrait, byline, character row |
| Commit work or start the main task | Reserve the solid primary treatment for this action | Reply, Start scene, Save |

### Shared panel switch

Call `panel_switch(label, first="Post", second="Snapshot")` inside one
`data-view-group`. Supply a contextual accessible name and two direct
`data-view-panel` children in tab order, with the second hidden. The
control has no HTML slots. Its Plume view escapes all three strings.
Keep the first panel usable before enhancement. Invalid groups and missing
JavaScript leave the switch hidden and preserve the profile links.

Keep the name and portrait with the story. Place the timestamp, permalink,
revision link, book and character icons and permitted edit pencil in a footer
after both panels. The book and character icons have text names and titles.
Left and Right wrap within the post, Home and End select an edge, Up focuses
the displayed panel and Escape restores Post and its focus. Preserve the
footer position when switching between unequal heights where scrolling allows.
The selected icon has a short rule. In the composer the selected radio label
has a text underline, doubled in forced colors. Hover and press change the ink.
Keyboard focus gets a separate outline. Disabled controls stay muted. The
minimum target grows from 32 to 44 CSS pixels on coarse pointers without
adding a frame. Reduced motion disables transitions. A local selection
needs no network, loading or error state. Write and Preview use the same
primitive with checked native radios.
The style editor previews the live character summary without invented activity.

Appearance offers Light, Dark and System from the header or account menu.
The choice is local to this browser. System follows device changes and a
missing or invalid preference falls back to Dark.

The Plume layouts live in `src/elbysodic/web/views`. Chirp routes continue
to authorize requests and mount the shell. Only the checked templates are
cached. The page adapters construct fresh, restricted inputs for each render.
The original posting service, CSRF forms, duplicate submission protection,
read state, character policies and database remain the source of truth.
An empty public catalog shows a read-only Nocturne Row sample on Home.
Its portraits and scene ship in the package. Opening a realm to the public
replaces the sample automatically. Explore lists only public realms.
Saved realms are stored on the device and limited to available catalog cards.

## Run on a development machine

Use an isolated local database for this walkthrough. The demo identity is
available only in development. Keep the server bound to loopback.

```sh
uv sync --locked --group dev
uv run --locked elbysodic serve --no-debug --seed-demo --db-path var/plume-preview.sqlite3 --host 127.0.0.1 --port 8787
```

Open [Home](http://127.0.0.1:8787/) and choose **Writer Desk**. Follow the
first scene that needs a reply. Write a sentence, reload to check draft
recovery, then post and return to the desk. The scene moves to Waiting.

## Writer Desk contract

Use `AppServices.writer_desk()` for the resolved membership. The service
combines the queue, onboarding, applications, plotting, notifications and
openings for that viewer. The view chooses how to display them.

The queue selects scenes the roster started, joined or posted in. Board
visibility and live status are checked before transcripts load. The same
transcript supplies the whole roster and individual turns. If two of your
characters share a scene and you just posted as one, the desk is waiting.
The other character can still need a reply in their own queue.

Scene links from the desk use `?resume=1` before any unread anchor. The
server looks up the last post by this membership using a face still on its
roster. If none qualifies, the active face remains selected. A submitted
choice takes precedence on validation errors. The posting service checks
authorship and reply permission again when the writer submits.

## Names writers and directors see

Keep the existing links when changing a label. The writer menu, page title and
mobile tabs use **My scenes** for `/my/threads`. A character filter shows that
character’s replies. **All scenes** opens the whole roster. **Wanted ads** are
public openings, **Casting desk** tracks responses and reservations, and
**Plotting rooms** are private spaces for planning a scene.

**New character** on the roster starts with a profile, artwork and post style.
**Start application** opens the realm’s questions. Both paths create a draft.
A writer can return to Applications before submitting for review. Use
**face claim** for the portrait or likeness a writer reserves.

Studio uses **Boards** for the forum structure, **Application setup** for fields
and claims, **Public listing** for how a realm appears in Explore and **Launch**
for access, invitations and readiness.

## Interface checks

The shared search view owns network, realm, top bar and claims searches.
The role and realm come from the server. Each form keeps its own scope,
input ID and action. Palette values live in `00-tokens.css` and common
interaction states in `controls.css`. Director settings supply the realm
overrides. Kida form slots consume the same CSS as Plume layouts.

Run `uv run poe visual-qa` for the Chromium layout, interaction and
screenshot checks. See the [review guide](design/qa/plume/README.md)
for the WebKit run, viewport matrix and reference update procedure.

## Release

Run `uv run python -m elbysodic.checks` and `uv run pytest`. Build the
wheel and check that it includes views, the theme and sample artwork.
Deploy the same revision to staging first, then production. Verify `/ready`,
sign-in and scene navigation in staging. Keep production demo mode off.
Use a persistent volume at `/app/var` in each environment. Rehearse
backup and restore before inviting the first community.

Custom post template execution is deferred. Directors currently choose
realm theme tokens and character styling policies.
