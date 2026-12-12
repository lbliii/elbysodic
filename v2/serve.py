"""Elbysodic V2 on Plume: real Python handlers behind the Plume pages.

Run: python serve.py 8951
Posts, rolls, edits, comments and settings are kept in memory and saved to state/forum.json.
"""
import difflib, json, pathlib, random, re, sys, threading
from datetime import datetime

import plume.shared as shared_mod
from plume.actions import Actions, Render, Invalid
from plume.chirp_plugin import route_app
from plume.live import LiveHub

HERE = pathlib.Path(__file__).parent
APP = HERE / "app"
STATE = HERE / "state" / "forum.json"
LOCK = threading.Lock()

# The route tree reads _data/ once into a snapshot. We hand it our own snapshot so the
# handlers below can update what pages read (python data loaders would replace this).
SNAP = shared_mod.SharedData.load(APP)
if STATE.exists():
    SNAP.values["forum"] = json.loads(STATE.read_text())
_load = shared_mod.SharedData.load
shared_mod.SharedData.load = classmethod(lambda cls, root: SNAP if pathlib.Path(root).resolve() == APP.resolve() else _load(root))
FORUM = SNAP.values["forum"]

hub = LiveHub(stream_lifetime=120.0)
actions = Actions()
DICE = re.compile(r"^(\d+)d(\d+)([+-]\d+)?$")


def save():
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(FORUM, indent=1))


def now():
    return datetime.now().strftime("%b %-d, %-I:%M %p")


def realm(ctx):
    slug = ctx.params["community"]
    if slug not in FORUM:
        raise LookupError(slug)
    return FORUM[slug]


def roll(c, expr, move, character):
    if not expr and not move:
        return {"expr": "", "dice": [], "mod": 0, "total": 0, "outcome": "", "move": ""}
    expr = expr or c["dice"]
    m = DICE.match(expr.replace(" ", ""))
    if not m:
        raise ValueError(expr)
    n, sides, mod = int(m[1]), int(m[2]), int(m[3] or 0)
    if not (1 <= n <= 6 and 2 <= sides <= 100):
        raise ValueError(expr)
    if move:
        stat = next((mv["stat"] for mv in c["moves"] if mv["name"] == move), None)
        mod += c["characters"][character]["stats"].get(stat, 0) if stat else 0
    dice = [random.randint(1, sides) for _ in range(n)]
    total = sum(dice) + mod
    if sides == 20:
        out = "strong" if total >= 15 else "weak" if total >= 8 else "miss"
    else:
        out = "strong" if total >= 10 else "weak" if total >= 7 else "miss"
    return {"expr": f"{n}d{sides}{mod:+d}" if mod else f"{n}d{sides}", "dice": dice, "mod": mod, "total": total, "outcome": out, "move": move}


@actions.post("/c/{community}/t/{thread}/post")
def new_post(form, ctx):
    c = realm(ctx)
    thread = ctx.params["thread"]
    text = form.get("text", "").strip()
    character = form.get("character", "")
    t = next((t for t in c["threads"] if t["slug"] == thread), None)
    if t is None or not text or character not in c["characters"] or len(text) > 20000:
        return Invalid()
    with LOCK:
        r = roll(c, form.get("dice", ""), form.get("move", ""), character)
        at = now()
        pid = f"p{len(c['posts']) + 1}-{random.randint(100, 999)}"
        c["posts"].append({"id": pid, "thread": thread, "character": character, "text": text, "at": at, "roll": r, "ooc": [],
                           "versions": [{"v": 1, "at": at, "note": "", "text": text, "diff": []}]})
        if character not in t["cast"]:
            t["cast"].append(character)
        t["last"] = "just now"
        if r["expr"]:
            c["log"].append(dict(r, character=character, thread=thread, thread_title=t["title"], at=at))
        save()
    hub.publish(f"c/{ctx.params['community']}/t/{thread}", list(c["posts"]))
    hub.publish(f"c/{ctx.params['community']}/threads", c)
    if r["expr"]:
        hub.publish(f"c/{ctx.params['community']}/log", list(c["log"]))
    return Render()


@actions.post("/c/{community}/t/{thread}/p/{post}/edit")
def edit_post(form, ctx):
    c = realm(ctx)
    p = next((p for p in c["posts"] if p["id"] == ctx.params["post"]), None)
    text = form.get("text", "").strip()
    if p is None or not text:
        return Invalid()
    if text == p["text"]:
        return Render()
    with LOCK:
        diff = []
        for line in difflib.ndiff(p["text"].splitlines(), text.splitlines()):
            if line.startswith("? "):
                continue
            diff.append({"kind": {"+": "add", "-": "del"}.get(line[0], "same"), "text": line[2:]})
        p["text"] = text
        p["versions"].append({"v": len(p["versions"]) + 1, "at": now(), "note": form.get("note", "").strip()[:120], "text": text, "diff": diff})
        save()
    hub.publish(f"c/{ctx.params['community']}/t/{ctx.params['thread']}", list(c["posts"]))
    return Render()


@actions.post("/c/{community}/t/{thread}/p/{post}/comment")
def comment(form, ctx):
    c = realm(ctx)
    p = next((p for p in c["posts"] if p["id"] == ctx.params["post"]), None)
    text = form.get("text", "").strip()
    if p is None or not text:
        return Invalid()
    with LOCK:
        p["ooc"].append({"who": c["me"], "text": text[:2000]})
        save()
    hub.publish(f"c/{ctx.params['community']}/t/{ctx.params['thread']}", list(c["posts"]))
    return Render()


@actions.post("/c/{community}/settings")
def settings(form, ctx):
    c = realm(ctx)
    name = form.get("name", "").strip()
    if not name:
        return Invalid()
    try:
        hue = int(form.get("hue", c["hue"])) % 360
    except ValueError:
        return Invalid()
    with LOCK:
        c.update(name=name[:80], tagline=form.get("tagline", "").strip()[:200], hue=hue, me=form.get("me", c["me"]).strip()[:40] or c["me"])
        if form.get("visibility") in ("public", "members", "invite"):
            c["visibility"] = form["visibility"]
        if form.get("dice") in c["dice_options"]:
            c["dice"] = form["dice"]
        save()
    return Render(saved=True)


@actions.post("/c/{community}/members")
def members(form, ctx):
    c = realm(ctx)
    with LOCK:
        for m in c["members"]:
            role = form.get("role-" + m["user"])
            if role in ("director", "staff", "writer", "guest"):
                m["role"] = role
        save()
    return Render(saved=True)


app = route_app(APP, actions=actions, live=hub, workers=1, alpine=True)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8951)
