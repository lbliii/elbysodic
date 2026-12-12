# Elbysodic on Plume

## Direction

Elbysodic is prelaunch. Build the Ribbon design in Plume with Kida, Chirp
and Pounce on the rewrite branch and switch over once. Consolidate duplicate
routes and replace the shell, forms and Studio components. Retire Chirp-UI
and its build checks with the last legacy template. The local preview still
mounts Plume views inside that shell. No Chirp-UI release or compatibility
layer is required for the rewrite.

## What works locally

Home renders the featured realm and catalog shelves from the public catalog.
Writer Desk draws up to four scenes from the current membership, with replies
first. Each card shows the last character this writer used in that scene.
Resuming from the desk preselects that face in the reply composer. A direct
visit uses the active face. Changing the composer does not switch the writer's
default. Each face has its own local draft for the scene.
Members with a face and permission to reply can jump to the composer directly
from the new scene heading. Public previews keep their own rendering path.

The three layouts live in `src/elbysodic/web/views`. Chirp routes continue
to authorize requests and mount the shell. Only the checked templates are
cached. The page adapters construct fresh, restricted inputs for each render.
The original posting service, CSRF forms, duplicate submission protection,
read state, character policies and database remain the source of truth.
The standalone study's sample content, browser storage and JavaScript router
are separate from this app.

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

## Remaining work before launch

1. Complete the Plume shell, navigation, reader and composer. Keep the
   standalone study available as a visual reference. Use the application
   services for every interaction that reads or writes membership data.
2. Connect realm-defined facets to cast, wanted ads, plots and scenes.
   Keep character styling within the director's policy. Defer custom
   template execution until its isolation and permissions are defined.
3. Verify sign-in, invitations, expiry, retries, draft recovery, editing and
   live notifications on phone and desktop. Exercise a writer who belongs
   to two realms with identical slugs and an outsider visiting public previews.
4. Verify a clean locked build with access to the pinned Plume dependency.
   Run `uv run python -m elbysodic.checks` and the Python suite. Rehearse
   backup and restore on staging before inviting the first community.
