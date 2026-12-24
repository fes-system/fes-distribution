#!/usr/bin/env python3
"""leftovers.py: takes away what our tests left on J8G, by name, and nothing else (Deano's yes of 2026-12-24 13:41 Sofia).

It runs on Powerboat inside the kit queue, in the frame of feed_proof.py, after the last test that needs these things:

    de25_pool.py --owner NAME --kit J8G --needs-video no --quiet --wait --run -- \\
        python3 -B leftovers.py --run-dir DIR --fes CHECKOUT --game ID [--look]

The kit's FPGA hung in the middle of a job. So two test cartridges of ours with their saves are still there, with the Game Boy
package that they used. Each thing must be what that job made of it, or the job deletes nothing: an entry must have our package
and our cartridge, and a save's folder is named after the core, the entry and the cartridge. Afterwards everything else that
the kit's host, the folder of the saves and the launcher's folder list must be as it was.

With --look it only says what is there. The two cartridges themselves, 128 KB each, stay in the kit's media store until somebody
runs the kit's own clean-up of unused media, which looks at everybody's.
"""
import ast
import hashlib
import json
import pathlib
import shlex
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import feed_proof as job  # noqa: E402
import mkcart  # noqa: E402


def constant(name):
    """A constant of the kit tests, which run in the harness's own namespace and can't be imported."""
    tree = ast.parse((HERE.parent / "gb_tests.py").read_text())
    return next(ast.literal_eval(x.value) for x in tree.body if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == name)


ME, PACKAGE = "mister.gameboy", "bf53f89a2a704c52bc521a6957b8b54ffeb698adb26800899773b87d324d2a6c"
GAMES, RECORD, (GREY, COLOUR) = constant("KGAMES"), constant("RECORD"), constant("KLEFT")
SAVES = "/media/fat/fogcast/core-data/media"
CARTS = {GREY: hashlib.sha256(mkcart.make(0, 8, 4, 3, "FES GB TEST")[0]).hexdigest(),
         COLOUR: hashlib.sha256(mkcart.make(1, 8, 16, 4, "FES GBC TEST")[0]).hexdigest()}


def save(game, cart):
    """The folder in which the kit's runtime keeps this game's save: MediaDataNamespace() in libmister-runtime."""
    return hashlib.sha256("\0".join(["fes-media-data-v1", ME, game, "0", cart]).encode()).hexdigest()


def info():
    """The file in which our tests told the launcher what the catalog says about this core."""
    conf = job.kit("p=$(pidof fogcast-tenfoot); tr '\\0' '\\n' < /proc/${p%% *}/environ | sed -n 's/^XDG_CONFIG_HOME=//p'").strip() or "/media/fat/fogcast/state"
    return f"{conf}/FogCast/core-info/{ME}.json"


def on_kit():
    """Everything of the kinds that our tests left something of. The two entries are asked for by name, because the host's list leaves out the ones that the launcher made."""
    target = job.own("target/core-packages")
    ids = {x["game_id"] for x in job.own("library/core-entries")["entries"]} | set(CARTS)
    entries = {x: job.own(f"library/core-entries/{x}", missing=True) for x in sorted(ids)}
    files = job.kit(f"find {GAMES} -type f 2>/dev/null | sort | while read f; do sha256sum \"$f\"; done")
    return {"entries": {k: v for k, v in entries.items() if v},
            "saves": dict(x.split(":", 1) for x in job.kit(f"cd {SAVES} 2>/dev/null && for d in *; do [ ! -d $d ] || echo $d:$(ls -A $d); done; true").splitlines()),
            "selections": {x["core_id"]: x["package_id"] for x in target["selections"]},
            "packages": sorted(x["package_id"] for x in target["packages"]),
            "libraries": job.own("library/settings")["libraries"],
            "games": dict(reversed(x.split("  ", 1)) for x in files.splitlines()),
            "info": job.kit(f"cat {shlex.quote(info())} 2>/dev/null || true")}


def ours(now):
    """The part of all that which is ours, and what is wrong with it."""
    entries = {k: v for k, v in now["entries"].items() if k in CARTS}
    mine = {"entries": entries, "saves": {k: v for k, v in now["saves"].items() if k in map(save, CARTS, CARTS.values())}, "selections": {k: v for k, v in now["selections"].items() if k == ME},
            "packages": [x for x in now["packages"] if x == PACKAGE], "libraries": [x for x in now["libraries"] if x["root"].startswith(GAMES + "/")], "games": now["games"], "info": now["info"]}
    wrong = [f"{k} has another package or cartridge" for k, v in entries.items() if v["package_id"] != PACKAGE or [x["media_id"] for x in v["media"]] != [CARTS[k]]]
    wrong += [f"{k} has our package" for k, v in now["entries"].items() if k not in CARTS and v.get("package_id") == PACKAGE]
    wrong += [f"save {k} holds {v}" for k, v in mine["saves"].items() if v != "record.bin"]
    wrong += [f"{k} is not our cartridge" for k, v in now["games"].items() if v not in CARTS.values()]
    if mine["selections"].get(ME, PACKAGE) != PACKAGE:
        wrong.append(f"the kit's {ME} is {mine['selections'][ME]}")
    if now["info"] and json.loads(now["info"]) != RECORD:
        wrong.append("what the launcher knows about the core is not from our tests")
    return mine, wrong


def rest(now):
    """All that is not ours."""
    mine, _ = ours(now)
    return {k: {x: y for x, y in v.items() if x not in mine[k]} if isinstance(v, dict) else [x for x in v if x not in mine[k]] for k, v in now.items() if k != "info"}


def remove(mine):
    for game, entry in mine["entries"].items():
        # The host takes away an entry that the launcher made only once it is an ordinary one, and a name for its file makes it that.
        for media in entry["media"]:
            job.own(f"library/core-entries/{game}/media-name", "PUT", {"unit": media["unit"], "expected_package_id": PACKAGE, "media_id": media["media_id"], "media_name": media["name"]})
        job.own(f"library/core-entries/{game}", "DELETE")
        job.say(f"deleted: entry {game}")
    for name in mine["saves"]:
        job.kit(f"cd {SAVES} && rm {name}/record.bin && rmdir {name} && sync")
        job.say(f"deleted: save {name}")
    if mine["libraries"]:
        now = job.own("library/settings")
        left = [{k: x[k] for k in ("id", "system", "root")} for x in now["libraries"] if x not in mine["libraries"]]
        job.own("library/settings", "PATCH", {"libraries": left, "expected_libraries_revision": now["libraries_revision"]})
        job.say(f"deleted: library folders {[x['root'] for x in mine['libraries']]}")
    if job.kit(f"[ ! -e {GAMES} ] || echo there").strip():
        job.kit(f"rm -r {GAMES}")
        job.say(f"deleted: folder {GAMES}, {len(mine['games'])} files")
    if mine["selections"]:
        job.own(f"target/core-selections/{ME}", "DELETE", {"expected_package_id": PACKAGE})
        job.say(f"deleted: the choice of a package for {ME}")
    if mine["packages"]:
        job.own(f"target/core-packages/{PACKAGE}", "DELETE")
        job.say(f"deleted: package {PACKAGE}")
    if mine["info"]:
        job.kit(f"rm {shlex.quote(info())}; rmdir $(dirname {shlex.quote(info())}) 2>/dev/null || true")
        job.say(f"deleted: {info()}")


def main():
    job.say(f"leftovers on {job.SERIAL}, claim {job.TOKEN}")
    try:
        before = job.preflight()
        now = on_kit()
        mine, wrong = ours(now)
        job.note("on-kit-before.json", json.dumps(now, indent=1))
        job.say(f"ours: {json.dumps(mine)}")
        job.say(f"not ours: {json.dumps({k: list(v) if isinstance(v, dict) else v for k, v in rest(now).items()})}")
        if wrong:
            raise job.Preflight("; ".join(wrong))
    except (Exception, job.Stopped) as e:  # noqa: BLE001
        job.say(f"not started: {e!r}")
        return 3
    if ARGS.look:
        return 0
    job.state(mutated=True)
    failed = ""
    try:
        remove(mine)
    except (Exception, job.Stopped) as e:  # noqa: BLE001
        failed = repr(e)
        job.say(f"STOPPED: {failed}")
    after = on_kit()
    job.note("on-kit-after.json", json.dumps(after, indent=1))
    left, _ = ours(after)
    clean = not failed and not any(left.values()) and rest(after) == rest(now)
    job.say(f"still there of ours: {json.dumps({k: v for k, v in left.items() if v})}; everything else as before: {rest(after) == rest(now)}")
    job.wait_ready()
    ok = job.verify(before, False)
    job.note("verdict.json", json.dumps({"kit": job.KIT_ID, "serial": job.SERIAL, "claim_token": job.TOKEN, "restore_verified": ok, "clean": clean}, indent=1))
    job.say(f"RESULT: {'PASS' if clean else 'FAIL'}")
    return 0 if ok and clean else 1


if __name__ == "__main__":
    options = job.arguments(__doc__)
    options.add_argument("--look", action="store_true", help="only say what is there")
    ARGS = options.parse_args()
    job.run(ARGS, main=main)
