"""Seed data for three play-by-post realms. Writes app/_data/forum.json."""
import json, pathlib

HERE = pathlib.Path(__file__).parent

def post(pid, thread, character, text, at, roll=None, ooc=()):
    return {"id": pid, "thread": thread, "character": character, "text": text, "at": at,
            "roll": roll or {"expr": "", "dice": [], "mod": 0, "total": 0, "outcome": "", "move": ""},
            "ooc": [{"who": w, "text": t} for w, t in ooc],
            "versions": [{"v": 1, "at": at, "note": "", "text": text, "diff": []}]}

def r(expr, dice, mod, move, kind="pbta"):
    total = sum(dice) + mod
    if kind == "pbta":
        out = "strong" if total >= 10 else "weak" if total >= 7 else "miss"
    else:
        out = "strong" if total >= 15 else "weak" if total >= 8 else "miss"
    return {"expr": expr, "dice": dice, "mod": mod, "total": total, "outcome": out, "move": move}

def realm(name, tagline, genre, hue, dice, dice_options, boards, moves, chars, threads, posts, members, me, mine):
    by = {t["slug"]: t for t in threads}
    for t in threads:
        t["board_name"] = next(b["name"] for b in boards if b["slug"] == t["board"])
    log = []
    for p in posts:
        if p["roll"]["expr"]:
            log.append(dict(p["roll"], character=p["character"], thread=p["thread"], thread_title=by[p["thread"]]["title"], at=p["at"]))
    return {"name": name, "tagline": tagline, "genre": genre, "hue": hue, "dice": dice, "dice_options": dice_options,
            "visibility": "public", "boards": boards, "moves": moves, "characters": chars, "threads": threads,
            "posts": posts, "members": members, "log": log, "me": me, "mine": mine}

def ch(slug, name, player, role, pronouns, hue, blurb, stats):
    return slug, {"slug": slug, "name": name, "player": player, "role": role, "pronouns": pronouns, "hue": hue, "blurb": blurb, "stats": stats}

def th(slug, title, board, status, cast, unread, mine, last):
    return {"slug": slug, "title": title, "board": board, "status": status, "cast": cast, "unread": unread, "mine": mine, "last": last}

noir = realm(
    "Ashfall", "Rain never stops in Ashfall, and neither do the lies.", "noir mystery", 32, "2d6", ["2d6", "2d6+1", "2d6-1", "1d6"],
    [{"slug": "cases", "name": "Open cases"}, {"slug": "streets", "name": "The streets"}, {"slug": "ooc", "name": "Back office"}],
    [{"name": "Investigate a Scene", "stat": "sharp", "text": "On a hit ask questions; on 10+ ask three."},
     {"name": "Lean on Someone", "stat": "hard", "text": "Press for the truth; on a miss they press back."},
     {"name": "Keep Your Cool", "stat": "cool", "text": "Act under fire without flinching."}],
    dict([ch("vera", "Vera Lusk", "lawrence", "private eye", "she/her", 32, "Ex-cop with a cheap office above a pawn shop and an expensive conscience.", {"sharp": 2, "hard": 0, "cool": 1}),
          ch("sal", "Sal Moretti", "frederick", "fixer", "he/him", 350, "Knows every bartender between the docks and the river, owes most of them.", {"sharp": 0, "hard": 1, "cool": 2}),
          ch("iris", "Iris Kade", "june", "torch singer", "she/her", 280, "Sings at the Blue Lantern; hears more than she lets on.", {"sharp": 1, "hard": -1, "cool": 2})]),
    [th("the-blue-lantern", "Murder at the Blue Lantern", "cases", "active", ["vera", "iris", "sal"], 2, True, "12 min ago"),
     th("dockside-ledger", "The Dockside Ledger", "cases", "active", ["sal", "vera"], 0, True, "2 h ago"),
     th("neon-and-gin", "Neon and Gin", "streets", "open to join", ["iris"], 1, False, "yesterday"),
     th("casting-call", "Casting call: the Commissioner", "ooc", "wanted", [], 0, False, "3 days ago")],
    [post("a1", "the-blue-lantern", "vera", "The body was still warm when I got there, which told me two things: somebody was in a hurry, and somebody wanted me to see it.\n\nI crouched by the piano and looked for what didn't belong.", "Dec 11, 9:02 PM", r("2d6+2", [5, 4], 2, "Investigate a Scene"), [("frederick", "love this opener"), ("june", "Iris is behind the curtain, fyi")]),
     post("a2", "the-blue-lantern", "iris", "\"You won't find it there, detective.\" I stepped out from behind the velvet curtain, cigarette unlit. \"He wasn't killed at the piano. He was moved.\"", "Dec 11, 9:40 PM"),
     post("a3", "the-blue-lantern", "sal", "I leaned in the doorway and let the rain drip off my hat. \"Funny how the Lantern's back door was unlocked tonight. Real funny.\"", "Dec 12, 8:15 AM", r("2d6+2", [2, 3], 2, "Keep Your Cool")),
     post("a4", "dockside-ledger", "sal", "The ledger was soaked through, but the numbers still added up to trouble. Somebody's been skimming off the Kessler shipments.", "Dec 10, 6:30 PM"),
     post("a5", "dockside-ledger", "vera", "I slid it across the table. \"Who keeps books like this, Sal? Who's dumb enough to write it down?\"", "Dec 12, 11:02 AM", r("2d6+0", [4, 4], 0, "Lean on Someone")),
     post("a6", "neon-and-gin", "iris", "Last set of the night. The neon outside buzzed like it knew something.", "Dec 11, 1:12 AM")],
    [{"user": "lawrence", "role": "director", "joined": "Sep 2026", "characters": ["Vera Lusk"]},
     {"user": "frederick", "role": "staff", "joined": "Sep 2026", "characters": ["Sal Moretti"]},
     {"user": "june", "role": "writer", "joined": "Oct 2026", "characters": ["Iris Kade"]},
     {"user": "pike", "role": "guest", "joined": "Dec 2026", "characters": []}],
    "lawrence", ["vera", "sal", "iris"])

space = realm(
    "Kepler Drift", "A battered freighter, a dying empire, and a crew with nothing to lose.", "space opera", 200, "2d6", ["2d6", "2d6+1", "2d6+2", "1d6"],
    [{"slug": "bridge", "name": "Bridge"}, {"slug": "ports", "name": "Ports of call"}, {"slug": "holo", "name": "Holo lounge"}],
    [{"name": "Fly Casual", "stat": "pilot", "text": "Slip past danger in a ship that should not still fly."},
     {"name": "Patch the Hull", "stat": "tech", "text": "Fix what is broken; on 7-9 it breaks again soon."},
     {"name": "Make an Appeal", "stat": "heart", "text": "Sway a crowd, a captain or a council."}],
    dict([ch("rho", "Captain Rho Adeyemi", "lawrence", "captain", "they/them", 200, "Inherited the Kepler and its debts from a mentor nobody talks about.", {"pilot": 2, "tech": 0, "heart": 1}),
          ch("bolt", "BOLT-9", "frederick", "engineer droid", "it/its", 160, "A maintenance unit with opinions about everyone's wiring.", {"pilot": -1, "tech": 3, "heart": 0}),
          ch("mira", "Mira Solenne", "june", "exiled envoy", "she/her", 300, "Once spoke for the Imperial Senate; now speaks for whoever pays.", {"pilot": 0, "tech": 0, "heart": 2})]),
    [th("ion-storm", "Through the ion storm", "bridge", "active", ["rho", "bolt"], 3, True, "5 min ago"),
     th("port-veil", "Port Veil customs", "ports", "active", ["mira", "rho"], 0, True, "1 h ago"),
     th("shore-leave", "Shore leave stories", "holo", "open to join", ["bolt", "mira"], 0, False, "4 days ago")],
    [post("k1", "ion-storm", "rho", "Hold on to something. Shields at forty percent and dropping. I'm taking us through the eye of it.", "Dec 12, 10:01 AM", r("2d6+2", [6, 3], 2, "Fly Casual")),
     post("k2", "ion-storm", "bolt", "STATEMENT: The port coupling is screaming. QUERY: Does anyone else hear it, or only me, the one who has to fix it?", "Dec 12, 10:20 AM", r("2d6+3", [2, 4], 3, "Patch the Hull"), [("lawrence", "BOLT is the best")]),
     post("k3", "port-veil", "mira", "\"Officer, I assure you these crates contain only diplomatic correspondence.\" I smiled the smile that once ended a war.", "Dec 12, 9:00 AM", r("2d6+2", [1, 3], 2, "Make an Appeal")),
     post("k4", "shore-leave", "bolt", "Holo lounge log: the captain lost at sabacc again. I have the recording.", "Dec 8, 7:44 PM")],
    [{"user": "lawrence", "role": "director", "joined": "Aug 2026", "characters": ["Rho Adeyemi"]},
     {"user": "frederick", "role": "writer", "joined": "Aug 2026", "characters": ["BOLT-9"]},
     {"user": "june", "role": "writer", "joined": "Nov 2026", "characters": ["Mira Solenne"]}],
    "lawrence", ["rho", "bolt", "mira"])

fae = realm(
    "Briarwood Hollow", "Stay on the path. Say thank you. Never give your true name.", "fae folk horror", 120, "1d20", ["1d20", "1d20+2", "2d20"],
    [{"slug": "village", "name": "The village"}, {"slug": "woods", "name": "The woods"}],
    [{"name": "Speak a True Name", "stat": "wit", "text": "Bind a fae by name; on a miss it learns yours."},
     {"name": "Wander Off-Path", "stat": "nerve", "text": "Find what the path hides."}],
    dict([ch("wren", "Wren Hollis", "june", "herbalist", "she/her", 120, "Leaves milk on the doorstep every night, just in case.", {"wit": 2, "nerve": 1}),
          ch("thorn", "The Thorn King", "frederick", "fae lord", "he/him", 90, "Charming, patient and absolutely not to be trusted.", {"wit": 3, "nerve": 2})]),
    [th("milk-on-the-step", "Milk on the step", "village", "active", ["wren", "thorn"], 1, True, "30 min ago"),
     th("the-ring-of-stones", "The ring of stones", "woods", "quiet", ["thorn"], 0, False, "a week ago")],
    [post("b1", "milk-on-the-step", "wren", "The bowl was empty again this morning, licked clean. But the footprints leading away were not a cat's.", "Dec 12, 7:10 AM", r("1d20+1", [14], 1, "Wander Off-Path", "d20")),
     post("b2", "milk-on-the-step", "thorn", "\"Such generosity, little herbalist. And what would you like in return?\"", "Dec 12, 12:30 PM")],
    [{"user": "june", "role": "director", "joined": "Oct 2026", "characters": ["Wren Hollis"]},
     {"user": "frederick", "role": "staff", "joined": "Oct 2026", "characters": ["The Thorn King"]},
     {"user": "lawrence", "role": "writer", "joined": "Dec 2026", "characters": []}],
    "lawrence", ["wren", "thorn"])

FORUM = {"ashfall": noir, "kepler-drift": space, "briarwood": fae}

if __name__ == "__main__":
    out = HERE / "app" / "_data" / "forum.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(FORUM, indent=1))
    print("wrote", out)
