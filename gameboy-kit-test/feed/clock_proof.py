#!/usr/bin/env python3
"""clock_proof.py: does a core start every time, now that the block of its second PLL tries again until the PLL locks (fes PR 1077)?

It runs on Powerboat inside the kit queue, on J8G, in the frame of feed_proof.py (its checks before, its driver, its restore check):

    de25_pool.py --owner NAME --kit J8G --needs-video no --quiet --wait --run -- \\
        python3 -B clock_proof.py --run-dir DIR --fes CHECKOUT --module fes_feed.ko --sha256 SUM --game ID --old PACKAGE_ID --package NEW.fcore

The game is a test cartridge of ours that an earlier job left on the kit, with the core's old package. The job brings the new
package into the kit's own store, moves the game's entry to it and back, and takes the package out again. Rounds with the old and
the new package take turns, so that both see the same kit. Meanwhile fes_feed hands every core over whole, because the kernel's own
way can hang the FPGA (fes issue 96).

Each start that comes up is looked at twice, 3 s apart: the cartridge must run, at the Game Boy's 59.73 frames a second.
"""
import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import feed_proof as job  # noqa: E402
import read_cart  # noqa: E402

FPS = 59.7275
ROUNDS = [("old", 10), ("new", 30), ("old", 10), ("new", 30)]
MARK = rb"\n=== (\S+) ===\n"


def own(path, method="", body=None, file=None):
    """One call to the kit's own host. This test has no use for a refusal, so one is an error."""
    data = f"-H 'Content-Type: application/octet-stream' --data-binary @{file}" if file else "-H 'Content-Type: application/json' --data-binary @-" if body else ""
    text = job.kit(f"curl -sS -m 100 -w '\\n%{{http_code}}' {'-X ' + method if method else ''} {data} {job.OWN}/{path}", data=json.dumps(body).encode() if body else None, timeout=120)
    text, code = text.rsplit("\n", 1)
    if not code.startswith("2"):
        raise RuntimeError(f"{method or 'GET'} {path}: {code} {text[:300]}")
    return json.loads(text) if text.strip() else {}


def on_kit():
    return {"entry": own(f"library/core-entries/{ARGS.game}"), "packages": sorted(p["package_id"] for p in own("core-packages")["packages"])}


def move(package):
    """The game's entry starts this package from now on."""
    now = own(f"library/core-entries/{ARGS.game}")["package_id"]
    if now != package:
        own(f"library/core-entries/{ARGS.game}", "PUT", {"package_id": package, "expected_package_id": now})


def check():
    """Reads only: the game must have the old package, and the new one must not be on the kit."""
    BEFORE.update(on_kit())
    if BEFORE["entry"]["package_id"] != ARGS.old or NEW in BEFORE["packages"]:
        raise job.Preflight(f"the packages are not as expected: {json.dumps(BEFORE)[:900]}")
    job.note("packages-before.json", json.dumps(BEFORE, indent=1))


def put_back():
    move(ARGS.old)
    if NEW in on_kit()["packages"]:
        own(f"target/core-packages/{NEW}", "DELETE")
    now = on_kit()
    if now != BEFORE:
        raise RuntimeError(f"before {json.dumps(BEFORE)}, now {json.dumps(now)}")
    job.say("the game has its old package again, and the new package is off the kit")


def look(phase, which):
    """Every start of a round in STARTS: silent or not, how long the kit took to answer, and what the two pictures say."""
    files = re.split(MARK, job.kit("cd /tmp/feed/look && for f in *; do printf '\\n=== %s ===\\n' $f; cat $f; done", binary=True, timeout=180))[1:]
    folder = OUT / "looks" / phase.replace(" ", "-")
    folder.mkdir(parents=True)
    for name, data in zip(files[::2], files[1::2]):
        (folder / name.decode()).write_bytes(data)
    times = {(start, n): (before + after) / 2 for start, n, before, after in job.LOOKS}
    lines = [re.match(re.escape(phase) + r": [\d.]+ (start|silent) \d+ ([\d.]+) s", x) for x in (OUT / "lines.txt").read_text().splitlines()]
    for start, line in enumerate([x for x in lines if x], 1):
        row = {"round": phase, "package": which, "start": start, "silent": line[1] == "silent", "answer after": float(line[2])}
        STARTS.append(row)
        if row["silent"]:
            continue
        seen = []
        for n in (1, 2):
            picture = folder / f"{start}-{n}.png"
            text = read_cart.text(*read_cart.picture(picture)) if picture.exists() else ["~"]
            head = picture.with_suffix(".txt").read_text(errors="replace") if picture.exists() else ""
            seen.append(read_cart.judge(text) | {"runs": text[0].strip() == "FES GAME BOY TEST" and "~" not in "".join(text), "its package": ARGS.package.stem in head if which == "new" else ARGS.old in head})
        frames = [int(x["frames"], 16) if x["frames"] else -1 for x in seen]
        row["frames a second"] = round(((frames[1] - frames[0]) & 0xFFFF) / (times[start, 2] - times[start, 1]), 2) if min(frames) >= 0 else 0
        row["right"] = all(x["runs"] and x["its package"] and x["bad"] == "0000" for x in seen) and abs(row["frames a second"] - FPS) < 2.5
        if not row["right"]:
            job.say(f"{phase}, start {start} is not right: {json.dumps([row, seen])[:900]}")


def result():
    """What it comes to: PASS if every start of the new package came up and ran at the right speed."""
    if not STARTS:
        return
    with open(OUT / "starts.csv", "w", newline="") as f:
        table = csv.DictWriter(f, ["round", "package", "start", "silent", "answer after", "frames a second", "right"], restval="")
        table.writeheader()
        table.writerows(STARTS)
    for which in ("old", "new"):
        rows = [x for x in STARTS if x["package"] == which]
        up = [x for x in rows if not x["silent"]]
        speed = [x["frames a second"] for x in up]
        job.say(f"{which} package: {len(rows)} starts, {len(rows) - len(up)} silent, {sum(x['right'] for x in up)} of the other {len(up)} right, "
                f"{min(speed, default=0)} to {max(speed, default=0)} frames a second; the kit answered after {sorted(x['answer after'] for x in up)} s")
    new = [x for x in STARTS if x["package"] == "new"]
    wanted = sum(starts for which, starts in ROUNDS if which == "new")
    job.say(f"RESULT: {'PASS' if len(new) == wanted and all(not x['silent'] and x['right'] for x in new) else 'FAIL'}")


def clock():
    try:
        job.driver()
        job.settings({"whole": 1})
        job.kit("cat > /tmp/feed/new.fcore", data=ARGS.package.read_bytes(), timeout=120)
        if (got := own("core-packages", file="/tmp/feed/new.fcore")["package_id"]) != NEW:
            raise RuntimeError(f"the kit calls the new package {got}")
        job.say(f"the kit has the new package {NEW}")
        for n, (which, starts) in enumerate(ROUNDS, 1):
            move(ARGS.old if which == "old" else NEW)
            job.LOOKS.clear()
            phase = f"{n} {which} package"
            job.pairs(phase, starts, {"whole": 1}, "look")
            look(phase, which)
    finally:
        result()


if __name__ == "__main__":
    options = job.feeding(job.arguments(__doc__))
    options.add_argument("--old", required=True, help="the ID of the package that the game has on the kit")
    options.add_argument("--package", type=pathlib.Path, required=True, help="the new package, named after its ID")
    ARGS = options.parse_args()
    OUT, NEW, BEFORE, STARTS = ARGS.run_dir.resolve(), ARGS.package.stem, {}, []
    job.run(ARGS, test=clock, check=check, undo=put_back)
