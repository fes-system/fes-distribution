#!/usr/bin/env python3
"""kernel_proof.py: does J8G start with another kernel, and does that one load cores as it should (fes PR 1070)?

It runs on Powerboat inside the kit queue, on J8G only (Deano's yes of 2026-12-24 13:41 Sofia is for one start of the new kernel):

    de25_pool.py --owner NAME --kit J8G --needs-video no --wait --run -- \\
        python3 -B kernel_proof.py --run-dir DIR --fes CHECKOUT --kernel BUILD --game ID [--second ID]

BUILD is the output of scripts/de25_kernel_platform.py, and CHECKOUT the source it came from. The kernel goes on the card's FAT
partition under a name of its own, beside the one the kit starts with. After a restart this job stops the countdown of the kit's
U-Boot over the serial console and types the steps of the kit's boot script with the other name. No file that a start reads is
changed, so the next restart, whatever its reason, takes the kit's own kernel again. U-Boot's own `bootcmd` is never used here: when
the card fails, it goes on to the flash and saves its environment there.

The kit's software loads a core only on the kernel that its image names: /usr/share/fes/kernel-modules.json has the checksum of
/sys/kernel/notes. A card with the new kernel has an image that names it. Here the kit keeps its image, so its software must refuse
the new kernel at first. Then the new kernel's record goes over that one file, in memory, and the software starts again.

It has to come up while the network video page is open, and every core has to reach the FPGA in one piece: half of the starts on a
quiet kit, the other half with eight ordinary programs that never sleep. In the end the kit starts with its own kernel again, the
file is deleted, and the kit must be as it was. What only the new kernel complains about is listed; some of it makes the test fail.
"""
import datetime
import fcntl
import json
import os
import pathlib
import re
import select
import sys
import termios
import threading
import time
import urllib.error
import urllib.request
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import feed_proof as job  # noqa: E402

UART_LOCK = pathlib.Path(os.environ.get("DE25_UART_LOCK", "/home/deano/kit-status/de25-TRWU8J8G-UART.lock"))
IMAGE = "Image.pr1070"
RECORD = "/usr/share/fes/kernel-modules.json"
CMDLINE = "console=ttyS0,115200 root=/dev/mmcblk0p2 rw rootwait"  # what the boot script gives the kernel
PROMPT = rb"\nSOCFPGA_AGILEX5 # "
DTB = "socfpga_agilex5_de25_nano.dtb"
START_FILES = f"Image {DTB} boot.scr.uimg splash.rbf u-boot.itb FES/LINUX.ITB FES/BOOT.CFG"
# The boot script of J8G's card, whose steps start() types.
SCRIPT = "b38747a4b43abcc04d84b8f46ea514594e9cc59c8188633e4d24ba36da3728ef"
MARK = "fes: from here on each load counts"
# What a healthy kernel does not say. A person has to look at any other complaint that only the new one has.
SERIOUS = re.compile(r"bug:|warning:|oops|call trace|stall|hung|panic|claim failed|smmu.*(event|fault)|stratix10|fpga", re.I)
NEW, OLD, BEFORE, SEEN, COMPLAINTS, DONE = {}, {}, {}, [], set(), threading.Event()


def held(lock):
    """Does the kit queue hold this lock for the job, that is, one of its parents? The job itself would do too."""
    inode, pid, ours = lock.stat().st_ino, os.getpid(), set()
    while pid > 1:
        ours.add(pid)
        pid = int(pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    locks = (x.split() for x in pathlib.Path("/proc/locks").read_text().splitlines())
    return any(x[1] == "FLOCK" and x[5].endswith(f":{inode}") and int(x[4]) in ours for x in locks)


def users(fd):
    """Other programs that have this console open, as far as this user may see them."""
    name, found = os.readlink(f"/proc/self/fd/{fd}"), set()
    for link in pathlib.Path("/proc").glob("[0-9]*/fd/*"):
        try:
            if os.readlink(link) == name:
                found.add(int(link.parts[2]))
        except OSError:
            pass
    return found - {os.getpid()}


class Console:
    """The kit's serial console. All of it goes to serial.txt with the time, and wait() looks for a word in it."""

    def __init__(self):
        if not held(UART_LOCK):
            raise job.Preflight(f"the kit queue does not hold {UART_LOCK} for this job")
        self.tool = job.load_tool(ARGS.fes / "scripts/de25_serial_recovery.py")
        self.fd, _ = self.tool.open_j8g(writable=True)  # it refuses every port but J8G's
        if others := users(self.fd):
            raise job.Preflight(f"other programs have the serial console open: {sorted(others)}")
        fcntl.ioctl(self.fd, termios.TIOCEXCL)  # and nobody else gets it until this job ends
        self.text, self.more, self.heard = b"", threading.Condition(), time.time()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        fresh = True
        with open(OUT / "serial.txt", "ab", buffering=0) as log:
            while True:
                if not select.select([self.fd], [], [], 5)[0]:
                    continue
                try:
                    data = os.read(self.fd, 4096)
                except BlockingIOError:
                    continue
                except OSError as e:
                    job.say(f"the serial console is gone: {e!r}")
                    return
                for line in data.splitlines(keepends=True):
                    log.write((f"{datetime.datetime.now():%H:%M:%S.%f}"[:12] + " " if fresh else "").encode() + line)
                    fresh = line.endswith(b"\n")
                with self.more:
                    self.text += data
                    self.heard = time.time()
                    self.more.notify_all()

    def wait(self, pattern, since, limit):
        """Where pattern begins and ends in the text after `since`."""
        end = time.time() + limit
        with self.more:
            while not (found := re.compile(pattern).search(self.text, since)):
                if time.time() > end:
                    raise RuntimeError(f"no {pattern!r} on the serial console within {limit} s; it ends with {self.text[-300:]!r}")
                self.more.wait(1)
        return found.span()

    def type(self, line, limit=60):
        """One line at U-Boot's prompt, in small parts that it must echo before Enter. What it answers, up to the next prompt."""
        for part in re.findall(".{1,16}", line):
            since = len(self.text)
            os.write(self.fd, part.encode())
            self.wait(re.escape(part.encode()), since, 5)
        since = len(self.text)
        os.write(self.fd, b"\r")
        end = self.wait(PROMPT, since, limit)[0]  # first, because self.text is another object afterwards
        answer = self.text[since:end].decode(errors="replace").strip()
        job.say(f"U-Boot: {line[:80]}: {answer[-200:]!r}")
        return answer

    def at_prompt(self):
        """Is U-Boot waiting for a line? Only if no kernel started after its last prompt, and no new start began."""
        prompts = [x.start() for x in re.finditer(PROMPT, self.text)]
        return bool(prompts) and prompts[-1] > max(self.text.rfind(b"Starting kernel"), self.text.rfind(b"U-Boot SPL"))

    def reset(self):
        os.write(self.fd, b"\x03")  # an unfinished line first
        time.sleep(1)
        os.write(self.fd, b"reset\r")


def kernel():
    """The checksum of the running kernel's notes. It tells the two apart, their version lines are the same. "" if the kit does not answer."""
    try:
        return job.kit("sha256sum /sys/kernel/notes", timeout=15).split()[0]
    except Exception:  # noqa: BLE001
        return ""


def runs(notes, limit):
    """Waits until the kit runs this kernel."""
    end = time.time() + limit
    while time.time() < end:
        if kernel() == notes:
            return True
        time.sleep(3)
    return False


def start_files():
    """The files on the card that a start reads. The job must not change any."""
    return job.kit(f"cd /media/fat && for f in {START_FILES} {IMAGE}; do [ ! -e $f ] || sha256sum $f; done", timeout=120)


def new_record(old):
    """The record that a card image with the new kernel has, made by the program that writes it. It also checks the build's files against their own record and source."""
    owner = job.load_tool(ARGS.fes / "scripts/de25_owner_image.py")
    build = owner.selected_kernel(ARGS.kernel)
    made = json.loads(owner.root_changes({"fes_revision": old["base_producer"]}, build, old["image_producer"], b"")[RECORD[1:]][0])
    differs = {k for k in old | made if old.get(k) != made.get(k)}
    if not differs or differs - {"kernel_image_sha256", "kernel_notes_sha256", "kernel_producer"}:
        raise job.Preflight(f"the two kernels differ in {sorted(differs)}: {json.dumps(old)}, {json.dumps(made)}")
    return made, build["files"]["de25-owner.dtb"]["sha256"]


def check():
    """Reads only: what the start needs on the kit, and that this is the kernel it should be."""
    OLD.update(json.loads(job.kit(f"cat {RECORD}")))
    record, tree = new_record(OLD)
    NEW.update(record)
    job.note("record-old.json", json.dumps(OLD, indent=1))
    job.note("record-new.json", json.dumps(NEW, indent=1))
    if kernel() != OLD["kernel_notes_sha256"]:
        raise job.Preflight("the kit's own record does not name the kernel that runs")
    # The software gives up a start that fails without writing anything down, but only when no update is under way.
    state = json.loads(job.kit("/usr/sbin/fes-kit-software status")), json.loads(job.kit("cat /media/fat/fogcast/releases/state.json"))["payload"]
    if busy := {k: x[k] for x in state for k in ("pending", "unreleased", "trial_image") if x.get(k)}:
        raise job.Preflight(f"an update is under way on the kit: {json.dumps(busy)[:500]}")
    BEFORE["files"] = job.note("start-files.txt", start_files())
    sums = {name: found for found, name in (x.split() for x in BEFORE["files"].splitlines())}
    wanted = {"Image": OLD["kernel_image_sha256"], DTB: tree, "boot.scr.uimg": SCRIPT}
    if IMAGE in sums or {x: sums.get(x) for x in wanted} != wanted or job.kit("cat /proc/cmdline").strip() != CMDLINE:
        raise job.Preflight(f"the card is not as expected: {json.dumps(sums)}")
    free = int(job.kit("df -k /media/fat | awk 'END { print $4 }'"))
    if free < 2 * (ARGS.kernel / "Image").stat().st_size / 1024:
        raise job.Preflight(f"only {free} KiB free on the card")
    BEFORE["errors"] = errors(job.note("dmesg-old.txt", job.kit("dmesg")))
    BEFORE["console"] = Console()


def errors(log):
    """What a kernel complains about, without times and numbers, to compare two starts."""
    lines = [re.sub(r"^\[ *[\d.]+\] ", "", x) for x in log.splitlines()]
    return {re.sub(r"0x[0-9a-f]+|\d+", "#", x) for x in lines if re.search(r"error|fail|warn|bug:|oops|call trace|stall|hung|panic|timed? ?out", x, re.I)}


def viewer(address, token):
    """The network video page of somebody who left it open: it asks each second until the kit sends pictures, and SEEN gets every change."""
    ask = urllib.request.Request(f"http://{address}:8182/v1/display/stream?source=auto&format=raw&fps=15", headers={"Authorization": f"Bearer {token}"})
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def seen(what, got=0):
        if not SEEN or SEEN[-1][1] != what:
            SEEN.append([f"{datetime.datetime.now():%H:%M:%S}", what, 0])
        SEEN[-1][2] += got

    while not DONE.is_set():
        try:
            with direct.open(ask, timeout=10) as answer:
                seen("pictures")
                while not DONE.is_set() and (data := answer.read(65536)):
                    seen("pictures", len(data))
        except urllib.error.HTTPError as e:
            seen(f"{e.code} {e.read(300).decode(errors='replace')}")
        except OSError as e:
            seen(f"no answer ({type(e).__name__})")
        DONE.wait(1)


def put_file():
    """The new kernel on the card, read back from the card itself."""
    data = (ARGS.kernel / "Image").read_bytes()
    job.kit(f"cat > /media/fat/{IMAGE}", data=data, timeout=300)
    job.kit("sync; echo 3 > /proc/sys/vm/drop_caches", timeout=120)
    if (there := job.kit(f"sha256sum /media/fat/{IMAGE}", timeout=120).split()[0]) != NEW["kernel_image_sha256"]:
        raise RuntimeError(f"the kernel changed on its way to the card: {there}")
    job.say(f"{IMAGE} is on the card: {there}")
    return data


def start(console, image):
    """Restarts the kit, stops U-Boot's countdown, and types the boot script's steps with the other name."""
    since = len(console.text)
    job.tried("restart", job.kit, "reboot", timeout=30)
    job.say("the kit restarts; waiting for the countdown of the U-Boot that starts Linux")
    since = console.wait(rb"TRAMPOLINE EXEC linux", since, 240)[1]
    since = console.wait(rb"Hit any key to stop autoboot:", since, 60)[1]
    os.write(console.fd, b" ")
    console.wait(PROMPT, since, 10)
    job.say("U-Boot waits at its prompt")
    for typed, wanted in [("bridge enable", ""),
                          ("mmc rescan", ""),
                          (f"fatload mmc 0:1 ${{kernel_addr_r}} {IMAGE}", f"{len(image)} bytes read"),
                          ("crc32 ${kernel_addr_r} ${filesize}", f"==> {zlib.crc32(image):08x}"),
                          (f"fatload mmc 0:1 ${{fdt_addr_r}} {DTB}", " bytes read"),
                          ('setenv bootargs "console=ttyS0,115200 root=${mmcroot} rw rootwait"', ""),
                          ("printenv bootargs", f"bootargs={CMDLINE}")]:
        answer = console.type(typed)
        if wanted not in answer or re.search("unknown command|error|fail|usage:", answer, re.I):
            raise RuntimeError(f"U-Boot answers {typed!r} with {answer[-500:]!r}, not with {wanted!r}")
    since = len(console.text)
    os.write(console.fd, b"booti ${kernel_addr_r} - ${fdt_addr_r}\r")
    console.wait(rb"Starting kernel", since, 30)
    job.say("the new kernel starts")
    if not runs(NEW["kernel_notes_sha256"], 300):
        raise RuntimeError("the kit is not on the network with the new kernel after 5 minutes")
    job.say(f"the kit is on the network with the new kernel, {job.kit('cat /proc/uptime').split()[0]} s after its start")
    facts = job.note("kernel-new.txt", job.kit("cat /proc/version /proc/cmdline; sha256sum /sys/kernel/notes; head -3 /proc/meminfo; cat /sys/class/fpga_manager/fpga0/name; dmesg | grep -i -e stratix10 -e fpga -e svc || true"))
    if "Stratix10 SOC FPGA Manager" not in facts:
        raise RuntimeError("the new kernel has no FPGA manager: did its buffers get their memory?")


def name_kernel():
    """The kit's software must refuse a kernel that its image does not name. Then it gets the new kernel's record and starts again."""
    end = time.time() + 120
    while not (refused := "running kernel differs from programming receipt" in (log := job.kit("cat /run/fogcast/software/supervisor.log"))) and time.time() < end:
        time.sleep(3)
    job.note("software-refuses.txt", log)
    job.say(f"the kit's software refuses the kernel that its image does not name: {refused}")
    job.kit("cat > /run/fes-record.json && chmod 644 /run/fes-record.json", data=(json.dumps(NEW, indent=2, sort_keys=True) + "\n").encode())
    job.kit(f"mount -o bind /run/fes-record.json {RECORD}")
    if json.loads(job.kit(f"cat {RECORD}")) != NEW:
        raise RuntimeError("the kit does not have the new record")
    job.kit("/etc/init.d/S40fes-kit-software restart", timeout=240)
    return refused


def busy(on):
    """Eight ordinary programs that never sleep, two for each CPU. That is what kept the old kernel's pieces waiting."""
    if on:
        # Programs of their own: a mere part of this shell would keep its connection open.
        job.kit("for i in 1 2 3 4 5 6 7 8; do sh -c \"trap '' HUP; while :; do :; done\" < /dev/null > /dev/null 2>&1 & echo $! >> /tmp/feed/busy.pids; done")
        job.say("busy programs on the kit: " + job.kit("for p in $(cat /tmp/feed/busy.pids); do kill -0 $p && echo $p; done | wc -l").strip())
    else:
        job.kit("kill $(cat /tmp/feed/busy.pids); rm /tmp/feed/busy.pids")


def look():
    """The kit with the new kernel. True if its software came up and every core went to the FPGA in one piece."""
    refused = name_kernel()
    job.wait_ready()
    job.say("the kit's software is ready on the new kernel")
    (OUT / "launcher.png").write_bytes(job.kit(f"curl -sS -m 20 '{job.OWN}/session/frame?source=display&format=png'", binary=True))
    COMPLAINTS.update(errors(job.note("dmesg-new.txt", job.kit("dmesg"))))
    job.setup()
    job.kit(f"mkdir -p /tmp/feed/debug && mount -t debugfs none /tmp/feed/debug && echo 'func svc_pa_to_va +p' > /tmp/feed/debug/dynamic_debug/control; echo '{MARK}' > /dev/kmsg")
    for game in filter(None, (ARGS.game, ARGS.second)):
        job.pairs(f"new kernel, {game}", ARGS.starts - ARGS.starts // 2, {}, game=game)
        busy(True)
        job.pairs(f"new kernel, busy kit, {game}", ARGS.starts // 2, {}, game=game)
        busy(False)
    time.sleep(3)
    COMPLAINTS.update(errors(job.note("dmesg-after.txt", job.kit("dmesg"))))
    loads = []  # for each the time of its start, then of each piece that came back
    for when, what in re.findall(r"^\d+,\d+,(\d+),[^;]*;.*?(writing fes-runtime-core\.rbf to|claim back P-addr)", (OUT / "kmsg.txt").read_text(errors="replace").split(MARK, 1)[1], re.M):
        if what.startswith("writing"):
            loads.append([])
        loads[-1].append(int(when) / 1000)
    wanted = sum(job.COUNT.values()) + sum(job.SILENT.values())  # a silent start loads the Menu twice, not once
    pieces, took = sorted({len(x) - 1 for x in loads}), sorted(x[-1] - x[0] for x in loads)
    job.say(f"{len(loads)} loads of {wanted}, in {pieces} pieces; the last piece came back {took[0]:.0f} to {took[-1]:.0f} ms after the start of its load")
    return refused and len(loads) == wanted and pieces == [1]


def back(console):
    """The kit's own kernel again. Every start takes it, so this only has to bring about a start."""
    ways = [("the kit's own restart", lambda: kernel() == NEW["kernel_notes_sha256"], lambda: job.kit("reboot", timeout=30)),
            ("U-Boot's reset", console.at_prompt, console.reset),
            ("the restart key of the serial console", lambda: True, lambda: console.tool.sysrq_reboot(console.fd))]
    # A start that is under way comes first: until the kit is on the network, U-Boot waits, or the console is silent for 90 s.
    while not kernel() and not console.at_prompt() and time.time() - console.heard < 90:
        time.sleep(3)
    if kernel() == OLD["kernel_notes_sha256"]:
        return True
    for what, fits, do in ways:
        if fits():
            job.say(f"back to the kit's own kernel: {what}")
            job.tried(what, do)
            if runs(OLD["kernel_notes_sha256"], 420):
                return True
    job.say("WAITING FOR THE POWER SWITCH: J8G off, 10 seconds, on")
    return runs(OLD["kernel_notes_sha256"], 8 * 3600)


def take_away():
    job.kit(f"rm -f /media/fat/{IMAGE}; sync", timeout=120)
    if (now := start_files()) != BEFORE["files"]:
        raise RuntimeError(f"the card's start files were\n{BEFORE['files']}and are\n{now}")
    job.say(f"{IMAGE} is deleted, and the files that a start reads are the same as before")


def main():
    job.say(f"kernel_proof on {job.SERIAL}, claim {job.TOKEN}")
    try:
        before = job.preflight(*filter(None, (ARGS.game, ARGS.second)))
        check()
        address = job.kit("ip -4 addr show eth0 | sed -n 's/.*inet \\([0-9.]*\\).*/\\1/p'").strip()
        token = job.kit("grep '^token' /media/fat/fogcast/agent.toml | cut -d= -f2 | xargs").strip()
    except (Exception, job.Stopped) as e:  # noqa: BLE001
        job.say(f"not started: {e!r}")
        return 3
    job.state(mutated=True)
    console, passed = BEFORE["console"], False
    try:
        image = put_file()
        threading.Thread(target=viewer, args=(address, token), daemon=True).start()
        time.sleep(5)
        start(console, image)
        passed = look()
        time.sleep(5)
    except (Exception, job.Stopped) as e:  # noqa: BLE001
        job.say(f"STOPPED: {e!r}"[:1500])
        for name, cmd in {"stop-dmesg.txt": "dmesg", "stop-software.txt": "tail -c 60000 /run/fogcast/software/supervisor.log"}.items():
            job.note(name, job.tried(name, job.kit, cmd) or "")
    DONE.set()
    job.say(f"the network video page meanwhile: {json.dumps(SEEN)}")
    passed = passed and SEEN[-1][1] == "pictures" and SEEN[-1][2] > 0
    if not back(console):
        job.say("the kit did not come back with its own kernel")
        return 1
    job.say("the kit is back with its own kernel")
    clean = job.undone(take_away)
    fresh = sorted(COMPLAINTS - BEFORE["errors"] - errors(job.note("dmesg-back.txt", job.kit("dmesg"))))
    job.say(f"complaints that only the new kernel has: {json.dumps(fresh)}")
    passed = passed and not any(SERIOUS.search(x) for x in fresh)
    job.wait_ready()
    ok = job.verify(before, True)
    job.note("verdict.json", json.dumps({"kit": job.KIT_ID, "serial": job.SERIAL, "claim_token": job.TOKEN, "restore_verified": ok, "loads": job.COUNT, "silent": job.SILENT, "passed": passed}, indent=1))
    job.say(f"RESULT: {'PASS' if passed else 'FAIL'}; {json.dumps(job.COUNT)}, silent cores: {json.dumps(job.SILENT)}")
    return 0 if ok and clean else 1


def options():
    parser = job.arguments(__doc__)
    parser.add_argument("--kernel", type=pathlib.Path, required=True, help="the kernel build's output folder")
    parser.add_argument("--second", default="", help="the ID of a game with another core")
    parser.add_argument("--starts", type=int, default=10, help="starts of each game")
    return parser


if __name__ == "__main__":
    ARGS = options().parse_args()
    OUT = ARGS.run_dir.resolve()
    job.run(ARGS, main=main)
