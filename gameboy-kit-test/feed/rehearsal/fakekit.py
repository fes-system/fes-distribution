"""fakekit.py: a pretend J8G for feed_proof.py: the kit's own host and agent on port 28787, and fes_feed's files under /tmp/fk/root.
HANG=n: the n-th load in pieces that comes late hangs (0: none). REVIVE=0: only the power switch helps. GONE=1: the kit is off the network after the hang. REFUSE=n: the host refuses the start after n loads.
NOGAME=1: the game is not there. SILENT=5,9: at these starts the FPGA takes the core, but the core stays silent, and the Menu is loaded again.
For clock_proof.py: SLOW=n: the n-th start runs at half speed. KEEPS=1: the new package can't be taken out again."""
import hashlib, http.server, json, os, pathlib, random, shutil, struct, subprocess, sys, threading, time, uuid, zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from mkcart import glyph
R = pathlib.Path("/tmp/fk/root"); P = R / "sys/module/fes_feed/parameters"; HANG = int(os.environ.get("HANG", "3")); REVIVE = os.environ.get("REVIVE", "1") == "1"; GONE = os.environ.get("GONE") == "1"
K = {"state": "idle", "late": 0, "hung": False, "uncertain": False, "loads": 0, "starts": 0, "on": True, "boot": str(uuid.uuid4()), "entry": "0d" * 32, "packages": ["0d" * 32, "aa" * 32], "since": 0, "runs": None}
def uptime(): return float((R / "proc/uptime").read_text().split()[0])
def screen():
    """The test cartridge's screen as a picture: it counts its frames since the start."""
    n = int((uptime() - K["since"]) * 59.7275 / (2 if str(K["starts"]) == os.environ.get("SLOW") else 1)); lines = [""] * 18
    for r, x in {0: "FES GAME BOY TEST", 1: "MODEL 01 SPEED FF V1", 8: "READING   0004", 9: "BAD 0000 FIRST 0000", 13: f"STARTS    {K['starts']:04X}", 16: f"FRAMES    {n & 65535:04X}", 17: "RESULT RUNNING"}.items(): lines[r] = x
    rows = b"".join(b"\0" + bytes(0 if glyph(lines[y // 8].ljust(20)[x // 8])[y % 8] >> (7 - x % 8) & 1 else 248 for x in range(160)) for y in range(144))
    part = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 160, 144, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
def start():
    shutil.rmtree(R / "tmp", ignore_errors=True); shutil.rmtree(R / "sys/module/fes_feed", ignore_errors=True)
    for d in ("tmp", "proc/sys/kernel/random", "sys/class/fpga_manager/fpga0", "run/fes-de25-firmware", "run/fogcast/software", "media/fat/fogcast"): (R / d).mkdir(parents=True, exist_ok=True)
    K.update(boot=str(uuid.uuid4()), hung=False, uncertain=False, state="idle", on=True)
    for f, t in {"proc/sys/kernel/random/boot_id": K["boot"] + "\n", "proc/version": "Linux version 6.12.11-fes-de25-owner (FES@de25-owner)\n", "proc/modules": "", "proc/uptime": "100.00 50.00\n", "proc/sys/kernel/printk": "7 4 1 7\n", "proc/mounts": "/dev/root / ext4 rw 0 0\n", "sys/class/fpga_manager/fpga0/name": "Stratix10 SOC FPGA Manager\n",
                 "sys/class/fpga_manager/fpga0/state": "operating\n", "mac": "02:69:84:5a:00:43\n", "run/fogcast/software/supervisor.log": "log\n", "run/mister-runtime.events.json": "{}\n", "media/fat/fogcast/agent.toml": 'token = "x"\n'}.items(): (R / f).write_text(t)
    (R / "run/fes-de25-firmware/fes-runtime-core.rbf").write_bytes(b"M" * 1294336)
def value(n): return int((P / n).read_text())
def load(size):
    """One FPGA load as fes_feed notes it; False if the controller hangs."""
    if K["uncertain"] or not K["on"]: return False
    if not P.exists(): return True
    K["loads"] += 1; whole = value("whole"); late = not whole and (value("hog_us") or value("pause_us") or value("random_us")); K["late"] += bool(late)
    K["hung"] = K["hung"] or bool(late and HANG and K["late"] == HANG); K["uncertain"] = K["hung"]
    (P / "last").write_text(f"load {K['loads']}: {size} bytes {'whole' if whole else 'in pieces'} result {-14 if K['hung'] else 0}: s1@300 a2@400 c1@500 a{32 if K['hung'] else 4}@{2048574 if K['hung'] else 9000} e0@9500\n"); return not K["hung"]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def out(s, code, d): b = json.dumps(d, separators=(",", ":")).encode(); s.send_response(code); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        p = s.path
        if p == "/api/v1/session": s.out(200, {"id": "a", "state": K["state"]})
        elif p.startswith("/api/v1/games/"): s.out(*((404, {"error": {"code": "ROM_NOT_FOUND"}}) if os.environ.get("NOGAME") else (200, {"id": p.split("/")[-1], "title": "FES Grey Test"})))
        elif p == "/v1/health": s.out(200, {"target_id": "e2a51a4f-bae2-4041-a4e4-51f6774d4e45", "ready": True, "boot_id": K["boot"], "artifacts": {"image_sha256": "ab" * 32}, "software": {"active_bundle": "05783db8"}, "api_version": "1"})
        elif p.startswith("/api/v1/library/core-entries/"): s.out(200, {"game_id": p.split("/")[-1], "core_id": "mister.gameboy", "package_id": K["entry"]})
        elif p == "/api/v1/core-packages": s.out(200, {"packages": [{"package_id": x, "entries": []} for x in K["packages"]]})
        elif p.startswith("/api/v1/session/frame"):
            b = screen(); s.send_response(200); s.send_header("Content-Length", str(len(b))); s.send_header("X-FES-Package-ID", K["runs"] or ""); s.end_headers(); s.wfile.write(b)
        elif p == "/v1/status": s.out(200, {"state": "idle"})
        elif p == "/v1/kit/lease": s.out(200, {"state": "free"})
    def do_PUT(s):
        b = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        if b["expected_package_id"] != K["entry"] or b["package_id"] not in K["packages"]: s.out(409, {"error": {"code": "STALE_REVISION"}}); return
        K["entry"] = b["package_id"]; s.out(200, {"package_id": K["entry"]})
    def do_DELETE(s):
        p = s.path.split("/")[-1]
        if p == K["entry"] or p not in K["packages"] or os.environ.get("KEEPS"): s.out(409, {"error": {"code": "BUSY"}}); return
        K["packages"].remove(p); s.send_response(204); s.end_headers()
    def do_POST(s):
        body = s.rfile.read(int(s.headers.get("Content-Length", 0))); p = s.path; time.sleep(0.01)
        if p == "/api/v1/core-packages": new = hashlib.sha256(body).hexdigest(); K["packages"].append(new); s.out(201, {"package_id": new}); return
        if p.endswith("/launch") and K["loads"] == int(os.environ.get("REFUSE", "-1")): s.out(409, {"error": {"code": "BUSY"}}); return
        if p.endswith("/launch"): K["starts"] += 1; K["since"] = uptime(); K["runs"] = K["entry"]
        if p.endswith("/launch") and str(K["starts"]) in os.environ.get("SILENT", "").split(","):
            load(2048000); time.sleep(0.3); load(1294336); time.sleep(0.3); load(1294336)
            with open(R / "run/fogcast/software/supervisor.log", "a") as f: f.write("mister-runtime operation=load_core phase=failure system= core=mister.gameboy error=io_failed message=deadline exceeded: the core has not taken the last GPO word, GPO 0x00000000\n")
            s.out(500, {"error": {"code": "MISTER_UNAVAILABLE", "message": "MiSTer is unavailable"}}); return
        if p.endswith("/launch"): ok = load(2048000); K["state"] = "active" if ok else "failed"; s.out(200 if ok else 502, {"state": K["state"]})
        elif p.endswith("/stop"): ok = load(1294336); K["state"] = "idle" if ok else "failed"; s.out(200 if ok else 502, {"state": K["state"]})
        elif p == "/fake/ask":
            q = (P / "ask").read_text().strip()
            if q == "again": K["uncertain"] = False
            (P / "ask").write_text(f"{q}: {4 if K['hung'] else 0} 7ff 0 0 in 101180 us, words 00000000\n"); s.out(200, {})
        elif p == "/fake/load":
            if K["hung"] and REVIVE: K["hung"] = False
            ok = load(1294336); s.out(200 if ok else 500, {})
        elif p == "/fake/reboot":
            s.out(200, {}); K["on"] = False
            if not K["hung"]: time.sleep(3); start()
        elif p == "/fake/switch": start(); s.out(200, {})
start(); server = http.server.ThreadingHTTPServer(("127.0.0.1", 28787), H)
def person():
    while True:
        time.sleep(1); log = next(iter(pathlib.Path("/tmp/fk/run").glob("log.txt")), None)
        if GONE and K["hung"]: K["on"] = False
        (R / "off").unlink(missing_ok=True) if K["on"] else (R / "off").touch()
        if log and "WAITING FOR THE POWER SWITCH" in log.read_text() and (K["hung"] or not K["on"]): time.sleep(3); start()
threading.Thread(target=person, daemon=True).start(); server.serve_forever()
