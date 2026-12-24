"""mock2.py: gb2() or, with JOB=gb5, gb5() against the real kit host (fogcast-api -kit on :18787) and a pretend launcher, core and PC host.
SILENT=1,3: these starts leave the core silent. STILL=2: this one comes up, but stays on the Game Boy's boot screen. The test must note them and make them again."""
import array, io, json, os, pathlib, re, subprocess, sys, time, traceback, urllib.error, urllib.parse, urllib.request, wave
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); G = pathlib.Path("/tmp/gb2"); os.environ["GB2"] = str(G); os.environ["C_KIT"] = "D25"
SPEED = float(os.environ.get("SPEED", "5")); _t0 = time.time(); _time = time.time; _sleep = time.sleep; os.environ["SPEED"] = str(SPEED)
class T:
    def __getattr__(s, k): return getattr(sys.modules["time"], k)
    def time(s): return _t0 + (_time() - _t0) * SPEED
    def sleep(s, d): _sleep(d / SPEED)
time = T()
from mkcart import glyph
K = pathlib.Path("/tmp/kt2"); subprocess.run(["rm", "-rf", str(K)]); DIR = os.environ.get("JOB", "gb2"); OUT = K / "out"; OUT.mkdir(parents=True); (K / "cart").mkdir(); API = "http://pc"; DATA = "/data"; ME = "mister.gameboy"; KIT = "D25"; PKG = pathlib.Path("/x/" + "37" * 32 + ".fcore")
for f in ("read_cart.py", "mkcart.py", "gbasm.py"): (K / "cart" / f).write_bytes((HERE.parent / f).read_bytes())
(K / "cart" / "kithand").write_bytes(b"\x7fELF")
UP, DOWN, LEFT, RIGHT, A, B, START, SELECT = range(100, 108); ids, LAST, rows = set(), [0], []
S = G / "state.json"; S.write_text(json.dumps(dict(q="", typing=False, focus=None, game=None, starts={}, titles=dict(grey="fes grey test", colour="fes colour test"), bench=False, held=0, seen=0)))
st = lambda: json.loads(S.read_text())
def note(kind, label, ok, detail, **x):
    rows.append((kind, label, ok)); print({None: "INFO", True: "PASS", False: "FAIL"}[None if ok is None else bool(ok)], f"{label} [{kind}] {detail}"[:330], flush=True); return ok
def guard(kind, label, fn, *a):
    try: return fn(*a)
    except Exception as e: note(kind, label, False, f"{type(e).__name__}: {e}"); traceback.print_exc()
def png(w, h, px, scale=False):
    v = "scale=800:720:flags=bilinear,pad=1280:720:240:0:black" if scale else "null"
    return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-i", "/dev/stdin", "-vf", v, "-f", "image2pipe", "-c:v", "png", "-"], input=px, capture_output=True).stdout
def wall(d):
    """The first tile of the SYSTEMS wall, where a kit with the usual safe area shows it. The launcher reads the count when its home opens or comes back, not in between. OLDCOUNT: only what core entries hold, cut short beside the badge, as before that change."""
    if d.get("count") is None:
        d["count"] = json.load(urllib.request.urlopen("http://127.0.0.1:18787/api/v1/games/window?platform=gb&platform=gbc&availability=all&grouped=1&limit=1"))["total"]; S.write_text(json.dumps(d))
    glyphs = {c: b for b, c in PIXEL.items()}; out = bytearray(bytes([16, 20, 64]) * (1280 * 720)); n = d["count"]
    for y in range(112, 260): out[3 * (1280 * y + 320):3 * (1280 * y + 534)] = bytes([150, 150, 166]) * 214
    for x0, text in ((332, "No g..." if os.environ.get("OLDCOUNT") else f"{n} game" + "s" * (n > 1) if n < 10 else str(n)), (458, "PORT")):
        for i, c in enumerate(text):
            for y in range(16):
                for x in range(16):
                    if c != " " and glyphs[c][y // 2] >> (7 - x // 2) & 1: at = 3 * ((236 + y) * 1280 + x0 + 16 * i + x); out[at:at + 3] = bytes([70, 70, 90])
    return png(1280, 720, bytes(out))
def screen(source):
    d = st(); g = d["game"]
    if not g and d.get("wall") and not d.get("core"): return wall(d)
    if not g or d["bench"] and source == "display": return png(1280, 720, bytes([20, 20, 40] * (1280 * 360) + [250, 220, 0] * (1280 * 360)))
    if d.get("still"): return png(160, 144, b"\xf8\xfc\xf8" * (160 * 144), source == "display")  # the Game Boy's boot screen without its logo
    c = g == "colour"; f = int((_time() - d["t"]) * SPEED * 59.7); rnd = f // 60; n = d["starts"][g]; L = [""] * 18
    for r, t in {0: "FES GAME BOY TEST", 1: f"MODEL {'11' if c else '01'} SPEED {'FE' if c else 'FF'} V1", 3: "OAM DMA  OK", 4: "VRAM DMA " + ("OK" if c else "N/A"), 5: "HBL DMA  " + ("OK" if c else "N/A"), 7: "ROM BANKS 0008", 8: "READING   0004", 9: "BAD 0000 FIRST 0000", 10: f"ROUNDS    {rnd:04X}",
                 12: "SAVED RAM " + ("OK" if n > 1 else "NEW"), 13: f"STARTS    {n:04X}", 15: f"PADS {d['held']:02X} SEEN {d['seen']:02X}", 16: f"FRAMES    {f & 65535:04X}", 17: "RESULT " + ("PASS" if rnd else "RUNNING")}.items(): L[r] = t
    out = bytearray()
    for y in range(144):
        row = L[y // 8].ljust(20)
        for x in range(160): out += b"\0\0\0" if glyph(row[x // 8])[y % 8] >> (7 - x % 8) & 1 else b"\xf8\xfc\xf8"
    return png(160, 144, bytes(out), source == "display")
kitpk = {"packages": [{"package_id": "aa" * 32, "descriptor": {}}], "selections": [{"core_id": "fes.sms", "package_id": "aa" * 32}]}
class Host:
    class opener:
        @staticmethod
        def open(r, timeout=0):
            u = r if isinstance(r, str) else r.full_url; m = "GET" if isinstance(r, str) else r.get_method()
            if "/frame" in u: return io.BytesIO(screen(re.search("source=(\\w+)", u)[1]))
            if m == "GET" and u.endswith("/target/core-packages"): return io.BytesIO(json.dumps(kitpk).encode())
            b = json.loads(r.data) if getattr(r, "data", None) else None; print("   pc", m, u, b)
            if m == "PUT":
                for key, x in (("packages", {"package_id": b["package_id"], "descriptor": {}}), ("selections", {"core_id": ME, "package_id": b["package_id"]})): kitpk[key] += [x] * (x not in kitpk[key])
                return io.BytesIO(json.dumps({"core_id": ME, "package_id": b["package_id"]}).encode())
            if m == "DELETE" and "core-selections" in u: kitpk["selections"] = [s for s in kitpk["selections"] if s["core_id"] != ME]; return io.BytesIO(b'{"core_id":"mister.gameboy"}')
            if m == "DELETE": kitpk["packages"] = [p for p in kitpk["packages"] if p["package_id"] not in u]; return io.BytesIO(b"")
            raise SystemExit("what is " + u)
    def req(s, p, d=None, timeout=0): return {}
host = Host(); made = {}; named = set(); gone = set(); NAMES = {"grey": "FES Grey Test.gb", "colour": "FES Colour Test.gbc"}; LOG = str(G / "kit.log")
pathlib.Path(LOG).write_text("tenfoot: menu present acknowledged seq=300 generation=4 displayed_sequence=50 path=present suppressed=2\n")
def refused():
    """The kit's log lines for the test's own pictures while the core has none, and for a few frames that the display refused."""
    lines = ['{"level":"INFO","msg":"request","method":"GET","path":"/v1/display/frame","status":422,"error_code":"UNSUPPORTED_OPERATION"}']
    lines += [f"tenfoot: menu present acknowledged seq={a} generation=4 displayed_sequence={b} path=present suppressed=2" for a, b in ((308, 55), (318, 62))]
    with open(LOG, "a") as f: f.writelines(x + "\n" for x in lines)
def kit(cmd, data=None, timeout=60, binary=False):
    print("   kit", cmd[:170], f"<{len(data)} bytes" if data and len(data) > 200 else data or "")
    d = st(); m = re.search(r"-X (\w+) .*?api/v1/([^']*)", cmd); r = None
    if m:
        w, p = m.groups()
        if p == "session": r = {"state": "active" if d["game"] else "launching" if d.get("failed") and _time() < d["failed"] else "idle"}
        elif p == "session/stop": d["game"] = None; S.write_text(json.dumps(d)); r = {"state": "idle"}
        elif p == "kit/local-cores": r = {"cores": [{"core_id": s["core_id"], "package_id": s["package_id"], "cartridge": True} for s in kitpk["selections"]]}
        elif p == "library/local-core-entry":
            b = json.loads(data); g = "grey" if b["game_id"].startswith("gb-") else "colour"
            if b["game_id"] not in [x["id"] for x in own("games?limit=10&availability=all&q=" + urllib.parse.quote(dict(grey="FES Grey Test", colour="FES Colour Test")[g])).get("games", [])]: return '{"error":{"code":"ROM_NOT_FOUND","message":"catalog game was not found"}}\n404'  # its folder is gone
            e = made.setdefault(g, dict(zip(NAMES, KLEFT))[g]); gone.discard(e); r = {"game_id": e, "media": [{"unit": 0, "role": "blob", "media_id": "bb", "name": NAMES[g]}]}
        elif p.startswith("debug/ui-events"): r = {"events": [e for e in d.get("events", []) if e["sequence"] > int(p.rpartition("=")[2])]}; refused()
        elif p == "library/core-entries" and w == "GET": r = {"entries": [{"game_id": e} for e in named]}
        elif p.startswith("library/core-entries/") and w == "GET":
            e = p.split("/")[-1]; g = next((g for g, x in made.items() if x == e and x not in gone), None)
            if not g: return '{"error":{"code":"ROM_NOT_FOUND","message":"catalog game was not found"}}\n404'
            r = {"game_id": e, "package_id": PKG.stem, "media": [{"unit": 0, "role": "blob", "media_id": "bb", "name": NAMES[g]}]}
        elif p.endswith("/media-name"):  # as the real host has it: a helper that got a name is an ordinary entry
            e = p.split("/")[-2]
            if e not in (*made.values(), "fpga-fes-grey-test-ef55f3306188"): return '{"error":{"code":"ROM_NOT_FOUND","message":"catalog game was not found"}}\n404'
            named.add(e); r = json.loads(data)
        elif p.startswith("library/core-entries/") and w == "DELETE":
            e = p.split("/")[-1]
            if e not in named: return '{"error":{"code":"ROM_NOT_FOUND","message":"catalog game was not found"}}\n404'
            named.discard(e); gone.add(e); r = {"game_id": e}
        if r is not None: return json.dumps(r) + "\n200"
    if cmd.startswith("fes-kit-software"): cmd = "/tmp/gb2/bin/" + cmd
    cmd = cmd.replace("/run/fogcast/fesdata3", "/tmp/gb2/fes").replace("/media/fat/fogcast/state", "/tmp/gb2/state").replace("/tmp/kithand", "/tmp/gb2/kithand").replace("127.0.0.1:8787", "127.0.0.1:18787")
    if data and b"/run/fogcast/fesdata3" in data: data = data.replace(b"/run/fogcast/fesdata3", b"/tmp/gb2/fes")
    q = subprocess.run(["sh", "-c", cmd], input=data, capture_output=True, timeout=timeout)
    if q.returncode: raise RuntimeError(f"kit command rc={q.returncode}: {q.stderr.decode()[:200]}")
    return q.stdout if binary else q.stdout.decode(errors="replace")
def shot(label, video=None): (OUT / f"{label}.png").write_bytes(screen("display")); return {"colours": 5}
def logsize(): return os.path.getsize(LOG)
def faults(at): return [l for l in open(LOG).read()[at:].splitlines() if "error" in l and not l.startswith(("tenfoot:", "rooms:"))]
def event(*a): raise SystemExit("event from the kit's own screen")
exec(compile(pathlib.Path("/home/user/fes-distribution/gameboy-kit-test/gb_tests.py").read_text(), "gb_tests.py", "exec"), globals())
if os.environ.get("BREAK"):  # an error in the middle: everything must still be undone
    def own_pads(*a): raise KeyboardInterrupt("stopped by the watchdog")
if os.environ.get("LEFT"):  # an earlier run whose kit hung during its first game: nothing of it is undone
    was = own_before([]); hands, games = own_setup([], was); own_play(hands, "lost", "grey", games["grey"]); hands.close(); os.environ["LEFT"] == "2" and own_libraries(was); d = st(); d.update(game=None, count=None, wall=False, core=False); S.write_text(json.dumps(d)); rows.clear(); print("the kit is back, with what that run left" + (", but its folders are out of the library" if os.environ["LEFT"] == "2" else ""))
try: globals()[DIR]()
except BaseException as e: print("ended by", type(e).__name__, e)
print("failures", [r for r in rows if r[2] is not None and not r[2]]); print("left in the folders", subprocess.run("find /tmp/gb2 -newer /tmp/gb2/bin/fes-kit-software | sort", shell=True, capture_output=True, text=True).stdout); print("packages", kitpk)
