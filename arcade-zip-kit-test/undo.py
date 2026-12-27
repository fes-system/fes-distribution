#!/usr/bin/env python3
"""claude: puts back what arkanoid.py changed on the claimed DE25. undo|verify DIR KIT; safe to run again.
DIR/before.json was written before the first change. The packages are undone only with KITFILES_API, the run's private host."""
import json, os, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path
KSSH = "/home/deano/lander-hilq/kits/kssh"; OWN = "http://127.0.0.1:8787/api/v1/"; ME = "mister.arkanoid"; KG = "/media/fat/claude-arcade-zip-test"
cmd, d, kit = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
if not (d / "before.json").exists(): print("nothing was changed"); sys.exit(0)
was = json.loads((d / "before.json").read_text())
def k(c, data=None):
    r = subprocess.run([KSSH, kit] + (["-i"] if data is not None else []) + [c], input=data, stdin=None if data is not None else subprocess.DEVNULL, capture_output=True, timeout=150)
    if r.returncode: raise SystemExit(f"kit command failed rc={r.returncode}: {(r.stdout + r.stderr).decode(errors='replace')[:300]}")
    return r.stdout.decode()
def own(path, body=None, method=None):
    c = f"curl -sS -m 100 -X {method or ('GET' if body is None else 'POST')} " + ("-H 'Content-Type: application/json' --data-binary @- " if body is not None else "") + f"'{OWN}{path}'"
    return json.loads(k(c, json.dumps(body).encode() if body is not None else None) or "{}")
def pc(path, body=None, method="GET"):
    q = urllib.request.Request(os.environ["KITFILES_API"] + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q, timeout=180) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return {"error": e.code, "body": e.read().decode(errors="replace")[:300]}
def libraries(): return own("library/settings").get("libraries")
if cmd == "undo":
    if own("session").get("state") not in ("idle", None): own("session/stop", {"target": "kit"}); time.sleep(8)
    if libraries() != was["libraries"]:
        now = own("library/settings")
        print("libraries", str(own("library/settings", {"libraries": [{x: l[x] for x in ("id", "system", "root")} for l in was["libraries"]], "expected_libraries_revision": now["libraries_revision"]}, "PATCH"))[:200])
    k(f"rm -rf {KG} /tmp/claude-kithand; sync")
    if os.environ.get("KITFILES_API"):
        old = {s["core_id"]: s["package_id"] for s in was["packages"]["selections"]}.get(ME); had = {p["package_id"] for p in was["packages"]["packages"]}
        now = pc("/api/v1/target/core-packages"); sel = {s["core_id"]: s["package_id"] for s in now["selections"]}.get(ME)
        if sel != old: print("selection", str(pc(f"/api/v1/target/core-selections/{ME}", {"package_id": old}, "PUT") if old else pc(f"/api/v1/target/core-selections/{ME}", {"expected_package_id": sel}, "DELETE"))[:200])
        for p in {x["package_id"] for x in now["packages"]} - had: print("package", str(pc(f"/api/v1/target/core-packages/{p}", None, "DELETE"))[:200])
bad = []
if libraries() != was["libraries"]: bad.append("library folders differ")
if k(f"[ ! -e {KG} ] && [ ! -e /tmp/claude-kithand ] && echo clean || echo left").strip() != "clean": bad.append("files left on the kit")
print("test files and library folders are back" if not bad else "NOT BACK: " + ", ".join(bad)); sys.exit(1 if bad else 0)
