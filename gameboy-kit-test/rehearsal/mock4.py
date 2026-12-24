"""mock4.py: gb4() with a pretend kit, cartridge and PC host. OLDSTOP=1: Stop can't end the stuck core, as before fes PR 1036. LOSE=1: ending it writes over the save. Both must show as FAIL.
SILENT=1,2: these starts stay silent, and with STILL=3 this one comes up and stays on the boot screen: the test must note them and make them again. Eleven silent ones in a row are more than it takes."""
import hashlib, json, os, pathlib, re, subprocess, sys, time, traceback
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); SPEED = 10.0
_time, _mono, _sleep, _t0 = time.time, time.monotonic, time.sleep, time.time()
class T:
    def __getattr__(s, k): return getattr(sys.modules["time"], k)
    def time(s): return _t0 + (_time() - _t0) * SPEED
    def monotonic(s): return _mono() * SPEED
    def sleep(s, d): _sleep(d / SPEED)
time = T()
from mkcart import glyph
K = pathlib.Path(os.environ.get("KT", "/tmp/kt4")); subprocess.run(["rm", "-rf", str(K)]); OUT = K / "out"; OUT.mkdir(parents=True); (K / "cart").mkdir(); (K / "games/gbc").mkdir(parents=True); W = pathlib.Path("/w"); DIR = "gb4"; API = "http://pc"; DATA = "/data"; ME = "mister.gameboy"; PKG = pathlib.Path("/x/" + "bf" * 32 + ".fcore")
(K / "cart/read_cart.py").write_bytes((HERE.parent / "read_cart.py").read_bytes()); (K / "games/gbc/FES Game Boy Color Test.gbc").write_bytes(b"rom")
ids, LAST, LOG, rows = set(), [0], "/log", []; kits = {"runs": None, "t": 0, "save": None, "saves": 0, "entry": PKG.stem, "events": [], "session": {}}
def note(kind, label, ok, detail, **x):
    rows.append((kind, label, ok)); print({None: "INFO", True: "PASS", False: "FAIL"}[None if ok is None else bool(ok)], f"{label} [{kind}] {detail}"[:330], flush=True); return bool(ok)
def guard(kind, label, fn, *a):
    try: return fn(*a)
    except Exception as e: note(kind, label, False, f"{type(e).__name__}: {e}"); traceback.print_exc()
def png(source):
    if kits.get("still"): return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0xf8fcf8:s=160x144", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout
    age = time.time() - kits["t"]; f = int(age * 59.7); rnd = int(age // 18); n = kits["starts"]; L = [""] * 18
    for r, t in {0: "FES GAME BOY TEST", 1: "MODEL 11 SPEED FE V1", 3: "OAM DMA  OK", 4: "VRAM DMA OK", 5: "HBL DMA  OK", 7: "ROM BANKS 0200", 8: "READING   0004", 9: "BAD 0000 FIRST 0000", 10: f"ROUNDS    {rnd:04X}", 12: "SAVED RAM " + ("OK" if n > 1 else "NEW"), 13: f"STARTS    {n:04X}",
                 15: "PADS 00 SEEN 00", 16: f"FRAMES    {f & 65535:04X}", 17: "RESULT " + ("PASS" if rnd else "RUNNING")}.items(): L[r] = t
    px = b"".join((b"\0\0\0" if kits["runs"] == PKG.stem and glyph(L[y // 8].ljust(20)[x // 8])[y % 8] >> (7 - x % 8) & 1 else b"\xf8\xfc\xf8") for y in range(144) for x in range(160))
    return subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "160x144", "-i", "/dev/stdin", "-f", "image2pipe", "-c:v", "png", "-"], input=px, capture_output=True).stdout
class Host:
    class opener:
        @staticmethod
        def open(u, timeout=0):
            import io
            return io.BytesIO(png(re.search("source=(\\w+)", u)[1]))
    def req(s, p, d=None, timeout=0):
        if p.endswith("/launch"):
            kits["tries"] = go = kits.get("tries", 0) + 1; silent, kits["still"] = (str(go) in os.environ.get(x, "").split(",") for x in ("SILENT", "STILL"))
            if silent: kits["log"] = "mister-runtime: the core has not taken the last GPO word, GPO 0x00000000\n"; return {"error": 500, "body": "MISTER_UNAVAILABLE"}
            kits.update(runs=kits["entry"], t=time.time(), log="", starts=kits["saves"] + 1); time.sleep(1)
            return {"state": "active", "core_package": {"package_id": kits["runs"], "core_id": ME}}
        return {"state": "active" if kits["runs"] else "idle", "core_package": {"package_id": kits["runs"]}}
    def cli(s, *a):
        print("   fogcast", *(pathlib.Path(x).name[:40] for x in a))
        if a[0] == "core-media-install": return 0, {"media_id": hashlib.sha256(pathlib.Path(a[1]).read_bytes()).hexdigest()}, ""
        if a[0] == "core-entry": return 0, {"game_id": "fpga-gbc"}, ""
        if a[0] == "core-select":
            if a[2] != kits["entry"]: return 1, {}, "the entry has another package"
            kits["entry"] = a[3]
        return 0, {}, ""
host = Host()
def same_boot(label): pass
def stop(label):
    if kits["runs"] != PKG.stem:
        time.sleep(max(0, 5 - (time.time() - kits["t"])))
        if os.environ.get("OLDSTOP"): time.sleep(120); return note("stop", label, False, "deadline exceeded")
        kits["events"].append({"kind": "mister_shell.save", "severity": "warn", "detail": {"message": "the core never finished reading its save; the last one stays"}})
        if os.environ.get("LOSE"): kits["save"] = "zeros"
    elif time.time() - kits["t"] > 4 and not kits["still"]: kits["saves"] += 1; kits["save"] = f"save{kits['saves']}"
    time.sleep(3); kits["runs"] = None; return note("stop", label, True, "idle")
def kit(cmd, data=None, timeout=60, binary=False):
    if cmd == "cat /run/mister-runtime.events.json": return json.dumps({"events": kits["events"]})
    if cmd.startswith("tail -c +"): return kits.get("log", "").encode()
    assert cmd == "dmesg" or "dynamic_debug/control" in cmd and not subprocess.run(["sh", "-n", "-c", cmd]).returncode, cmd
    if cmd != "dmesg": print("   kit", cmd)
    return "[ 1.0] kernel\n"
def manifest(): return {"./other": "1"} | ({"./mister.gameboy/save": kits["save"]} if kits["save"] else {})
def shot(label, video=None): return {"colours": 5}
def fields(): return {"state": "active", "source_frames_observed": 0}
def logsize(): return 0
def faults(at): return []
exec(compile((HERE.parent / "gb_tests.py").read_text(), "gb_tests.py", "exec"), globals())
try: gb4()
except BaseException as e: print("ended by", type(e).__name__, e)
print("failures", [r for r in rows if r[2] is not None and not r[2]])
