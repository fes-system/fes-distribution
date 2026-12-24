"""fakehand.py: kithand's protocol, with a pretend launcher and a pretend cartridge behind it. State in $GB2/state.json."""
import json, os, pathlib, sys, time
S = pathlib.Path(os.environ["GB2"]) / "state.json"; SP = float(os.environ.get("SPEED", "1"))
def load(): return json.loads(S.read_text())
def save(d): t = S.with_suffix(".tmp"); t.write_text(json.dumps(d)); t.rename(S)
BIT = dict(right=1, left=2, up=4, down=8, a=16, b=32, start=128, select=64)
def setup(d):
    """The system's setup screen opens over the running game, for which every button is let go."""
    if os.environ.get("CRASH"): (S.parent / "kit.log").open("a").write("rooms: room example.system: draw callback: attempt to concatenate a nil value\n")
    d["bench"] = True; d["held"] = 0; e = d.setdefault("events", []); view = {"reason": "room", "view": "room:example.system"}
    if not e or e[-1]["detail"] != view: e.append({"sequence": len(e) + 1, "kind": "ui.nav", "detail": view})  # the same view twice is recorded once
def button(d, n, w):
    """One press or release of the pad during a game. Select held alone for a second opens the setup screen (the real launcher doesn't wait for the release). With OLDSELECT, any Select does and the game never gets it, as before that change."""
    global alone
    if w == "down": down[n] = time.time(); alone = n == "select" and len(down) == 1 and not d["bench"]
    if n == "guide":
        if w == "up": setup(d)
    elif d["bench"]:
        if w == "up" and n in ("b", "select"): d["bench"] = False
    elif n == "x" or n == "start" and "select" in down: pass
    elif n == "select" and os.environ.get("OLDSELECT"):
        if w == "up" and "start" not in down: setup(d)
    elif w == "down": d["held"] |= BIT[n]; d["seen"] |= BIT[n]
    elif n == "select" and alone and time.time() - down[n] >= 1.0 / SP: setup(d)
    else: d["held"] &= ~BIT[n]
    if w == "up":
        if "select" in down and "start" in down and time.time() - max(down["select"], down["start"]) > 1.0 / SP: d["game"] = None; d["count"] = None
        down.pop(n, None)
alone = False
time.sleep(2.5 / SP); print("ready", flush=True); down = {}
for line in sys.stdin:
    d = load(); v, _, r = line.strip().partition(" "); n, _, ms = r.partition(" "); d.setdefault("log", []).append(line.strip())
    if v == "key" and not d["game"]:
        if n == "tab": d["typing"] = True; d["wall"] = False
        elif n == "backspace" and d["typing"]: d["q"] = d["q"][:-1]
        elif n in "[]" and not d["typing"]: d["wall"] = not d.get("wall")  # GAMES and SYSTEMS
        elif d.get("wall"):  # the tile, and the machine's own screen behind it
            if n == "enter": d["core"] = True
            elif n == "esc" and d.get("core"): d["core"] = False; d["count"] = None
        elif n == "enter":
            if d["typing"]: d["typing"] = False; d["focus"] = next((k for k, t in d["titles"].items() if d["q"] and d["q"] in t), None)
            elif d["focus"] and os.environ.get("NOSTART") and d["focus"] == "colour" and d["starts"].get("colour") == 1 and not d.get("missed"): d["missed"] = True  # one Enter that starts nothing
            elif d["focus"]:
                k = d["focus"]; st = d["starts"].get(k, 0) + 1; d["starts"][k] = st; d["game"] = k; d["t"] = time.time(); d["seen"] = 0; d["held"] = 0; d["bench"] = False
        elif n == "esc": d["typing"] = False
    elif v == "type": d["q"] += r; time.sleep(.1 * len(r) / SP)
    elif v in ("down", "up", "tap") and d["game"]:
        for w in ((v,) if v != "tap" else ("down", "up")): button(d, n, w)
    elif v == "up": down.pop(n, None)  # let go after the game ended
    elif v == "wait": time.sleep(int(r) / 1000 / SP)
    save(d); print("ok", flush=True)
