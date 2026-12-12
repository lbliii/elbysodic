# Elbysodic V2 on Plume

A rebuild of the Elbysodic play-by-post forum as Plume pages. Each community (realm) lives
under `/c/<community>/...`, with its own boards, threads, roster, moves, dice log and settings.
Three seeded realms: Ashfall (noir mystery), Kepler Drift (space opera) and Briarwood Hollow
(fae folk horror).

## Run

Needs a Plume checkout that combines the gap branches (shared components, shared data folder,
partial refresh, nested layouts, form submissions, live data, state across navigation) and
a Chirp with `chirp.ext.alpine_islands`, until those land on Plume master.

    cd v2
    python seed.py            # writes app/_data/forum.json
    plume check app
    python serve.py 8951      # http://localhost:8951
    python shoot.py ../shots  # headless click-through (Playwright)

## Layout

- `app/_layout.plume`: the shared look (glass, diffused light, opal rims).
- `app/_components/`: icon, persona badge, roll chip.
- `app/_data/forum.json`: seeded realms (from `seed.py`).
- `app/c/{community}/_layout.plume`: the realm shell (nested layout, icon rail).
- Pages: threads, thread view with composer, post history and side comments, roster, character
  sheet, dice and moves log, search, settings with members and roles.
- `serve.py`: Python handlers for posting, rolling, editing with versions, comments and
  settings, plus the live hub. Changes are saved to `state/forum.json` (git-ignored).

Python data loaders are not used yet: their branch did not merge cleanly with the others, so
`serve.py` updates the `_data/` snapshot in memory instead. Swap that for `loaders.py` once
the loaders branch lands with the rest.
