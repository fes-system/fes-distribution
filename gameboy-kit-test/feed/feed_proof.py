#!/usr/bin/env python3
"""feed_proof.py: does a late piece hang the DE25's FPGA controller (fes issue 96), and does a core that is handed over whole stay clear of that?

It runs on Powerboat inside the kit queue, on J8G only (Deano's yes of 2026-12-24 11:30 Sofia is for one hang of that kit):

    de25_pool.py --owner NAME --kit J8G --needs-video no --quiet --wait --run -- \\
        python3 -B feed_proof.py --run-dir DIR --fes CHECKOUT --module fes_feed.ko --sha256 SUM --game ID

It installs nothing. fes_feed goes into the running kernel and is gone after a restart. A game that is on the kit already is
started and stopped again and again, which is two FPGA loads each time:

    a  a few loads as they are: by the kernel, then by fes_feed in the same pieces
    b  the core whole, with CPU 0 busy for 30 of every 35 ms: 200 loads
    c  in pieces with the same busy CPU, then with pauses in chosen places and of random length, until one hangs or the list ends

A start can also fail because the core's own clock stands still although the FPGA took the core. That is another fault: such
starts are counted, and the test goes on.

The first hang ends it. Then it reads what can be read (the kit's logs, the FPGA's state over JTAG without changing anything,
the controller's answers to fes_feed's questions) and tries to load a core again. If that works it restarts the kit, else it
waits until somebody switches the kit off and on. In the end the kit must be as it was, by its restore record.
"""
import argparse
import csv
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import queue
import re
import signal
import subprocess
import sys
import threading
import time

KSSH = os.environ.get("DE25_KSSH", "/home/deano/lander-hilq/kits/kssh")
J8G, PORT = "TRWU8J8G", "3-11.1"  # the one kit that fes_feed may go into, and where its USB cable is
SERIAL = os.environ.get("DE25_SERIAL", J8G)  # the kit that the queue gave us, with the names that the queue has for it
KIT, KIT_ID = SERIAL[-3:], f"de25-{SERIAL[-3:].lower()}"
QUARTUS = pathlib.Path("/data/altera_pro/26.3/quartus/bin")
P = "/sys/module/fes_feed/parameters"
CORE = "/run/fes-de25-firmware/fes-runtime-core.rbf"  # where the kit's software keeps the core that is loaded
OWN = "http://127.0.0.1:8787/api/v1"
BUSY = {"hog_us": 30000, "rest_us": 5000}
# Name, fes_feed's settings, starts. "after" has bit n for a pause once the controller has n pieces: 2 is after 512 KiB, 4 after 1 MiB.
# The busy CPU did not make a piece late on J8G: a load waits for the first gap in the busy time, and all its pieces fit into that.
PLAN = [
    ("a driver", {}, 3),
    ("b whole, busy CPU", BUSY | {"whole": 1}, 100),
    ("c pieces, busy CPU", BUSY, 50),
    ("c 20 ms late after 512 KiB", {"after": 2, "pause_us": 20000}, 10),
    ("c 20 ms late after 1 MiB", {"after": 4, "pause_us": 20000}, 10),
    ("c 10 ms late after 512 KiB", {"after": 2, "pause_us": 10000}, 10),
    ("c 10 ms late after 1 MiB", {"after": 4, "pause_us": 10000}, 10),
    ("c 40 ms late after 512 KiB", {"after": 2, "pause_us": 40000}, 5),
    ("c 40 ms late after 1 MiB", {"after": 4, "pause_us": 40000}, 5),
    ("c up to 8 ms late", {"random_us": 8000}, 40),
    ("c 256 KiB pieces, 20 ms late after 768 KiB", {"piece_kib": 256, "after": 8, "pause_us": 20000}, 10),
    ("c 64 KiB pieces, busy CPU", BUSY | {"piece_kib": 64}, 20),
    ("c every piece 20 ms late", {"after": 0xFFFE, "pause_us": 20000}, 20),
    ("c up to 30 ms late", {"random_us": 30000}, 40),
]
PLAIN = {"whole": 0, "piece_kib": 512, "after": 0, "pause_us": 0, "random_us": 0, "hog_us": 0, "rest_us": 5000}
LOAD = re.compile(r"load (\d+): (\d+) bytes (whole|in pieces) result (-?\d+):((?: [a-z]\d+@\d+)*)")
NATIVE = (r"printf 'boot_id='; cat /proc/sys/kernel/random/boot_id; printf '\nkernel='; uname -r; "
          r"printf '\nmac='; cat /sys/class/net/eth0/address; printf '\nmounts\n'; "
          r"""awk '$2=="/" || $2=="/media/fat" || $2=="/run/fogcast/fesdata3"' /proc/mounts""")
AGENT = ('T=$(grep "^token" /media/fat/fogcast/agent.toml | cut -d= -f2 | xargs); '
         'curl -fsS -m 15 -H "Authorization: Bearer $T" http://127.0.0.1:8182')


class Trouble(Exception):
    """A step did not end well. stuck() finds out whether the FPGA is the reason."""


class Preflight(Exception):
    """The kit is not what this test needs. Nothing was changed."""


class Stopped(BaseException):
    """Somebody stopped this job. The kit is tidied up all the same, as far as it can be."""


def stopped(*_):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Stopped("stopped by hand")


def say(text):
    line = f"{datetime.datetime.now():%H:%M:%S} {text}"
    print(line, flush=True)
    with open(OUT / "log.txt", "a") as f:
        f.write(line + "\n")


def kit(cmd, data=None, timeout=60, binary=False):
    p = subprocess.run([KSSH, KIT, *(["-i"] if data is not None else []), cmd], input=data, capture_output=True, timeout=timeout,
                       stdin=subprocess.DEVNULL if data is None else None)
    if p.returncode:
        raise RuntimeError(f"kit, rc {p.returncode}: {cmd[:100]}: {(p.stderr or p.stdout).decode(errors='replace')[-300:]}")
    return p.stdout if binary else p.stdout.decode(errors="replace")


def own(path, method="", body=None, file=None, missing=False):
    """One call to the kit's own host. A refusal is an error, but with missing=True the answer 404 is None."""
    data = f"-H 'Content-Type: application/octet-stream' --data-binary @{file}" if file else "-H 'Content-Type: application/json' --data-binary @-" if body else ""
    text = kit(f"curl -sS -m 100 -w '\\n%{{http_code}}' {'-X ' + method if method else ''} {data} {OWN}/{path}", data=json.dumps(body).encode() if body else None, timeout=120)
    text, code = text.rsplit("\n", 1)
    if code == "404" and missing:
        return None
    if not code.startswith("2"):
        raise RuntimeError(f"{method or 'GET'} {path}: {code} {text[:300]}")
    return json.loads(text) if text.strip() else {}


def feed(name, value):
    kit(f"echo '{value}' > {P}/{name}")


def settings(wanted):
    s = PLAIN | wanted
    # The busy thread last when it starts and first when it stops, so that the rest is quick.
    order = [k for k in s if k != "hog_us"]
    kit("; ".join(f"echo {s[k]} > {P}/{k}" for k in (order + ["hog_us"] if s["hog_us"] else ["hog_us"] + order)))


def note(name, text):
    (OUT / name).write_text(text)
    return text


def boot():
    return kit("cat /proc/sys/kernel/random/boot_id", timeout=20).strip()


def pairs(phase, starts, wanted, look="", game=""):
    """Starts and stops the game, and writes down every load. Raises Trouble at the first that is not good.
    With look="look" each start is also looked at twice: LOOKS gets the start's number, the picture's, and the uptimes before and after it."""
    p = subprocess.Popen([KSSH, KIT, f"sh /tmp/feed/pairs.sh {starts} {game or ARGS.game} {look}"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x.rstrip("\n")) for x in p.stdout] and None or lines.put(None), daemon=True).start()
    good, sizes = 0, {}
    try:
        while True:
            try:
                line = lines.get(timeout=150)
            except queue.Empty:
                raise Trouble(f"{phase}: no word from the kit for 150 s") from None
            if line is None:
                break
            with open(OUT / "lines.txt", "a") as f:
                f.write(f"{phase}: {line}\n")
            if seen := re.match(r"[\d.]+ look (\d+) (\d) ([\d.]+) ([\d.]+)", line):
                LOOKS.append([int(seen[1]), int(seen[2]), float(seen[3]), float(seen[4])])
                continue
            if re.match(r"[\d.]+ wait ", line):
                continue
            if left := re.match(r"[\d.]+ left (\d+)", line):
                say(f"{phase}: the other {left[1]} starts are left out")
                starts -= int(left[1])
                continue
            step = re.match(r"([\d.]+) (start|stop|silent|failed) (\d*) ?(.*)", line)
            if not step:
                raise Trouble(f"{phase}: {line[:300]}")
            up, what, code, rest = step.groups()
            loads = LOAD.findall(rest)
            with open(OUT / "loads.csv", "a", newline="") as f:
                csv.writer(f).writerows([phase, json.dumps(wanted), up, what, code, *x] for x in loads or [("", "", "", "", "")])
            if any(x[3] != "0" for x in loads) or code != "200" and what not in ("silent", "failed"):
                raise Trouble(f"{phase}, load {good + 1}: {line[:1500]}")
            good += 2 if what in ("silent", "failed") else 1
            if what == "failed":
                say(f"{phase}: a start failed after a good FPGA load: {line[:900]}")
            if what == "silent":
                SILENT[phase] = SILENT.get(phase, 0) + 1
                say(f"{phase}: the core stayed silent after a good FPGA load: {line[:900]}")
                if sum(SILENT.values()) > ARGS.silent_limit:
                    raise Trouble(f"the core stayed silent more than {ARGS.silent_limit} times")
            for x in loads:
                sizes[f"{x[1]} {x[2]}"] = sizes.get(f"{x[1]} {x[2]}", 0) + 1
    finally:
        p.kill()
        COUNT[phase] = good
    if good != 2 * starts:
        raise Trouble(f"{phase}: only {good} of {2 * starts} loads, and the kit's end of the connection closed")
    say(f"{phase}: {good} loads, all good {json.dumps(sizes) if sizes else ''}; silent cores: {SILENT.get(phase, 0)} of {starts} starts")


def record(name, cmd):
    """Copies a stream of the kit to a file here for as long as it lasts."""
    with open(OUT / name, "ab") as f:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
    STREAMS.append(p)
    return p


def jtag(name):
    """The controller's own word about its state over the USB cable. It changes nothing."""
    if not ARGS.jtag or SERIAL != J8G:
        return
    usb = pathlib.Path(f"/sys/bus/usb/devices/{PORT}/serial")
    if not usb.exists() or usb.read_text().strip() != SERIAL:
        say(f"JTAG left out: {PORT} is not {SERIAL}")
        return
    cmd = [QUARTUS / "quartus_pgm", "-c", f"DE25-Nano [{PORT}-iface0]", "-m", "jtag", "--device=1", "--status"]
    for more in (["--status_type=CONFIG"], []):
        try:
            p = subprocess.run(cmd + more, capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            say(f"JTAG: {e!r}"[:300])
            return
        text = note(name, p.stdout + p.stderr)
        say(f"JTAG, rc {p.returncode}: " + " | ".join(x.strip() for x in text.splitlines() if re.search(r"state|error|status|version|major|minor", x, re.I))[:900])
        if p.returncode == 0:
            return


def tried(what, fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:  # noqa: BLE001
        say(f"{what}: {e!r}"[:400])
        return None


def ask(question):
    tried(question, feed, "ask", question)
    say("asked " + (tried(question, kit, f"cat {P}/ask") or "nothing came back").strip())


def stuck():
    """Is it the FPGA? Its driver says so. A kit that is gone for three minutes counts too: something in it hangs."""
    end = time.time() + 180
    while time.time() < end:
        try:
            last = kit(f"cat {P}/last 2>/dev/null || true", timeout=20)
            m = LOAD.search(last)
            return bool(m and m[4] != "0") or kit("dmesg | grep -c 'buffer claim failed' || true", timeout=20).strip() != "0"
        except Exception:  # noqa: BLE001
            time.sleep(5)
    say("the kit is off the network")
    return True


def readout():
    """Everything a stuck controller can still tell, the most fragile first. The kit stays on the network for some minutes only."""
    tried("settings", settings, {})
    say("last load: " + (tried("last", kit, f"cat {P}/last") or "").strip()[:1500])
    for name, cmd in {"hang-dmesg.txt": "dmesg", "hang-state.txt": "cat /proc/uptime /proc/loadavg /sys/class/fpga_manager/fpga0/state; grep -i svc /proc/interrupts; ps -o pid,stat,args 2>/dev/null || ps",
                      "hang-software.txt": "tail -c 60000 /run/fogcast/software/supervisor.log", "hang-runtime.txt": "tail -c 60000 /run/mister-runtime.events.json"}.items():
        text = tried(name, kit, cmd)
        if text is not None:
            note(name, text)
    jtag("hang-jtag.txt")
    for question in ("claim", "done", "reconfig-status", "claim", "config-status", "id", "claim", "done"):
        ask(question)


def revive():
    """A new start for the stuck controller, first as the kernel does it, then with the core whole. True if the FPGA took it."""
    for whole in (0, 1):
        ask("again")
        tried("settings", settings, {"whole": whole})
        try:
            kit(f"echo /tmp/feed/menu.rbf > {P}/load", timeout=60)
            say("the controller took a new core: " + kit(f"cat {P}/last").strip())
            return True
        except Exception as e:  # noqa: BLE001
            say(f"a new core, {'whole' if whole else 'in pieces'}: {e!r}"[:400])
    jtag("not-revived-jtag.txt")
    return False


def wait_restart(old, limit):
    end = time.time() + limit
    while time.time() < end:
        try:
            if boot() != old:
                return True
        except Exception:  # noqa: BLE001, S110
            pass
        time.sleep(5)
    return False


def wait_ready(limit=900):
    """Until the kit's software has settled: idle, no lease, and the same launcher for 20 s."""
    end, launcher, since = time.time() + limit, None, time.time()
    while time.time() < end:
        try:
            now = kit("pidof fogcast-tenfoot", timeout=20).strip()
            idle = '"state":"idle"' in kit(f"curl -s -m 10 {OWN}/session", timeout=20) and json.loads(kit(AGENT + "/v1/kit/lease", timeout=20)).get("state") == "free"
            if now != launcher or not idle:
                launcher, since = now, time.time()
            elif time.time() - since > 20:
                return
        except Exception:  # noqa: BLE001
            since = time.time()
        time.sleep(3)
    raise RuntimeError(f"the kit's software did not settle within {limit} s")


def snapshot(name):
    """The state that scripts/de25_restore.py compares, as the DE25 runners take it. They get the first part through a host of their own; it is the agent's answer."""
    agent, status, lease = (json.loads(kit(AGENT + path)) for path in ("/v1/health", "/v1/status", "/v1/kit/lease"))
    native = kit(NATIVE)
    host = {"ready": True, "target": {"reachable": True, "connection": {"target_id": agent.get("target_id"), "boot_id": agent.get("boot_id")}} | {k: agent.get(k) for k in ("ready", "artifacts", "software", "api_version")}}
    state = {"kit": KIT_ID, "serial": SERIAL if agent.get("target_id") == json.loads(RECORD.read_text())["target_id"] else "", "target_id": agent.get("target_id"), "boot_id": agent.get("boot_id"), "host_health": host, "agent_health": agent,
             "agent_status": status, "lease": lease, "native_readonly": native, "native_sha256": hashlib.sha256(native.encode()).hexdigest()}
    note(f"out/{name}", json.dumps(state, indent=1, sort_keys=True))
    return state


def load_tool(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


def compare(before, after):
    return load_tool(ARGS.fes / "scripts/de25_restore.py").verify(json.loads(RECORD.read_text()), before, after) | {"claim_token": TOKEN}


def verify(before, restarted):
    """The kit against the state before the test and its restore record. After a restart the record gets the new boot ID, as the DE25 runners do it."""
    for _ in range(6):
        after = snapshot("baseline-after.json")
        result = compare(before, after)
        if result["passed"]:
            break
        time.sleep(10)
    note("out/restore-verification.json", json.dumps(result, indent=1, sort_keys=True))
    say(f"restore check: {'passed' if result['passed'] else 'FAILED'}, {sum(result['checks'].values())} of {len(result['checks'])}; not good: {[k for k, ok in result['checks'].items() if not ok]}; boot ID changed: {result['boot_id_changed']}")
    if result["passed"] and restarted:
        tool = load_tool(ARGS.fes / "scripts/powerboat/de25_boot_rerecord.py")
        why = tool.eligibility(json.loads(RECORD.read_text()), after, result)
        say(f"the record keeps its boot ID: {why}" if why else f"the record has the new boot ID: {json.dumps(tool.rerecord(RECORD, after, pathlib.Path(sys.argv[0]).stem.replace('_', '-'), str(OUT)))}")
    return result["passed"]


def setup():
    kit("rm -rf /tmp/feed; mkdir -p /tmp/feed")
    kit("cat > /tmp/feed/pairs.sh", data=(HERE / "pairs.sh").read_bytes())
    if ARGS.peek:
        kit("cat > /tmp/feed/peek && chmod +x /tmp/feed/peek", data=ARGS.peek.read_bytes())
        say(kit("/tmp/feed/peek --here").strip() + ": " + kit("sha256sum /tmp/feed/peek").split()[0])
    record("kmsg.txt", [KSSH, KIT, "echo $$ > /tmp/feed/kmsg.pid; exec cat /dev/kmsg"])


def clear():
    """Nothing of ours stays in /tmp or runs on."""
    kit("kill $(cat /tmp/feed/kmsg.pid) 2>/dev/null; if [ -e /tmp/feed/debug/dynamic_debug ]; then echo 'func svc_pa_to_va -p' > /tmp/feed/debug/dynamic_debug/control; umount /tmp/feed/debug; fi; rm -rf /tmp/feed")


def preflight(*games):
    """Reads only. What the test needs must be there before anything changes."""
    if os.environ.get("DE25_SERIAL") != SERIAL or os.environ.get("DE25_POOL_HELD") != "1":
        raise Preflight(f"not started by the kit queue for {SERIAL}")
    if SERIAL != J8G and not ARGS.plain:
        raise Preflight(f"this job is for J8G, not for {KIT}")
    facts = kit("cat /sys/class/net/eth0/address /proc/version /proc/uptime /proc/sys/kernel/printk; cat /sys/class/fpga_manager/fpga0/name /sys/class/fpga_manager/fpga0/state; grep -c . /proc/modules; "
                f"for c in insmod rmmod curl mount sha256sum; do command -v $c || echo MISSING $c; done; ls -la {CORE}; dmesg | grep -c 'claim failed' || true")
    note("kit-facts.txt", facts)
    if "MISSING" in facts or "6.12.11-fes-de25-owner" not in facts or "operating" not in facts:
        raise Preflight("the kit is not as expected: " + " | ".join(facts.splitlines())[:600])
    if kit("grep fes_feed /proc/modules || true").strip():
        raise Preflight("fes_feed is in the kernel already")
    wait_ready(300)
    for name in games:
        game = json.loads(kit(f"curl -s -m 10 {OWN}/games/{name}"))
        if "error" in game:
            raise Preflight(f"the game is not on the kit: {json.dumps(game)[:300]}")
        note(f"game-{name}.json", json.dumps(game, indent=1))
    now = snapshot("baseline-before.json")
    checks = compare(now, now)["checks"]
    if not all(checks.values()):
        raise Preflight(f"the kit differs from its restore record: {[k for k, ok in checks.items() if not ok]}")
    return now


def tidy(undo):
    """After a test without a hang: the loop and the game stopped, the test's own changes undone, the module out, and nothing left in /tmp."""
    kit("kill $(cat /tmp/feed/pairs.pid) 2>/dev/null || true")
    end = time.time() + 180
    while '"state":"idle"' not in kit(f"curl -s -m 10 {OWN}/session") and time.time() < end:
        say("stopping the game: " + kit(f"curl -s -m 90 -H 'Content-Type: application/json' -d '{{}}' {OWN}/session/stop", timeout=100)[:200])
        time.sleep(3)
    clean = undone(undo)
    if kit("grep fes_feed /proc/modules || true").strip():
        settings({})
        kit("rmmod fes_feed")
    clear()
    say("the module is out: " + kit("grep fes_feed /proc/modules || echo yes").strip())
    return clean


def driver():
    """Puts fes_feed into the kit's running kernel. A restart, or tidy(), takes it out."""
    kit("cat > /tmp/feed/fes_feed.ko", data=ARGS.module.read_bytes())
    if ARGS.sha256 not in kit("sha256sum /tmp/feed/fes_feed.ko"):
        raise RuntimeError("the module changed on its way")
    kit("insmod /tmp/feed/fes_feed.ko")
    say("the module is in: " + kit("grep fes_feed /proc/modules").strip())


def feed_test():
    """The list, until the first hang."""
    tried("claims in the log", kit, "mkdir -p /tmp/feed/debug && mount -t debugfs none /tmp/feed/debug && echo 'func svc_pa_to_va +p' > /tmp/feed/debug/dynamic_debug/control")
    pairs("a kernel", 3, {})
    driver()
    for phase, wanted, starts in PLAN:
        if phase.startswith(ONLY):
            settings(wanted)
            pairs(phase, starts, wanted)
    say(f"NO HANG in {'these phases' if ARGS.only else 'the whole list'}")


def undone(undo):
    """Puts back what the test changed on the kit besides the kernel. False if that did not work: a person has to look then."""
    try:
        undo()
        return True
    except Exception as e:  # noqa: BLE001
        say(f"NOT PUT BACK: {e!r}")
        return False


def main(test=feed_test, check=lambda: None, undo=lambda: None):
    """One job in the kit queue. check() may refuse the kit before anything changes, and undo() puts back what test() changed, also after an error."""
    say(f"{pathlib.Path(sys.argv[0]).stem} on {SERIAL}, claim {TOKEN}")
    try:
        if ARGS.module and hashlib.sha256(ARGS.module.read_bytes()).hexdigest() != ARGS.sha256:
            raise Preflight("fes_feed.ko is another file")
        before = preflight(*filter(None, [ARGS.game]))
        check()
        old = before["boot_id"]
    except (Exception, Stopped) as e:  # noqa: BLE001
        say(f"not started: {e}")
        return 3
    state(mutated=True)
    if ARGS.serial_log:
        STREAMS.append(subprocess.Popen([sys.executable, ARGS.serial_log, "12"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    hang = ""
    try:
        setup()
        kit(f"cp {CORE} /tmp/feed/menu.rbf")
        say("the Menu core's file: " + kit("sha256sum /tmp/feed/menu.rbf; wc -c < /tmp/feed/menu.rbf").replace("\n", " "))
        test()
    except (Exception, Stopped) as e:  # noqa: BLE001
        hang = str(e) if stuck() else ""
        say(f"HANG: {hang}" if hang else f"STOPPED, but the FPGA is fine: {e!r}")
    note("counts.json", json.dumps({"loads": COUNT, "silent": SILENT, "hang": hang}, indent=1))
    if hang:
        tried("read-out", readout)
        alive = tried("revive", revive)
        tried("sync", kit, "sync", timeout=30)
        if alive:
            say("restarting the kit; no power switch needed so far")
            tried("restart", kit, "reboot", timeout=30)
            alive = wait_restart(old, 420)
        if not alive:
            say(f"WAITING FOR THE POWER SWITCH: {KIT} off, 10 seconds, on")
            if not wait_restart(old, 8 * 3600):
                say("nobody switched the kit within 8 hours")
                return 1
        say("the kit is back")
        wait_ready()
        if kit("grep fes_feed /proc/modules || true").strip():
            raise RuntimeError("fes_feed is still in the kernel after a restart")
        setup()
        clean = undone(undo)
        if ARGS.game:
            pairs("after the restart, by the kernel", 2, {})
        clear()
    else:
        clean = tidy(undo)
    wait_ready()
    ok = verify(before, bool(hang))
    note("verdict.json", json.dumps({"kit": KIT_ID, "serial": SERIAL, "claim_token": TOKEN, "restore_verified": ok, "loads": COUNT, "silent": SILENT, "hang": hang}, indent=1))
    say(f"DONE: {json.dumps(COUNT)}, silent cores: {json.dumps(SILENT)}, hang: {hang[:200] or 'none'}")
    return 0 if ok and clean else 1


def state(mutated):
    note("state.json", json.dumps({"kit": KIT_ID, "claimed": True, "mutated": mutated, "claim_token": TOKEN}))


def arguments(text, game=True):
    """The options that every job here has. With game=False the job brings its own game."""
    parser = argparse.ArgumentParser(description=text, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-dir", type=pathlib.Path, required=True)
    parser.add_argument("--fes", type=pathlib.Path, required=True, help="a checkout of fes, for its restore check")
    if game:
        parser.add_argument("--game", required=True, help="the ID of a game that is on the kit")
    parser.set_defaults(game="", plain=False, peek=None)
    parser.add_argument("--silent-limit", type=int, default=60, help="end the test when the core stayed silent more often than this")
    return parser


def feeding(parser, always=True):
    """Those of the jobs that put fes_feed into the kit's kernel. With always=False a job can do without it."""
    parser.add_argument("--module", type=pathlib.Path, required=always)
    parser.add_argument("--sha256", required=always, help="of the module")
    parser.add_argument("--serial-log", type=pathlib.Path, help="our recorder of the kit's serial console; it runs along")
    parser.add_argument("--jtag", action="store_true", help="read the state over the USB cable after a hang")
    return parser


def run(args, main=main, **job):
    """Runs one job with these arguments and ends the program."""
    global ARGS, HERE, OUT, TOKEN, RECORD
    ARGS, HERE, OUT, TOKEN = args, pathlib.Path(__file__).resolve().parent, args.run_dir.resolve(), os.environ.get("DE25_CLAIM_TOKEN", "")
    RECORD = pathlib.Path(os.environ.get("DE25_RESTORE_BASELINE", ""))
    (OUT / "out").mkdir(parents=True, exist_ok=False)
    signal.signal(signal.SIGTERM, stopped)
    state(mutated=False)
    try:
        code = main(**job)
    except Stopped as e:
        say(f"{e}, after the test itself: the kit may need its restore")
        code = 1
    finally:
        for stream in STREAMS:
            stream.terminate()
    sys.exit(code)


COUNT, SILENT, STREAMS, LOOKS = {}, {}, [], []

if __name__ == "__main__":
    options = feeding(arguments(__doc__))
    options.add_argument("--only", default="", help="a part of the list: what the names of its phases begin with, with ';' between them")
    given = options.parse_args()
    ONLY = tuple(x.strip() for x in given.only.split(";") if x.strip()) or ("",)
    if missing := [x for x in ONLY if not any(name.startswith(x) for name, *_ in PLAN)]:
        options.error(f"no phase is called {missing}; there are {[name for name, *_ in PLAN]}")
    run(given)
