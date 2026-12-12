# Elbysodic on Plume

## What works locally

Home renders the featured realm and catalog shelves from the public catalog.
Writer Desk draws up to four scenes from the current membership, with replies
first. Each card shows the last character this writer used in that scene.
The reply composer still lets the writer confirm or change the active face.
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

## Compatibility

The lockfile selects Plume from a fixed Git revision, Kida 0.14.0, Chirp
0.13.1, Pounce 0.9.3, Milo 0.5.1 and Chirp-UI 0.11.4. The old Milo range
could not resolve Kida 0.14. Chirp now explicitly loads HTMX 2.0.10 to keep
the existing SSE vocabulary. Upgrade those two together in a separate change.
The prototype uses a newer Pounce. This app keeps the existing Pounce minor
line and worker lifecycle. The writer flow requires no subprocess support.

Run the application checks and the component audit separately.

```sh
uv run python -m elbysodic.checks
uv run pytest -n 3 -m 'not process'
uv run pytest -m process
uv run python scripts/kida_check.py --include-dependencies
```

The app gate checks all app-owned Kida files against installed component
signatures, plus every Plume layout. The dependency audit additionally checks
all templates shipped with Chirp-UI, including those this app never imports.
The published 0.11.4 package has Kida scope diagnostics. A companion local
Chirp-UI branch fixes them. With both checkouts side by side, verify with
`PYTHONPATH=../chirp-ui/src .venv/bin/python scripts/kida_check.py --include-dependencies`.
The local checkout is never required by the lockfile.

## Release sequence

1. Review the branch and upstream template corrections. Test the published
   Chirp-UI fix after it is pinned. Give the build environment read access
   to the pinned Plume source or switch to a verified release wheel.
2. Stage the same locked build, using a disposable database first. Check
   sign-in, invitation-only access, session expiry, unread anchors, retry,
   draft recovery, editing and live notifications on phone and desktop.
   Test a nonmember and a member of two realms using identical local slugs.
   Confirm private content stays out of public pages and caches.
3. Pilot one invited community after a backup and a restore rehearsal.
   Compare the old and new routes against the same fixture. This change
   has no migration. Roll back the application and lockfile together,
   preserving posts written since deployment.
4. Expand the visual treatment one flow at a time. Connect each realm's
   existing facets to permitted cast, wanted and scene records. Only show
   a subplot connection backed by a real link. Finish the character style
   editor using the director's existing policy. Decide how historical post
   styles are stored before promising permanent snapshots.
5. Replace the remaining Chirp-UI shell, form and Studio components as
   their replacements reach parity. Treat cross-realm private queues,
   public registration and multi-tenant hosting as separate product and
   privacy decisions. The preview does not enable them.
