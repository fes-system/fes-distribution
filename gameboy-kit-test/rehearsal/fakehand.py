"""fakehand.py: kithand's protocol, with a pretend launcher and a pretend cartridge behind it. State in $GB2/state.json."""
import json, os, pathlib, sys, time
S = pathlib.Path(os.environ["GB2"]) / "state.json"; SP = float(os.environ.get("SPEED", "1"))
def load(): return json.loads(S.read_text())
def save(d): t = S.with_suffix(".tmp"); t.write_text(json.dumps(d)); t.rename(S)
BIT = dict(right=1, left=2, up=4, down=8, a=16, b=32, start=128, select=64)
time.sleep(2.5 / SP); print("ready", flush=True); down = {}
for line in sys.stdin:
    d = load(); v, _, r = line.strip().partition(" "); n, _, ms = r.partition(" "); d.setdefault("log", []).append(line.strip())
    if v == "key" and not d["game"]:
        if n == "tab": d["typing"] = True
        elif n == "backspace" and d["typing"]: d["q"] = d["q"][:-1]
        elif n == "enter":
            if d["typing"]: d["typing"] = False; d["focus"] = next((k for k, t in d["titles"].items() if d["q"] and d["q"] in t), None)
            elif d["focus"] and os.environ.get("NOSTART") and d["focus"] == "colour" and d["starts"].get("colour") == 1 and not d.get("missed"): d["missed"] = True  # one Enter that starts nothing
            elif d["focus"]:
                k = d["focus"]; st = d["starts"].get(k, 0) + 1; d["starts"][k] = st; d["game"] = k; d["t"] = time.time(); d["seen"] = 0; d["held"] = 0; d["bench"] = False
        elif n == "esc": d["typing"] = False
    elif v == "type": d["q"] += r; time.sleep(.1 * len(r) / SP)
    elif v in ("down", "up", "tap") and d["game"]:
        for w in ((v,) if v != "tap" else ("down", "up")):
            if w == "down": down[n] = time.time()
            if n in ("select",):
                if w == "up" and "start" not in down and not d.get("chord"):
                    if os.environ.get("CRASH"): (S.parent / "kit.log").open("a").write("rooms: room example.system: draw callback: attempt to concatenate a nil value\n")
                    d["bench"] = True; d.setdefault("events", []).append({"sequence": len(d.get("events", [])) + 1, "kind": "ui.nav", "detail": {"reason": "room", "view": "room:example.system"}})
            elif n == "x": pass
            elif not (n == "start" and "select" in down):
                if d["bench"]:
                    if n == "b" and w == "up": d["bench"] = False
                elif w == "down": d["held"] |= BIT[n]; d["seen"] |= BIT[n]
                else: d["held"] &= ~BIT[n]
            if w == "up":
                if "select" in down and "start" in down and time.time() - max(down["select"], down["start"]) > 1.0 / SP: d["game"] = None; d["chord"] = True
                down.pop(n, None)
                if not down: d["chord"] = False
    elif v == "up": down.pop(n, None)  # let go after the game ended
    elif v == "wait": time.sleep(int(r) / 1000 / SP)
    save(d); print("ok", flush=True)
