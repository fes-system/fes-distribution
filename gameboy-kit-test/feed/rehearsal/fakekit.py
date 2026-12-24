"""fakekit.py: a pretend J8G for feed_proof.py: the kit's own host and agent on port 28787, and fes_feed's files under /tmp/fk/root.
HANG=n: the n-th load in pieces that comes late hangs (0: none). REVIVE=0: only the power switch helps. GONE=1: the kit is off the network after the hang. REFUSE=n: the host refuses the start after n loads.
FAILED=n,m: these starts end in an error of another kind, and Stop only works at the third try. MUTE=n: the same for the n-th start, which gets no answer at all. NOGAME=1: the game is not there. SILENT=5,9: at these starts the FPGA takes the core, but the core stays silent, and the Menu is loaded again.
For clock_proof.py: SLOW=n: the n-th start runs at half speed. STILL=n: it never gets past a picture that isn't the cartridge's. Every package but "old" reports its clocks, three words a second; PEEK=0 leaves the reader out, and with LOGS=1 the kit's runtime takes the words itself. What its host keeps is in fakestore.py.
GUN=stays: switching its USB port off does nothing. GUN=late: it comes back only when the port is switched on for the second time. GUN=lost: it never comes back. GUN=other: another device is in its place.
For kernel_proof.py (JOB=kernel) it starts through fakeboot.py. NOTREADY=1: its software does not come up on the new kernel. PIECES=n: the new kernel sends a core in n pieces. SAME=1: the software takes a kernel that its record does not name. ODD=1: the new kernel complains about something, ODD=mild: about something harmless. UPDATE=x: an OS image waits for the next start."""
import hashlib, http.server, json, os, pathlib, random, shutil, struct, subprocess, sys, threading, time, uuid, zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from mkcart import glyph
R = pathlib.Path("/tmp/fk/root"); P = R / "sys/module/fes_feed/parameters"; HANG = int(os.environ.get("HANG", "3")); REVIVE = os.environ.get("REVIVE", "1") == "1"; GONE = os.environ.get("GONE") == "1"
KERNEL = os.environ.get("JOB") == "kernel"; NOTES = {x: f"{x} kernel\n" for x in ("old", "new")}
if KERNEL: import fakeboot
STORE = None
if os.environ.get("JOB") in ("leftovers", "clock"): import fakestore as STORE
K = {"kernel": "old", "up": 0, "state": "idle", "late": 0, "hung": False, "uncertain": False, "loads": 0, "starts": 0, "on": True, "boot": str(uuid.uuid4()), "since": 0, "runs": None, "said": 0}
def uptime(): return float((R / "proc/uptime").read_text().split()[0])
def screen():
    """The test cartridge's screen as a picture: it counts its frames since the start."""
    still = str(K["starts"]) == os.environ.get("STILL")
    n = int((uptime() - K["since"]) * 59.7275 / (2 if str(K["starts"]) == os.environ.get("SLOW") else 1)); lines = [""] * 18
    for r, x in {0: "FES GAME BOY TEST", 1: "MODEL 01 SPEED FF V1", 8: "READING   0004", 9: "BAD 0000 FIRST 0000", 13: f"STARTS    {K['starts']:04X}", 16: f"FRAMES    {n & 65535:04X}", 17: "RESULT RUNNING"}.items(): lines[r] = "" if still else x
    if still: lines[7] = "    8  8  8  8"
    rows = b"".join(b"\0" + bytes(0 if glyph(lines[y // 8].ljust(20)[x // 8])[y % 8] >> (7 - x % 8) & 1 else 248 for x in range(160)) for y in range(144))
    part = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 160, 144, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
def software():
    """The kit's software starts. It takes only the kernel that its record names."""
    K["up"] = 0; (R / "launcher").unlink(missing_ok=True); (R / "run/fogcast/software").mkdir(parents=True, exist_ok=True)
    if json.loads((R / "usr/share/fes/kernel-modules.json").read_text())["kernel_notes_sha256"] != hashlib.sha256(NOTES[K["kernel"]].encode()).hexdigest() and not os.environ.get("SAME"):
        with open(R / "run/fogcast/software/supervisor.log", "a") as f: f.write("mister-runtime: unavailable: running kernel differs from programming receipt\n")
    elif not (os.environ.get("NOTREADY") and K["kernel"] == "new"): K["up"] = time.time(); (R / "launcher").write_text("321\n")
def start(kernel="old"):
    for pid in (R / "tmp/feed/busy.pids").read_text().split() if (R / "tmp/feed/busy.pids").exists() else []: subprocess.run(["kill", "-9", pid])
    for d in ("tmp", "run", "sys/module/fes_feed"): shutil.rmtree(R / d, ignore_errors=True)
    for d in ("tmp", "proc/sys/kernel/random", "proc/sys/vm", "sys/kernel", "sys/class/net/eth0", "sys/class/fpga_manager/fpga0", "run/fes-de25-firmware", "run/fogcast/software", "media/fat/fogcast", "usr/share/fes"): (R / d).mkdir(parents=True, exist_ok=True)
    K.update(boot=str(uuid.uuid4()), hung=False, uncertain=False, state="idle", on=True, kernel=kernel)
    complaints = "[    2.000000] mmc0: error -110 whilst initialising\n" + ("" if kernel == "old" else {"1": "[    2.500000] arm-smmu-v3: event 0x10 timeout\n", "mild": "[    2.500000] dwmmc: failed to get optional clock\n"}.get(os.environ.get("ODD"), ""))
    for f, t in {"sys/kernel/notes": NOTES[kernel], "usr/share/fes/kernel-modules.json": pathlib.Path("/tmp/fk/record-old.json").read_text(), "proc/cmdline": "console=ttyS0,115200 root=/dev/mmcblk0p2 rw rootwait\n", "dmesg": f"[    1.000000] Booting Linux\n{complaints}", "kmsg": ""}.items(): (R / f).write_text(t)
    for f, t in {"proc/sys/kernel/random/boot_id": K["boot"] + "\n", "proc/version": "Linux version 6.12.11-fes-de25-owner (FES@de25-owner)\n", "proc/modules": "", "proc/uptime": "100.00 50.00\n", "proc/sys/kernel/printk": "7 4 1 7\n", "proc/mounts": "/dev/root / ext4 rw 0 0\n", "sys/class/fpga_manager/fpga0/name": "Stratix10 SOC FPGA Manager\n",
                 "sys/class/fpga_manager/fpga0/state": "operating\n", "sys/class/net/eth0/address": "02:69:84:5a:00:43\n", "run/fogcast/software/supervisor.log": "log\n", "run/mister-runtime.events.json": "{}\n", "media/fat/fogcast/agent.toml": 'token = "x"\n'}.items(): (R / f).write_text(t)
    (R / "run/fes-de25-firmware/fes-runtime-core.rbf").write_bytes(b"M" * 1294336); plugs(all=True); software()
def plugs(all=False):
    """The kit's USB devices: a hub with a stick, and behind port 1 of the hub the light gun, a hub of its own with two devices."""
    D = R / "sys/bus/usb/devices"; off = D / "1-1:1.0/1-1-port1/disable"; how = os.environ.get("GUN", "")
    if all: shutil.rmtree(D, ignore_errors=True); off.parent.mkdir(parents=True); off.write_text("0\n"); K["on again"] = 0
    gone = off.read_text().strip() == "1"; K["on again"] += not gone and not all
    for place, what in {"usb1": "1d6b:0002", "1-1": "05e3:0610", "1-1.4": "0bda:a728", "1-1.1": "0424:2512", "1-1.1.1": "16d0:1097", "1-1.1.2": "046d:c31c" if how == "other" else "16c0:0f39"}.items():
        if gone and place.startswith("1-1.1") and how != "stays": shutil.rmtree(D / place, ignore_errors=True)
        elif not gone and (all or not (how == "lost" or how == "late" and K["on again"] < 2)):
            (D / place).mkdir(exist_ok=True); (D / place / "idVendor").write_text(what[:4] + "\n"); (D / place / "idProduct").write_text(what[5:] + "\n")
def value(n): return int((P / n).read_text())
def load(size):
    """One FPGA load as fes_feed notes it; False if the controller hangs."""
    if K["uncertain"] or not K["on"]: return False
    pieces = int(os.environ.get("PIECES", "1")) if K["kernel"] == "new" else -(-size // 524288)
    with open(R / "kmsg", "a") as f: f.write("6,1,1,-;fpga_manager fpga0: writing fes-runtime-core.rbf to Stratix10 SOC FPGA Manager\n" + "7,2,2,-;svc_pa_to_va: claim back P-addr=0x1ff80000\n" * pieces)
    if not P.exists(): return True
    K["loads"] += 1; whole = value("whole"); late = not whole and (value("hog_us") or value("pause_us") or value("random_us")); K["late"] += bool(late)
    K["hung"] = K["hung"] or bool(late and HANG and K["late"] == HANG); K["uncertain"] = K["hung"]
    (P / "last").write_text(f"load {K['loads']}: {size} bytes {'whole' if whole else 'in pieces'} result {-14 if K['hung'] else 0}: s1@300 a2@400 c1@500 a{32 if K['hung'] else 4}@{2048574 if K['hung'] else 9000} e0@9500\n"); return not K["hung"]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def store(s, body=b""):
        """The request answered by the pretend store, if there is one and it knows the call."""
        found = STORE and s.path.startswith("/api/v1/") and STORE.answer(s.command, s.path, body or None)
        if found and found[0] == 204: s.send_response(204); s.end_headers()
        elif found: s.out(*found)
        return found
    def out(s, code, d): b = json.dumps(d, separators=(",", ":")).encode(); s.send_response(code); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        p = s.path
        if s.store(): return
        if p.startswith("/v1/display/stream"): s.stream()
        elif p == "/api/v1/session": s.out(200, {"id": "a", "state": K["state"]})
        elif p.startswith("/api/v1/games/"): s.out(*((404, {"error": {"code": "ROM_NOT_FOUND"}}) if os.environ.get("NOGAME") else (200, {"id": p.split("/")[-1], "title": "FES Grey Test"})))
        elif p == "/v1/health": s.out(200, {"target_id": "e2a51a4f-bae2-4041-a4e4-51f6774d4e45", "ready": bool(K["up"]), "boot_id": K["boot"], "artifacts": {"image_sha256": "ab" * 32}, "software": {"active_bundle": "05783db8"}, "api_version": "1"})
        elif p.startswith("/api/v1/session/frame"):
            b = screen(); s.send_response(200); s.send_header("Content-Length", str(len(b))); s.send_header("X-FES-Package-ID", K["runs"] or ""); s.end_headers(); s.wfile.write(b)
        elif p == "/fake/peek":
            # As peek.c has it: the shell, then the words since the last time.
            now = uptime(); new = int(now) - int(K["said"] or now); K["said"] = K["said"] and now
            text = "shell 1.12 control 00000001 gpo 00000000 gpi 5ca1ab1e status 0000002a display 00000000 reply 00000000 fault 00000000 picture 00a00090 aspect 000a0009\n" + "P=05667c25\nP=20bf0402\nP=40000105\n" * new
            s.send_response(200); s.send_header("Content-Length", str(len(text))); s.end_headers(); s.wfile.write(text.encode())
        elif p == "/v1/status": s.out(200, {"state": "idle"})
        elif p == "/v1/kit/lease": s.out(200, {"state": "free"})
    def stream(s):
        """What the network video page asks for: nothing while the kit is off, 503 until its launcher has been ready for a while, then pictures without end, in chunks as Go sends them."""
        boot = K["boot"]
        if not K["on"]: s.close_connection = True; return
        if not K["up"] or time.time() - K["up"] < 5: s.out(503, {"error": {"code": "KIT_STARTING"}}); return
        s.protocol_version = "HTTP/1.1"; s.send_response(200); s.send_header("Transfer-Encoding", "chunked"); s.end_headers()
        while K["on"] and K["up"] and K["boot"] == boot: s.wfile.write(b"10000\r\n" + bytes(65536) + b"\r\n"); time.sleep(0.1)
        s.wfile.write(b"10000\r\n" + bytes(1000)); s.close_connection = True  # it ends in the middle of a picture
    def do_PUT(s):
        s.store(s.rfile.read(int(s.headers.get("Content-Length", 0))))
    do_PATCH = do_DELETE = do_PUT
    def do_POST(s):
        body = s.rfile.read(int(s.headers.get("Content-Length", 0))); p = s.path; time.sleep(0.01)
        if s.store(body): return
        if p.endswith("/launch") and K["loads"] == int(os.environ.get("REFUSE", "-1")): s.out(409, {"error": {"code": "BUSY"}}); return
        if p.endswith("/launch"):
            K["starts"] += 1; K["since"] = uptime(); K["runs"] = STORE.started(json.loads(body)["game_id"]) if STORE else ""; reports = STORE and K["runs"] != os.environ["OLD"]
            K["said"] = uptime() - 1 if reports and not os.environ.get("LOGS") else None
            if reports and os.environ.get("LOGS"): K["events"] = K.get("events", []) + ["P=05667c25", "P=20bf0402", "P=40000105"]; (R / "run/mister-runtime.events.json").write_text(json.dumps({"events": [{"kind": "core.uart", "detail": {"line": x, "overflow": False}} for x in K["events"]]}))
        if p.endswith("/launch") and str(K["starts"]) in os.environ.get("SILENT", "").split(","):
            load(2048000); time.sleep(0.3); load(1294336); time.sleep(0.3); load(1294336)
            with open(R / "run/fogcast/software/supervisor.log", "a") as f: f.write("mister-runtime operation=load_core phase=failure system= core=mister.gameboy error=io_failed message=deadline exceeded: the core has not " + ("acknowledged a word, GPI 0x2acc0025" if reports else "taken the last GPO word, GPO 0x00000000") + "\n")
            s.out(500, {"error": {"code": "MISTER_UNAVAILABLE", "message": "MiSTer is unavailable"}}); return
        if p.endswith("/launch") and str(K["starts"]) == os.environ.get("MUTE"): load(2048000); K.update(state="failed", refuse=2); time.sleep(0.5); s.close_connection = True; return
        if p.endswith("/launch") and str(K["starts"]) in os.environ.get("FAILED", "").split(","): load(2048000); K.update(state="failed", refuse=2); s.out(500, {"error": {"code": "RUNTIME_TIMEOUT"}}); return
        if p.endswith("/stop") and K.get("refuse"): K["refuse"] -= 1; s.out(409, {"error": {"code": "RECOVERY_REQUIRED"}}); return
        if p.endswith("/launch"): ok = load(2048000); K["state"] = "active" if ok else "failed"; s.out(200 if ok else 502, {"state": K["state"]})
        elif p.endswith("/stop"): ok = load(1294336); K["state"] = "idle" if ok else "failed"; s.out(200 if ok else 502, {"state": K["state"]})
        elif p == "/fake/ask":
            q = (P / "ask").read_text().strip()
            if q == "again": K["uncertain"] = False
            (P / "ask").write_text(f"{q}: {4 if K['hung'] else 0} 7ff 0 0 in 101180 us, words 00000000\n"); s.out(200, {})
        elif p == "/fake/load":
            if K["hung"] and REVIVE: K["hung"] = False
            ok = load(1294336); s.out(200 if ok else 500, {})
        elif p == "/fake/software": time.sleep(1); software(); s.out(200, {})
        elif p == "/fake/port": plugs(); s.out(200, {})
        elif p == "/fake/reboot":
            s.out(200, {}); K["on"] = False
            if KERNEL: fakeboot.boot("Warm", lambda new: start("new" if new else "old"))
            elif not K["hung"]: time.sleep(3); start()
        elif p == "/fake/switch": start(); s.out(200, {})
start()
if STORE: STORE.fill()
server = http.server.ThreadingHTTPServer(("127.0.0.1", 28787), H)
if KERNEL: threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8182), H).serve_forever, daemon=True).start()
def person():
    while True:
        time.sleep(1); log = next(iter(pathlib.Path("/tmp/fk/run").glob("log.txt")), None)
        if GONE and K["hung"]: K["on"] = False
        (R / "off").unlink(missing_ok=True) if K["on"] else (R / "off").touch()
        if log and "WAITING FOR THE POWER SWITCH" in log.read_text() and (K["hung"] or not K["on"]): time.sleep(3); start()
threading.Thread(target=person, daemon=True).start(); server.serve_forever()
