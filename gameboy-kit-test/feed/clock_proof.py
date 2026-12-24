#!/usr/bin/env python3
"""clock_proof.py: does a core start every time? Compares packages of the Game Boy core whose PLLs start in different ways (fes PR 1077).

It runs on Powerboat inside the kit queue, on J8G, in the frame of feed_proof.py (its checks before, its driver, its restore check):

    de25_pool.py --owner NAME --kit J8G --needs-video no --quiet --wait --run -- \\
        python3 -B clock_proof.py --run-dir DIR --fes CHECKOUT --module fes_feed.ko --sha256 SUM --game ID --old PACKAGE_ID \\
        --package a=A.fcore --package b=B.fcore --rounds "old 5, a 15, b 15, old 5, a 15, b 15" [--must b]

The game is a test cartridge of ours that an earlier job left on the kit, with the core's old package, which is called "old" here. The
job brings the other packages into the kit's own store, moves the game's entry to them and back, and takes them out again. Rounds take
turns, so that all packages see the same kit. Meanwhile fes_feed hands every core over whole, because the kernel's own way can hang
the FPGA (fes issue 96).

A start ends in one of these ways:

    silent        the FPGA took the core, but its clock stands still, and after 10 s the kit's software gives up
    runs          the core came up, and two pictures 3 s apart show the cartridge at the Game Boy's 59.73 frames a second
    stands still  it came up, but both pictures are the same and not the cartridge's, like the Game Boy's own logo for ever
    odd           anything else; the log has the details

words.txt has what a package that reports its clocks (pll_words.py) said in each start. With --must the job passes only if every
start of that package runs.
"""
import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import feed_proof as job  # noqa: E402
import pll_words  # noqa: E402
import read_cart  # noqa: E402

FPS = 59.7275
MARK = rb"\n=== (\S+) ===\n"
WAYS = ("runs", "silent", "stands still", "odd")


def on_kit():
    return {"entry": job.own(f"library/core-entries/{ARGS.game}"), "packages": sorted(p["package_id"] for p in job.own("core-packages")["packages"])}


def move(package):
    """The game's entry starts this package from now on."""
    now = job.own(f"library/core-entries/{ARGS.game}")["package_id"]
    if now != package:
        job.own(f"library/core-entries/{ARGS.game}", "PUT", {"package_id": package, "expected_package_id": now})


def check():
    """Reads only: the game must have the old package, and none of the others may be on the kit."""
    BEFORE.update(on_kit())
    if BEFORE["entry"]["package_id"] != ARGS.old or set(NEW.values()) & set(BEFORE["packages"]):
        raise job.Preflight(f"the packages are not as expected: {json.dumps(BEFORE)[:900]}")
    job.note("packages-before.json", json.dumps(BEFORE, indent=1))


def put_back():
    move(ARGS.old)
    for package in set(NEW.values()) & set(on_kit()["packages"]):
        job.own(f"target/core-packages/{package}", "DELETE")
    now = on_kit()
    if now != BEFORE:
        raise RuntimeError(f"before {json.dumps(BEFORE)}, now {json.dumps(now)}")
    job.say("the game has its old package again, and the others are off the kit")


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
    folder = OUT / "looks" / phase.replace(" ", "-")
    folder.mkdir(parents=True)
    for file, data in zip(files[::2], files[1::2]):
        (folder / file.decode()).write_bytes(data)
    times = {(start, n): (before + after) / 2 for start, n, before, after in job.LOOKS}
    lines = [re.match(re.escape(phase) + r": [\d.]+ (start|silent) \d+ ([\d.]+) s", x) for x in (OUT / "lines.txt").read_text().splitlines()]
    for start, line in enumerate([x for x in lines if x], 1):
        words = (folder / f"{start}.words").read_text().splitlines() if (folder / f"{start}.words").exists() else []
        row = {"round": phase, "package": name, "start": start, "how": "silent", "answer after": float(line[2]), "words": "; ".join(words)}
        STARTS.append(row)
        if line[1] != "silent":
            row["how"], row["frames a second"], seen = pictures(folder, start, package, times)
            if row["how"] != "runs":
                job.say(f"{phase}, start {start}: {row['how']}: {json.dumps(seen)[:900]}")
        with open(OUT / "words.txt", "a") as f:
            f.writelines([f"{phase}, start {start}: {row['how']}\n"] + [f"    {x} {pll_words.decoded(x)}\n" for x in words])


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
                f"the kit answered after {sorted(x['answer after'] for x in rows if x['how'] != 'silent')} s")
    if ARGS.must:
        rows, wanted = [x["how"] for x in STARTS if x["package"] == ARGS.must], sum(starts for name, starts in ROUNDS if name == ARGS.must)
        job.say(f"RESULT: {'PASS' if rows == ['runs'] * wanted else 'FAIL'}: {rows.count('runs')} of {wanted} starts of {ARGS.must} run")


def clock():
    try:
        job.driver()
        job.settings({"whole": 1})
        for name, file in FILES.items():
            job.kit("cat > /tmp/feed/new.fcore", data=file.read_bytes(), timeout=120)
            if (got := job.own("core-packages", file="/tmp/feed/new.fcore")["package_id"]) != NEW[name]:
                raise RuntimeError(f"the kit calls the package {name} {got}")
            job.say(f"the kit has {name}, {NEW[name]}")
        for n, (name, starts) in enumerate(ROUNDS, 1):
            package = NEW.get(name, ARGS.old)
            move(package)
            job.LOOKS.clear()
            phase = f"{n} {name}"
            try:
                job.pairs(phase, starts, {"whole": 1}, "look")
            finally:
                job.tried("the pictures", look, phase, name, package)
    finally:
        result()


def named(text):
    name, _, file = text.partition("=")
    return name, pathlib.Path(file)


if __name__ == "__main__":
    options = job.feeding(job.arguments(__doc__))
    options.add_argument("--old", required=True, help="the ID of the package that the game has on the kit")
    options.add_argument("--package", type=named, action="append", required=True, help="NAME=FILE: another package, the file named after its ID; can come several times")
    options.add_argument("--rounds", required=True, help="which package is started how often, in this order: \"old 5, NAME 15, ...\"")
    options.add_argument("--must", help="the package that must run in every start")
    ARGS = options.parse_args()
    FILES, ROUNDS = dict(ARGS.package), [(x.split()[0], int(x.split()[1])) for x in ARGS.rounds.split(",")]
    OUT, NEW, BEFORE, STARTS = ARGS.run_dir.resolve(), {name: file.stem for name, file in FILES.items()}, {}, []
    if unknown := {*dict(ROUNDS), ARGS.must or "old"} - {"old", *NEW} or {str(x) for x in FILES.values() if not x.is_file()}:
        options.error(f"no such package: {sorted(unknown)}")
    job.run(ARGS, test=clock, check=check, undo=put_back)
