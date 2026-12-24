#!/usr/bin/env python3
"""clock_proof.py: does a core start every time? Compares packages of the Game Boy core whose PLLs start in different ways (fes PR 1077).

It runs on Powerboat inside the kit queue, on J8G, in the frame of feed_proof.py (its checks before, its driver, its restore check):

    de25_pool.py --owner NAME --kit J8G --needs-video no --quiet --wait --run -- \\
        python3 -B clock_proof.py --run-dir DIR --fes CHECKOUT --module fes_feed.ko --sha256 SUM \\
        --package old=OLD.fcore --package a=A.fcore --rounds "old 5, a 15, old 5, a 15" [--must a]

The job brings all it needs into the kit's own store and takes it out again: the packages, and our Color test cartridge as a game of
its own, whose entry goes from package to package. Only the cartridge's file, 128 KB, stays there as unused media until somebody runs
the kit's own clean-up. Rounds take turns, so that all packages see the same kit. Meanwhile fes_feed hands every core over whole,
because the kernel's own way can hang the FPGA (fes issue 96).

A round called NAME/off runs with a USB device cut off: --unplug 1-1.1=16c0:0f39 names the place of that device, and something that
must be in it. The kernel then switches off the hub's port for it, which is like pulling the plug, and on again after the round.
Whether that also takes its 5 V away is up to the hub.

With --plain in place of --module and --sha256 it is an ordinary kit test: the kernel hands the cores over in its own way, and any
DE25 kit will do, so the queue needs no --kit. With the kernel before fes PR 1070 every load can then hang that kit, about 1 in 1,000.

A start ends in one of these ways:

    silent        the FPGA took the core, but its clock stands still, and after 10 s the kit's software gives up
    failed        the FPGA took the core, but the start ended in another error, or got no answer
    runs          the core came up, and two pictures 3 s apart show the cartridge at the Game Boy's 59.73 frames a second
    stands still  it came up, but both pictures are the same and not the cartridge's, like the Game Boy's own logo for ever
    odd           anything else; the log has the details

words.txt has what a package that reports its clocks (pll_words.py) said in each start. The kit's runtime logs that only from fes
cdf8ef4c (PR 1065) on, so --peek FILE brings a small program (peek.c) that reads it from the shell while the core runs, with the
shell's own registers.
With --must the job passes only if every start of that package runs.
"""
import csv
import hashlib
import json
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import feed_proof as job  # noqa: E402
import leftovers  # noqa: E402
import mkcart  # noqa: E402
import pll_words  # noqa: E402
import read_cart  # noqa: E402

FPS = 59.7275
MARK = rb"\n=== (\S+) ===\n"
WAYS = ("runs", "silent", "failed", "stands still", "odd")
TITLE, CART = "FES Clock Test", mkcart.make(1, 8, 16, 4, "FES GBC TEST")[0]
CART_ID = hashlib.sha256(CART).hexdigest()


def plugged():
    """The USB device that --unplug names, and those behind it: the place of each, and what it is."""
    found = job.kit("cd /sys/bus/usb/devices; for d in *; do [ ! -e $d/idVendor ] || echo $d $(cat $d/idVendor):$(cat $d/idProduct); done")
    return {place: what for place, what in map(str.split, found.splitlines()) if ARGS.unplug and f"{place}.".startswith(f"{ARGS.unplug[0]}.")}


def plug(on):
    """Switches the port of that USB device on or off, and waits until the kit sees all of it, or nothing. True if it worked."""
    hub, _, port = ARGS.unplug[0].rpartition(".")
    job.kit(f"echo {0 if on else 1} > /sys/bus/usb/devices/{hub}:1.0/{hub}-port{port}/disable")
    end = time.time() + 30
    while (now := plugged()) != (BEFORE["usb"] if on else {}):
        if time.time() > end:
            raise RuntimeError(f"30 s after its USB port was switched {'on' if on else 'off'}, the kit has {now}")
        time.sleep(1)
    time.sleep(5)  # for its own start
    job.say(f"the USB port of {ARGS.unplug[0]} is {'on, and the kit has ' + json.dumps(now) if on else 'off'}")
    return True


def on_kit():
    """What there is of the kinds of things that this job brings, and what it switches."""
    target = job.own("target/core-packages")
    return {"usb": plugged(), "entries": sorted(x["game_id"] for x in job.own("library/core-entries")["entries"]), "packages": sorted(x["package_id"] for x in target["packages"]),
            "selections": target["selections"], "saves": sorted(job.kit(f"ls -A {leftovers.SAVES} 2>/dev/null || true").split())}


def check():
    """Reads only: none of the packages may be on the kit, so that what uses one of them later is ours."""
    BEFORE.update(on_kit())
    job.note("kit-before.json", json.dumps(BEFORE, indent=1))
    if there := set(PACKAGES.values()) & set(BEFORE["packages"]):
        raise job.Preflight(f"on the kit already: {sorted(there)}")
    if ARGS.unplug and ARGS.unplug[1] not in BEFORE["usb"].values():
        raise job.Preflight(f"no {ARGS.unplug[1]} at the USB place {ARGS.unplug[0]}: {BEFORE['usb']}")


def bring():
    """The packages, the cartridge, and an entry for it. Returns the entry's ID."""
    for name, file in ARGS.package:
        job.kit("cat > /tmp/feed/new.fcore", data=file.read_bytes(), timeout=120)
        if (got := job.own("core-packages", file="/tmp/feed/new.fcore")["package_id"]) != PACKAGES[name]:
            raise RuntimeError(f"the kit calls the package {name} {got}")
        job.say(f"the kit has {name}, {PACKAGES[name]}")
    job.kit("cat > /tmp/feed/cart", data=CART)
    if (got := job.own("core-media", file="/tmp/feed/cart")["media_id"]) != CART_ID:
        raise RuntimeError(f"the kit calls the cartridge {got}")
    entry = job.own("library/core-entries", "POST", {"title": TITLE, "package_id": package(ROUNDS[0][0]), "media": [{"unit": 0, "role": "blob", "media_id": CART_ID, "name": TITLE + ".gbc"}]})
    job.say(f"the kit has the game {entry['game_id']}")
    return entry["game_id"]


def package(name):
    """The package of a round, whether something is cut off in it or not."""
    return PACKAGES[name.removesuffix("/off")]


def move(game, wanted):
    """The game's entry starts this package from now on."""
    now = job.own(f"library/core-entries/{game}")["package_id"]
    if now != wanted:
        job.own(f"library/core-entries/{game}", "PUT", {"package_id": wanted, "expected_package_id": now})


def put_back():
    """Takes away the game with its save, and the packages. The USB device is back as a rule, but if not, this is the last try."""
    for entry in job.own("library/core-entries")["entries"]:
        if entry["package_id"] in PACKAGES.values():
            job.own(f"library/core-entries/{entry['game_id']}", "DELETE")
            save = f"{leftovers.SAVES}/{leftovers.save(entry['game_id'], CART_ID)}"
            job.kit(f"[ ! -d {save} ] || {{ rm -f {save}/record.bin && rmdir {save} && sync; }}")
    for ours in set(PACKAGES.values()) & set(on_kit()["packages"]):
        job.own(f"target/core-packages/{ours}", "DELETE")
    if plugged() != BEFORE["usb"]:
        plug(on=True)
    now = on_kit()
    if now != BEFORE:
        raise RuntimeError(f"before {json.dumps(BEFORE)}, now {json.dumps(now)}")
    job.say("the game, its save and the packages are off the kit")


def pictures(folder, start, package, times):
    """How a start went that came up: what the two pictures of it say."""
    seen, pixels = [], []
    for n in (1, 2):
        picture = folder / f"{start}-{n}.png"
        pixels.append(read_cart.picture(picture) if picture.exists() else None)
        text = read_cart.text(*pixels[-1]) if pixels[-1] else ["~"]
        head = picture.with_suffix(".txt").read_text(errors="replace") if picture.exists() else ""
        seen.append(read_cart.judge(text) | {"runs": text[0].strip() == "FES GAME BOY TEST" and "~" not in "".join(text), "its package": package in head})
    frames = [int(x["frames"], 16) if x["frames"] else -1 for x in seen]
    speed = round(((frames[1] - frames[0]) & 0xFFFF) / (times[start, 2] - times[start, 1]), 2) if min(frames) >= 0 else 0
    if all(x["runs"] and x["its package"] and x["bad"] == "0000" for x in seen) and abs(speed - FPS) < 2.5:
        return "runs", speed, seen
    return "stands still" if pixels[0] and pixels[0] == pixels[1] and not any(x["runs"] for x in seen) else "odd", speed, seen


def look(phase, name, package):
    """Every start of a round in STARTS: how it went, how long the kit took to answer, and what the core said about its clocks."""
    files = re.split(MARK, job.kit("cd /tmp/feed/look && for f in *; do printf '\\n=== %s ===\\n' $f; cat $f; done", binary=True, timeout=180))[1:]
    folder = OUT / "looks" / re.sub("[ /]", "-", phase)
    folder.mkdir(parents=True)
    for file, data in zip(files[::2], files[1::2]):
        (folder / file.decode()).write_bytes(data)
    times = {(start, n): (before + after) / 2 for start, n, before, after in job.LOOKS}
    lines = [re.match(re.escape(phase) + r": [\d.]+ (start|silent|failed) \d+ ([\d.]+) s", x) for x in (OUT / "lines.txt").read_text().splitlines()]
    for start, line in enumerate([x for x in lines if x], 1):
        words = [x for x in (folder / f"{start}.words").read_text(errors="replace").splitlines() if x.strip()] if (folder / f"{start}.words").exists() else []
        said = list(dict.fromkeys(x for x in words if re.fullmatch(pll_words.WORD, x)))  # it says the same again and again
        row = {"round": phase, "package": name, "start": start, "how": line[1], "answer after": float(line[2]), "words": "; ".join(said)}
        STARTS.append(row)
        if line[1] == "start":
            row["how"], row["frames a second"], seen = pictures(folder, start, package, times)
            if row["how"] != "runs":
                job.say(f"{phase}, start {start}: {row['how']}: {json.dumps(seen)[:900]}")
        with open(OUT / "words.txt", "a") as f:
            f.writelines([f"{phase}, start {start}: {row['how']}\n"] + [f"    {x} {pll_words.decoded(x)}\n" for x in said])


def result():
    """What it comes to, package by package."""
    if not STARTS:
        return
    with open(OUT / "starts.csv", "w", newline="") as f:
        table = csv.DictWriter(f, ["round", "package", "start", "how", "answer after", "frames a second", "words"], restval="")
        table.writeheader()
        table.writerows(STARTS)
    for name in dict.fromkeys(name for name, _ in ROUNDS):
        rows = [x for x in STARTS if x["package"] == name]
        speed = [x["frames a second"] for x in rows if x["how"] == "runs"]
        job.say(f"{name}: {len(rows)} starts: " + ", ".join(f"{sum(x['how'] == way for x in rows)} {way}" for way in WAYS) + f"; {min(speed, default=0)} to {max(speed, default=0)} frames a second; "
                f"the kit answered after {sorted(x['answer after'] for x in rows if x['how'] not in ('silent', 'failed'))} s")
    if ARGS.must:
        rows, wanted = [x["how"] for x in STARTS if x["package"] == ARGS.must], sum(starts for name, starts in ROUNDS if name == ARGS.must)
        job.say(f"RESULT: {'PASS' if rows == ['runs'] * wanted else 'FAIL'}: {rows.count('runs')} of {wanted} starts of {ARGS.must} run")


def one(n, name, starts, game):
    """One round."""
    move(game, package(name))
    job.LOOKS.clear()
    phase = f"{n} {name}"
    try:
        job.pairs(phase, starts, {} if ARGS.plain else {"whole": 1}, "look", game)
    finally:
        job.tried("the pictures", look, phase, name, package(name))


def clock():
    try:
        if not ARGS.plain:
            job.driver()
            job.settings({"whole": 1})
        game = bring()
        for n, (name, starts) in enumerate(ROUNDS, 1):
            if not name.endswith("/off"):
                one(n, name, starts, game)
                continue
            try:
                if job.tried("the USB port", plug, on=False):
                    one(n, name, starts, game)
                else:
                    job.say(f"{n} {name}: left out")
            finally:
                job.tried("the USB port", plug, on=True)
    finally:
        result()


def named(text):
    name, _, file = text.partition("=")
    return name, pathlib.Path(file)


def device(text):
    """A place behind a hub, like 1-1.1, and a USB ID."""
    if not (found := re.fullmatch(r"(\d+-\d+(?:\.\d+)+)=([0-9a-f]{4}:[0-9a-f]{4})", text)):
        raise ValueError(text)
    return found.groups()


if __name__ == "__main__":
    options = job.feeding(job.arguments(__doc__, game=False), always=False)
    options.add_argument("--plain", action="store_true", help="an ordinary kit test, without fes_feed, on any DE25 kit")
    options.add_argument("--peek", type=pathlib.Path, metavar="FILE", help="peek.c, built for the kit")
    options.add_argument("--package", type=named, action="append", required=True, help="NAME=FILE: a package, the file named after its ID; can come several times")
    options.add_argument("--rounds", required=True, help="which package is started how often, in this order: \"NAME 5, OTHER 15, ...\"")
    options.add_argument("--unplug", type=device, metavar="PLACE=ID", help="the USB device that is cut off in the rounds called NAME/off")
    options.add_argument("--must", help="the package that must run in every start")
    ARGS = options.parse_args()
    PACKAGES, ROUNDS = {name: file.stem for name, file in ARGS.package}, [(x.split()[0], int(x.split()[1])) for x in ARGS.rounds.split(",")]
    OUT, BEFORE, STARTS = ARGS.run_dir.resolve(), {}, []
    if bool(ARGS.plain) == bool(ARGS.module) or bool(ARGS.module) != bool(ARGS.sha256):
        options.error("either --plain, or --module with --sha256")
    if unknown := {*(x.removesuffix("/off") for x, _ in ROUNDS), *filter(None, [ARGS.must])} - {*PACKAGES} or {str(x) for _, x in ARGS.package if not x.is_file()}:
        options.error(f"no such package: {sorted(unknown)}")
    if bool(ARGS.unplug) != any(x.endswith("/off") for x, _ in ROUNDS):
        options.error("--unplug and a round called NAME/off belong together")
    job.run(ARGS, test=clock, check=check, undo=put_back)
