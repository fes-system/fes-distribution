#!/usr/bin/env python3
"""claude: fes PRs 1433 and 1438 on the claimed DE25. The runner's own smoke driver (argv 1), with this test before its launch:
arkanoid.zip alone becomes a game on the kit's own host, starts, and its Pause button shows and hides the message."""
import os, sys
from pathlib import Path
if os.environ.get("DE25_POOL_HELD") != "1" and "--compile" not in sys.argv: sys.exit("no claim from the queue")
SRC = Path(sys.argv[1]); s = SRC.read_text(); K = Path(__file__).parent
os.environ["AZ_KIT"] = str(K)
launch = '    l = req("/api/v1/session/launch", "launch", {"game_id": game, "target": TARGET}, timeout=180)'
pre = '''
    import queue, threading
    sys.path.insert(0, str(Path(os.environ["C_CONFORMANCE_TOOL"]).parent)); import de25_conformance as T
    AZ = Path(os.environ["AZ_KIT"]); KF = Path(os.environ["C_KITFILES"]); KF.mkdir(exist_ok=True); AD = OUT / "arkanoid"; AD.mkdir()
    KG = "/media/fat/claude-arcade-zip-test"; ME = "mister.arkanoid"
    def KH(path, body=None, method=None, timeout=110):
        c = f"curl -sS -m{timeout - 5} -X {method or ('POST' if body is not None else 'GET')} " + ("-H 'Content-Type: application/json' --data-binary @- " if body is not None else "") + f"'http://127.0.0.1:8787/api/v1/{path}'"
        rc, o = kit(c, json.dumps(body).encode() if body is not None else None, timeout=timeout) if body is not None else kit(c, timeout=timeout)
        try: return json.loads(o)
        except ValueError: return {"error": f"rc {rc}", "body": o[:200]}
    def undo():
        r = subprocess.run([sys.executable, str(AZ / "undo.py"), "undo", str(KF), KIT], capture_output=True, text=True, timeout=400, env={**os.environ, "KITFILES_API": ORIGIN})
        check("kit_put_back", r.returncode == 0, (r.stdout + r.stderr[-300:]).strip())
    def put(path, data):
        rc, o = kit(f"cat > '{path}'", data, timeout=120)
        if rc: raise RuntimeError(f"{path}: {o[:200]}")
    def shot(name):
        p = AD / (name + ".png"); ok = T.grab(VID, p); return p if ok else None
    def pixels(p): return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    def says(p):
        t = T.ocr(p) if p else ""; (AD / (p.stem + ".txt")).write_text(t) if p else None; return "PAUSED" in T.normalise(t), " | ".join(x.strip() for x in t.splitlines() if x.strip())[:160]
    class Hands:
        def __init__(self):
            put("/tmp/claude-kithand", (AZ / "kithand").read_bytes()); kit("chmod 700 /tmp/claude-kithand")
            self.p = subprocess.Popen([str(Q / "kits/kssh"), KIT, "-i", "exec /tmp/claude-kithand 2>&1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            self.q = queue.Queue(); threading.Thread(target=lambda: [self.q.put(x.strip()) for x in self.p.stdout], daemon=True).start()
            got = self.q.get(timeout=40)
            if got != "ready": raise RuntimeError("kithand: " + got)
        def __call__(self, line):
            self.p.stdin.write(line + "\\n"); self.p.stdin.flush(); got = self.q.get(timeout=60); log("PAD", line, got)
            if got != "ok": raise RuntimeError(line + ": " + got)
        def close(self):
            try: self.p.stdin.close(); self.p.wait(20)
            finally: self.p.kill()
    def play(gid, name):
        l = KH("session/launch", {"game_id": gid, "target": "kit"}); time.sleep(20); s = KH("session")
        check(name, s.get("state") == "active" and (s.get("core_package") or {}).get("package_id") == pid, str(l)[:300]); return s.get("state") == "active"
    def stop():
        KH("session/stop", {"target": "kit"})
        for _ in range(30):
            time.sleep(1)
            if KH("session").get("state") == "idle": return
    prefs = kit("cat /media/fat/fogcast/state/FogCast/tenfoot.json 2>/dev/null; true")[1]; prefs = json.loads(prefs) if prefs else {}
    if prefs.get("setup_done") is not True: raise RuntimeError("the first-time setup is open on this kit")
    log("SURROUND setting", prefs.get("surround", "default (on)"))
    before = {"libraries": KH("library/settings").get("libraries"), "packages": req("/api/v1/target/core-packages", "kit-packages-before")}
    if not isinstance(before["libraries"], list): raise RuntimeError("no library list from the kit")
    (KF / "before.json").write_text(json.dumps(before)); (KF / "touched").touch(); hands = None
    try:
        rq = urllib.request.Request(ORIGIN + f"/api/v1/target/core-selections/{ME}", data=json.dumps({"package_id": pid}).encode(), headers={"Content-Type": "application/json"}, method="PUT")
        with op.open(rq, timeout=180) as r: log("select", r.status)
        kit(f"mkdir -p {KG}"); put(f"{KG}/ARKANOID.zip", Path("/mnt/emuhd/Games/Arcade/MAME/0.256/roms/arkanoid.zip").read_bytes())
        log("add folder", str(KH("library/settings", {"add_library": {"system": "arcade", "root": KG}}, "PATCH"))[:300])
        for _ in range(60):
            time.sleep(1)
            if KH("library/scan").get("running") is False: break
        found = KH("games?limit=10&availability=all&q=Arkanoid").get("games", []); log("GAMES", str(found)[:700])
        check("zip_alone_is_listed", len(found) == 1 and found[0].get("title") == "Arkanoid (W)" and found[0].get("system") == "arcade", str(found)[:300])
        gid = found[0]["id"]; hands = Hands()
        if play(gid, "zip_alone_starts"):
            hands("tap r 120"); time.sleep(1.5); hands("tap start 120"); time.sleep(6); hands("tap a 120"); time.sleep(1.5)
            a = shot("10-running"); time.sleep(1); b = shot("11-running"); said, text = says(b)
            check("running_no_message", b and not said, text); check("picture_moves", a and b and pixels(a) != pixels(b))
            hands("tap l 80"); time.sleep(2.5); c = shot("20-paused"); time.sleep(3); d2 = shot("21-paused"); said, text = says(c)
            check("message_while_paused", said, text); check("game_stands_still", c and d2 and pixels(c) == pixels(d2))
            time.sleep(8); shot("22-paused-dimmed")
            hands("tap l 80"); time.sleep(0.8); e = shot("30-resumed"); time.sleep(2); f = shot("31-resumed"); said, text = says(e)
            check("message_gone_after_resume", e and not said, text); check("game_runs_on", e and f and pixels(e) != pixels(f))
            hands("tap l 80"); time.sleep(2.5); check("second_pause", says(shot("40-paused"))[0]); stop()
            if play(gid, "starts_again"): said, text = says(shot("50-new-start")); check("new_start_is_not_paused", not said, text)
            stop()
        o = kit("tail -n 300 /run/fogcast/software/supervisor.log; dmesg | tail -n 40")[1]; (AD / "kit-log.txt").write_text(o)
    finally:
        try:
            if hands: hands.close()
        except Exception as x: log("hands", x)
        try: stop()
        finally: undo()
'''
if s.count(launch) != 1: sys.exit("smoke driver changed; not guessing")
code = s.replace(launch, pre + launch)
compile(code, str(SRC), "exec")
if "--compile" in sys.argv: print("compiles"); sys.exit(0)
sys.argv = [str(SRC)]; exec(compile(code, str(SRC), "exec"), {"__name__": "__main__", "__file__": str(SRC)})
