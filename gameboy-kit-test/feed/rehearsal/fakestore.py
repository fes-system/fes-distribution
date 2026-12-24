"""fakestore.py: for leftovers.py and clock_proof.py (JOB=leftovers, JOB=clock), what the pretend kit's host keeps. For leftovers.py also the files of a job that its kit cut short:
GONE=entries,saves,...: these of our things are not there any more. ALIEN=x: x is not what our tests made of it: entry (another package), cartridge, save (one more file), selection, game, info, or user (somebody else's entry has our package).
KEEPS=1: the kit does not give the package away. LOSES=1: another entry goes with ours."""
import hashlib, json, os, pathlib, shutil, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import leftovers as job, mkcart
R = pathlib.Path("/tmp/fk/root"); GONE, ALIEN = os.environ.get("GONE", "").split(","), os.environ.get("ALIEN", "")
if os.environ.get("JOB") == "clock": GONE = ["entries", "saves", "package", "selection", "libraries", "games", "info"]
OTHER = "0d" * 32; S = {"revision": 7}


def entry(game, package, media): return {"game_id": game, "core_id": job.ME, "package_id": package, "media": [{"unit": 0, "role": "blob", "media_id": media, "name": game + ".gb"}]}


def fill():
    """What J8G holds after gb3b, and something of other people's of each kind."""
    ours = {} if "entries" in GONE else {g: entry(g, OTHER if ALIEN == "entry" and g == job.COLOUR else job.PACKAGE, "ee" * 32 if ALIEN == "cartridge" and g == job.COLOUR else m) for g, m in job.CARTS.items()}
    S.update(entries=ours | {"zx81-chess": entry("zx81-chess", job.PACKAGE if ALIEN == "user" else OTHER, "cc" * 32), "zx81-maze": entry("zx81-maze", OTHER, "dd" * 32)}, named={"zx81-chess", "zx81-maze"},
             packages=[OTHER] + [job.PACKAGE] * ("package" not in GONE), selections={"fes.zx81": OTHER} | ({} if "selection" in GONE else {job.ME: OTHER if ALIEN == "selection" else job.PACKAGE}),
             libraries=[{"id": "a", "system": "zx81", "root": "/run/fogcast/fesdata3/games/zx81", "count": 2}] + [{"id": x, "system": x, "root": f"{job.GAMES}/{x}", "count": 1} for x in ("gb", "gbc") if "libraries" not in GONE])
    place = lambda p: R / p.lstrip("/")
    for p in (job.SAVES, job.GAMES): shutil.rmtree(place(p), ignore_errors=True)
    for name in ["ab" * 32] + [job.save(*x) for x in job.CARTS.items() if "saves" not in GONE]: (place(job.SAVES) / name).mkdir(parents=True); (place(job.SAVES) / name / "record.bin").write_bytes(b"save")
    if ALIEN == "save": (place(job.SAVES) / job.save(job.GREY, job.CARTS[job.GREY]) / "chunk-1").write_bytes(b"x")
    if "games" not in GONE:
        for d, a in {"gb": (0, 8, 4, 3, "FES GB TEST"), "gbc": (1, 8, 16, 4, "FES GBC TEST")}.items(): (place(job.GAMES) / d).mkdir(parents=True); (place(job.GAMES) / d / f"FES Test.{d}").write_bytes(b"x" if ALIEN == "game" else mkcart.make(*a)[0])
    info = place(f"/media/fat/fogcast/state/FogCast/core-info/{job.ME}.json"); info.parent.mkdir(parents=True, exist_ok=True); info.unlink(missing_ok=True)
    if "info" not in GONE: info.write_text(json.dumps(job.RECORD | ({"source_id": "nightly"} if ALIEN == "info" else {})))


def started(game):
    """The package that a start of this game loads. It leaves a save."""
    e = S["entries"][game]; save = R / job.SAVES.lstrip("/") / job.save(game, e["media"][0]["media_id"]); save.mkdir(parents=True, exist_ok=True); (save / "record.bin").write_bytes(b"save"); return e["package_id"]


def answer(method, path, body):
    """The status and the answer to one call, or None if this is not about the store."""
    no = lambda code, what: (code, {"error": {"code": what}}); part = path.removeprefix("/api/v1/").split("/"); new = lambda: hashlib.sha256(body).hexdigest()
    if part == ["core-packages"]: S["packages"].append(new()); return 201, {"package_id": new()}
    if part == ["core-media"]: S["media"] = new(); return 201, {"media_id": new()}
    if body is not None: body = json.loads(body)
    if part == ["library", "core-entries"] and method == "POST":
        if body["package_id"] not in S["packages"] or body["media"][0]["media_id"] != S.get("media"): return no(400, "BAD_REQUEST")
        game = "fpga-" + body["title"].lower().replace(" ", "-") + "-0123456789ab"; S["entries"][game] = entry(game, body["package_id"], S["media"]); S["named"].add(game); return 201, S["entries"][game]
    if part == ["library", "core-entries"]: return 200, {"entries": [v for k, v in S["entries"].items() if k in S["named"]]}
    if part[:2] == ["library", "core-entries"]:
        e = S["entries"].get(part[2])
        if not e or method == "DELETE" and part[2] not in S["named"]: return no(404, "ROM_NOT_FOUND")
        if part[-1] == "media-name":
            if (body["expected_package_id"], body["media_id"], body["media_name"]) != (e["package_id"], e["media"][0]["media_id"], e["media"][0]["name"]): return no(409, "STALE_REVISION")
            S["named"].add(part[2])
        if method == "PUT" and len(part) == 3:
            if body["expected_package_id"] != e["package_id"] or body["package_id"] not in S["packages"]: return no(409, "STALE_REVISION")
            e["package_id"] = body["package_id"]
        if method == "DELETE":
            del S["entries"][part[2]]
            if os.environ.get("LOSES"): S["entries"].pop("zx81-maze", None)
        return 200, e
    if part == ["library", "settings"]:
        if method == "PATCH":
            if body["expected_libraries_revision"] != S["revision"]: return no(409, "STALE_REVISION")
            S["libraries"] = [x for x in S["libraries"] if x["id"] in {y["id"] for y in body["libraries"]}]; S["revision"] += 1
        return 200, {"libraries": S["libraries"], "libraries_revision": S["revision"]}
    if part[:2] == ["target", "core-packages"]:
        if method != "DELETE": return 200, {"packages": [{"package_id": x} for x in S["packages"]], "selections": [{"core_id": k, "package_id": v} for k, v in S["selections"].items()]}
        if part[2] not in S["packages"] or part[2] in S["selections"].values() or part[2] in {e["package_id"] for e in S["entries"].values()} or os.environ.get("KEEPS"): return no(409, "BUSY")
        S["packages"].remove(part[2]); return 204, None
    if part[:2] == ["target", "core-selections"] and method == "DELETE":
        if S["selections"].get(part[2]) != body["expected_package_id"]: return no(409, "STALE_REVISION")
        del S["selections"][part[2]]; return 200, {"core_id": part[2], "removed": True}
