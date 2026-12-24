"""gb_tests.py: the Game Boy kit jobs. net.py runs this file in its own namespace, so host, kit, note, press, must, done, pace, recorder and the rest are the harness's.

gb1: our two test cartridges (a .gb and a .gbc), the two acid2 pictures and a few real games, all over the network.
gb2: from the kit itself, for fes PRs 1013 and 1028. The kit's own host scans two small test cartridges, its own screen finds and starts them, and a keyboard and a pad made on the kit (kithand) do what a person would. It puts everything back.
gb4: fes PR 1036, Stop with a core that never finishes reading its save.
gb5: fes PR 1037, the game count on the SYSTEMS wall, with gb2's folders and hands."""
import hashlib
import math
import os
import queue
import re
import shlex
import threading
import urllib.error
from subprocess import PIPE, Popen  # not the module: net.py has a subprocess object of its own

sys.path.insert(0, str(K / "cart"))
import read_cart  # noqa: E402

FAST = 109  # the pad's X, which the core uses for fast forward
FPS = 59.7275
CARTS = {"gb-test": ("gb", "FES Game Boy Test", {"model": "01", "speed": "FF", "vram": "N/A", "hbl": "N/A", "banks": "0040"}, 20, 32768),
         "gbc-test": ("gbc", "FES Game Boy Color Test", {"model": "11", "speed": "FE", "vram": "OK", "hbl": "OK", "banks": "0200"}, 45, 131072)}
ACID = {"dmg-acid2": ("gb", "dmg-acid2", "dmg-acid2-dmg.png"), "cgb-acid2": ("gbc", "cgb-acid2", "cgb-acid2.png")}


def gb_find(want):
    """Game IDs by slug; want is {slug: (system, title)}. Each file in kt/games/<system> becomes a core entry that keeps its file name, because this host starts a scanned gb or gbc row only through an entry."""
    out = {}
    for n, (slug, (system, title)) in enumerate(want.items()):
        out[slug] = None
        files = sorted((K / "games" / system).glob("*." + system))
        hit = [f for f in files if f.stem.lower() == title.lower()] or [f for f in files if f.stem.lower().startswith(title.lower())]
        if len(hit) != 1:
            note("library", slug, False, f"{len(hit)} files match {system} {title}"); continue
        sha = hashlib.sha256(hit[0].read_bytes()).hexdigest()
        rc, med, t1 = host.cli("core-media-install", str(hit[0])); mid = med.get("media_id", "")
        if rc or mid != sha:
            note("library", slug, False, f"{hit[0].name}: install rc {rc}, media {mid}, file sha256 {sha} {t1[:300]}"); continue
        rc, e, t2 = host.cli("core-entry", f"gb{time.strftime('%H%M%S')}-{n} {title}", PKG.stem, "blob", f"{mid}={hit[0].name}")
        gid = e.get("game_id") if rc == 0 else None
        if gid: out[slug] = gid; ids.add(gid)
        note("library", slug, bool(gid), f"{hit[0].name}: media = file sha256 {sha}, entry {gid}" if gid else f"{hit[0].name}: entry rc {rc} {t2[:300]}")
    return out


def gb_frame(label, src="raw"):
    """The core's own picture (or the finished one) as RGB pixels and size, and when it was taken."""
    png = OUT / f"{label}.png"; t = time.time()
    png.write_bytes(host.opener.open(API + f"/api/v1/session/frame?source={src}&format=png", timeout=30).read())
    return read_cart.picture(png), (t + time.time()) / 2


def gb_read(label, src="raw"):
    """What the test cartridge's screen says."""
    (px, w, h), at = gb_frame(label, src)
    return read_cart.judge(read_cart.text(px, w, h)) | {"size": [w, h], "at": round(at, 3)}


def gb_settle(label, seconds):
    """Reads the screen until the cartridge has read its whole ROM once."""
    end = time.time() + seconds
    while True:
        r = gb_read(label)
        if r["result"] in ("PASS", "FAIL") or time.time() > end: return r
        time.sleep(0.5)


def gb_rate(a, b):
    """Frames a second by the cartridge's own count."""
    if not (a["frames"] and b["frames"]) or "~" in a["frames"] + b["frames"]: return 0.0
    return round(((int(b["frames"], 16) - int(a["frames"], 16)) & 0xFFFF) / (b["at"] - a["at"]), 2)


def gb_pads(slug):
    """Each button alone: the cartridge must show it while it is held, nothing after, and in the end all eight as seen."""
    att, seen, wrong = bool(host.input_session()), 0, []
    for name, code, bit in (("right", RIGHT, 1), ("left", LEFT, 2), ("up", UP, 4), ("down", DOWN, 8), ("A", A, 16), ("B", B, 32), ("Select", SELECT, 64), ("Start", START, 128)):
        x = event(code, True); time.sleep(0.25); held = gb_read(f"{slug}-pad-{name}"); y = event(code, False); time.sleep(0.25); free = gb_read(f"{slug}-pad-off"); seen |= bit
        if "error" in x or "error" in y or (held["pads"], free["pads"], free["seen"]) != (f"{bit:02X}", "00", f"{seen:02X}"): wrong.append([name, held["pads"], free["pads"], free["seen"], str(x.get("error", ""))[:60]])
    note("pads", slug, att and not wrong, f"attached={att}, wrong: {json.dumps(wrong)}" if wrong or not att else "all eight, each alone")


def gb_fast(slug):
    """Fast forward held for a while: the cartridge goes on comparing its ROM, now with the memory at its limit. Then normal speed again."""
    x = event(FAST, True); time.sleep(1); a = gb_read(f"{slug}-fast-1"); time.sleep(12); b = gb_read(f"{slug}-fast-2"); y = event(FAST, False); time.sleep(1)
    c1 = gb_read(f"{slug}-fast-3"); time.sleep(5); d = gb_read(f"{slug}-fast-4"); fast, after = gb_rate(a, b), gb_rate(c1, d)
    note("fast forward", slug, fast > 1.8 * FPS and abs(after - FPS) < 3 and b["ok"] and d["ok"] and "error" not in x and "error" not in y, json.dumps({"frames a second held": fast, "after": after, "bad": d["bad"], "rounds": [a["rounds"], d["rounds"]]}))


def gb_palette(slug):
    """A setting changed while the game runs: the green palette and back."""
    def lightest(label):
        px, w, h = gb_frame(label)[0]; return max({(px[i] >> 3, px[i + 1] >> 2, px[i + 2] >> 3) for i in range(0, len(px), 3)}, key=sum)
    note("settings", slug + " list", None, json.dumps([[o["label"], o["values"][o["value"]]] for o in options()]))
    was = setopt("Palette", "Green"); time.sleep(1); green = lightest(slug + "-green"); setopt("Palette", was); time.sleep(1); back = lightest(slug + "-grey")
    note("settings", slug + " palette", green == (0x9B >> 3, 0xBC >> 2, 0x0F >> 3) and back == (31, 63, 31), json.dumps({"lightest with Green (5-6-5 bits)": green, "after": back}))


def gb_tones(slug, path):
    """440 Hz on the left and 659 Hz on the right for the whole recording: exact pitch, no period longer or shorter than the rest, no trace of the other side."""
    with wave.open(str(path)) as f: rate = f.getframerate(); s = array.array("h", f.readframes(f.getnframes()))
    out, ok = {}, True
    for side, ch, hz, other in (("left", 0, 131072 / 298, 131072 / 199), ("right", 1, 131072 / 199, 131072 / 298)):
        x = s[ch::2]; x = x[rate // 2:len(x) - rate // 2]; m = sum(x) / max(1, len(x)); amp = sorted(abs(v - m) for v in x[:rate])[rate // 2] if len(x) > rate else 0
        up, high = [], True
        for i, v in enumerate(x):
            if high and v < m - amp / 3: high = False
            elif not high and v > m + amp / 3: high = True; up.append(i)
        got = (len(up) - 1) * rate / (up[-1] - up[0]) if len(up) > 2 else 0; gaps = [b - a for a, b in zip(up, up[1:])] or [0]

        def level(f):
            return abs(sum(v * complex(math.cos(2 * math.pi * f * i / rate), math.sin(2 * math.pi * f * i / rate)) for i, v in enumerate(x[:rate]))) / rate
        own, cross = (level(hz), level(other)) if len(x) > rate else (0, 0)
        good = amp > 100 and abs(got - hz) < 0.1 and max(gaps) <= rate / hz + 3 and min(gaps) >= rate / hz - 3 and cross < own / 50; ok &= good
        out[side] = {"hz": round(got, 3), "wanted": round(hz, 3), "level": round(amp), "seconds": round(len(x) / rate, 1), "periods": [min(gaps), max(gaps)], "other side": f"{100 * cross / own:.2f}%" if own else None}
    note("tones", slug, ok, json.dumps(out))


def gb_cart(slug, gid):
    """One test cartridge, started twice: everything it checks, the pads, fast forward, a minute of frame rate and sound, then the saved RAM."""
    _, _, want, wait, size = CARTS[slug]; right = lambda r: r["ok"] and all(r[k] == v for k, v in want.items())  # noqa: E731
    old = manifest(); at = must(slug, gid); base = fields(); r = gb_settle(slug + "-first", wait); note("cartridge", slug, right(r), json.dumps(r))
    guard("shape", slug, aspect, slug, False); q = gb_read(slug + "-display", "display"); note("display", slug, right(q), json.dumps({k: q[k] for k in ("size", "model", "banks", "result")}))
    guard("pads", slug, gb_pads, slug); guard("fast forward", slug, gb_fast, slug)
    if slug == "gb-test": guard("settings", slug, gb_palette, slug)
    LAST[0] = time.time(); rec = recorder(slug + "-sound"); guard("pacing", slug, pace, slug, FPS); rec.stop(); guard("tones", slug, gb_tones, slug, rec.path)
    e = gb_read(slug + "-last"); now = fields(); note("cartridge", slug + " at the end", right(e) and int(e["rounds"], 16) > int(r["rounds"], 16), json.dumps(e))
    note("underflows", slug, now["underflows"] == base["underflows"] and not now["error"], json.dumps({"after the start": base, "at the end": now})); done(slug, at)
    new = manifest(); files = [[p, int(kit(f"wc -c < '{DATA}/{p}'").strip() or 0)] for p in new if new[p] != old.get(p)]
    note("save", slug + " size", any(size <= n < size + 512 for _, n in files), json.dumps({"saved RAM": size, "files changed, with their header and digest": files})[:900])
    at = must(slug + "-again", gid); s = gb_settle(slug + "-again", wait)
    note("save", slug, right(s) and s["saved"] == "OK" and int(s["starts"], 16) == int(r["starts"], 16) + 1, json.dumps({"first start": [r["saved"], r["starts"]], "second start": [s["saved"], s["starts"]], "result": s["result"]})); done(slug + "-again", at)


def gb_acid(slug, gid, ref):
    """The acid2 picture against its reference, pixel for pixel, in the 5-6-5 bits the kit captures. The colour one goes through the core's screen colours first."""
    def screen(r, g, b):
        r, g, b = r >> 3, g >> 3, b >> 3
        return tuple(min(960, v) >> 2 for v in (r * 26 + g * 4 + b * 2, g * 24 + b * 8, r * 6 + g * 4 + b * 22))
    at = must(slug, gid); time.sleep(5); px, w, h = gb_frame(slug)[0]; want, ww, wh = read_cart.picture(K / "cart" / ref); shot(slug + "-display")
    five = lambda c: (c[0] >> 3, c[1] >> 2, c[2] >> 3)  # noqa: E731
    pixels = lambda p: [tuple(p[i:i + 3]) for i in range(0, len(p), 3)]  # noqa: E731
    good = [five(screen(*c) if slug.startswith("cgb") else c) for c in pixels(want)]; got = [five(c) for c in pixels(px)]
    off = [i for i, (a, b) in enumerate(zip(got, good)) if a != b]
    note("picture", slug, (w, h) == (ww, wh) == (160, 144) and not off, json.dumps({"size": [w, h], "pixels": len(good), "different": len(off), "first": [[i % 160, i // 160, got[i], good[i]] for i in off[:4]]})); done(slug, at)


def gb_game(slug, gid):
    """Half a minute of a real game: its pictures, sound, frame rate and the log. Start and A are pressed on the way."""
    at = must(slug, gid); t0 = time.time(); base = fields(); att = bool(host.input_session()); rec = recorder(slug + "-sound"); seen, bad = [], []
    for k in range(1, 9):
        time.sleep(max(0, t0 + 4 * k - time.time())); px, w, h = gb_frame(f"{slug}-{4 * k:02d}")[0]; flat = len({px[i:i + 3] for i in range(0, len(px), 3)}) < 2; seen.append("flat" if flat else hashlib.sha1(px).hexdigest()[:8])
        if k in (4, 5, 6, 7): bad += press(START if k != 6 else A)
    rec.stop(); secs = time.time() - t0; now = fields(); fps = round((now["source_frames_observed"] - base["source_frames_observed"]) / secs, 2); s = sound(rec.path); shot(slug + "-display")
    note("picture", slug, len(set(seen) - {"flat"}) >= 2 and (w, h) == (160, 144), json.dumps({"size": [w, h], "every 4 s": seen})); note("sound", slug, s["peak_rms"] >= 100, json.dumps(s))
    note("running", slug, abs(fps - FPS) < 1 and now["underflows"] == base["underflows"] and not now["error"] and att and not bad, json.dumps({"source_fps": fps, "underflows": now["underflows"] - base["underflows"], "pad": [att, bad[:2]], "at the end": now})); done(slug, at)


def gb_facts():
    """What the kit's own launcher has, for the job that starts games from the kit's screen. It only reads, and leaves tokens out."""
    root = "/run/fogcast/fesdata3"
    for name, cmd in {"processes": "ps -o pid,args 2>/dev/null || ps", "host-files": f"ls -la {root} {root}/* 2>&1 | head -150", "host-config": f"grep -v -i 'token\\|secret\\|password\\|pin' {root}/fogcast-host/config.toml",
                      "launcher": "for p in $(pidof fogcast-tenfoot fogcast-kit); do tr '\\0' ' ' < /proc/$p/cmdline; echo; tr '\\0' '\\n' < /proc/$p/environ | grep -v -i 'token\\|secret'; ls -l /proc/$p/cwd /proc/$p/exe; done",
                      "prefs": "find / -xdev \\( -name tenfoot.json -o -name core-info \\) 2>/dev/null; find /run /media /root /home -name tenfoot.json -o -name core-info 2>/dev/null", "input": "cat /proc/bus/input/devices; ls -la /dev/uinput /dev/input",
                      "host-api": "for u in session library/scan 'games?limit=3' kit/local-cores library/settings; do echo \"== $u\"; curl -s -m 10 http://127.0.0.1:8787/api/v1/$u | sed 's/\\(token[a-z_]*\": *\"\\)[^\"]*/\\1-/gI' | head -c 4000; echo; done", "space": f"df -h {root} /tmp"}.items():
        try: (OUT / f"kit-{name}.txt").write_text(kit(cmd, timeout=60))
        except Exception as e: note("facts", name, None, repr(e)[:150])  # noqa: BLE001
    try: gb_frame("kit-home", "display")
    except Exception as e: note("facts", "home", None, repr(e)[:150])  # noqa: BLE001


def gb1(carts=tuple(CARTS), acid=tuple(ACID)):
    guard("facts", "kit", gb_facts); games = {}
    for i, line in enumerate(x for x in (K / DIR / "games.txt").read_text().splitlines() if x.strip()):
        system, title = line.split("\t"); games[f"game{i + 1}-{re.sub('[^a-z0-9]+', '-', title.lower()).strip('-')[:24]}"] = (system, title)
    found = gb_find({s: CARTS[s][:2] for s in carts} | {s: ACID[s][:2] for s in acid} | games)
    for slug in carts:
        if found[slug]: guard("cartridge", slug, gb_cart, slug, found[slug])
    for slug in acid:
        if found[slug]: guard("picture", slug, gb_acid, slug, found[slug], ACID[slug][2])
    for slug in games:
        if found[slug]: guard("game", slug, gb_game, slug, found[slug])
    time.sleep(5); s = shot("home"); note("home", "Home after the last Stop", bool(s) and s["colours"] > 2, json.dumps(s))


def gb1c():
    """The Color cartridge alone, for the frame rate that the second run lost to a fault in net.py."""
    gb1(("gbc-test",), ())


EARLY = "3719812d4a9240191b792aa12fcfdabcd71e580a00837049de2befec8faed72d"  # our second package: with the Color cartridge it never finishes reading its save


def gb_left():
    """How often the runtime has said that a core never finished reading its save, so that the last one stays."""
    events = json.loads(kit("cat /run/mister-runtime.events.json"))["events"]
    return sum(e["kind"] == "mister_shell.save" and "never finished reading" in e.get("detail", {}).get("message", "") for e in events)


def gb_trace(on):
    """The kernel's own messages about each step of an FPGA load, on or off. A kit without debugfs has one in between."""
    d, mine = "/sys/kernel/debug", "/tmp/gb-debugfs"
    before = f"[ -e {d}/dynamic_debug ] || {{ mount -t debugfs none {d} && touch {mine}; }}; " if on else ""
    after = "" if on else f"; if [ -e {mine} ]; then umount {d} && rm {mine}; fi"
    kit(f"{before}for f in stratix10-svc.c stratix10-soc.c; do echo \"file $f {'+' if on else '-'}p\" > {d}/dynamic_debug/control; done{after}")


def gb_silent(at):
    """The kit's log since at, if a start failed there because the core's clock stands still: the FPGA took the core, but the core never answered."""
    said = kit(f"tail -c +{at + 1} {LOG}", binary=True).decode(errors="replace"); return said if "the core has not taken the last GPO word" in said else ""


def gb_still(label):
    """Whether the core came up but stays on the Game Boy's own boot screen for ever, with wrong data from the cartridge. Our cartridges' screens never stand still."""
    (a, w, h), _ = gb_frame(label + "-1"); time.sleep(5); (b, _, _), _ = gb_frame(label + "-2"); return a == b and not read_cart.judge(read_cart.text(a, w, h))["model"]


# Some starts of this core come to nothing, whoever makes them: the core stays silent or stands still (both above; fes PR 1077 is about them). The tests here are about other things. They note such a start, and make it again.
TRIES = 10


def gb_start(label, gid, package):
    """Starts the entry with the package that it has now, which launch() does for the job's own only. Returns the log's length and gb_left() before the start that came up."""
    for go in range(1, TRIES + 1):
        same_boot(label); at, left = logsize(), gb_left(); r = host.req("/api/v1/session/launch", {"game_id": gid, "target": "de25"}, timeout=300); LAST[0] = time.time()
        if r.get("state") == "active" or not (said := gb_silent(at)): break
        (OUT / f"{label}-silent-{go}.log").write_text(said); note("silent core", f"{label}, start {go}", None, json.dumps(r)[:300]); end = time.time() + 60
        while host.req("/api/v1/session").get("state") not in ("idle", "failed") and time.time() < end: time.sleep(2)
        time.sleep(5)
    runs = (host.req("/api/v1/session").get("core_package") or {}).get("package_id"); ok = r.get("state") == "active" and runs == package
    note("launch", label, ok, f"start {go}: {json.dumps(r)[:500]}")
    if not ok: raise SystemExit(f"{label}: load failed or another package ({runs}), stopping for recovery")
    return at, left


def gb_session(label, gid, package, play):
    """One start and one Stop, with play(label) between them. Stop must have ended the core within the 15 s that the agent gives it. Returns what play returned, and how often the runtime left the save alone."""
    for go in range(1, TRIES + 1):
        at, left = gb_start(label, gid, package); got = play(label); still = isinstance(got, dict) and "model" in got and not got["model"] and gb_still(f"{label}-still-{go}")
        t = time.monotonic(); ok = stop(label); secs = time.monotonic() - t; LAST[0] = time.time(); f = faults(at)
        note("stop time", label, ok and secs < 15, f"{secs:.1f} s"); note("log", label, None if package == EARLY else not f, " | ".join(f)[:900] or "no fault lines")
        if not ok: raise SystemExit(f"{label}: Stop failed, stopping for recovery")
        time.sleep(3)
        if not still: break
        note("still core", f"{label}, try {go}", None, "it stayed on the Game Boy's boot screen, so once more")
    shot(label + "-after"); (OUT / f"{label}-kernel.txt").write_text(kit("dmesg")); return got, gb_left() - left


def gb4():
    """fes PR 1036: Stop ends a core that never finishes reading its save, and leaves that save alone. An early package is such a core. The pinned one saves as before, also when Stop comes right after the start."""
    slug = "gbc-test"; system, title, want, wait, _ = CARTS[slug]; right = lambda r: r["ok"] and all(r[k] == v for k, v in want.items())  # noqa: E731
    gid = gb_find({slug: (system, title)})[slug]; rc, _, text = host.cli("core-install", str(W / "pkg1" / f"{EARLY}.fcore")); note("kit", "early package on the PC host", not rc, text[:300])
    if rc or not gid: return

    def use(package, old):
        rc, _, text = host.cli("core-select", gid, old, package)
        if rc: raise RuntimeError(f"core-select {package[:8]}: {text[:300]}")
    settle = lambda x: gb_settle(x, wait); at_once = lambda x: None; look = lambda x: (time.sleep(12), shot(x), fields())[2]; starts = lambda r: int(r["starts"], 16)  # noqa: E731
    guard("kernel", "trace on", gb_trace, True); clean = manifest(); a, n = gb_session("first", gid, PKG.stem, settle); saved = manifest(); mine = [p for p in saved if saved[p] != clean.get(p)]
    note("save", "first", right(a) and a["saved"] == "NEW" and mine and not n, json.dumps({"screen": a, "files": mine}))
    guard("kernel", "trace off", gb_trace, False)  # one start and Stop is enough to see where a load's time goes
    use(EARLY, PKG.stem)
    for label, play in (("stuck", look), ("stuck-at-once", at_once)):
        got, n = gb_session(label, gid, EARLY, play); now = manifest(); other = sorted(p for p in {*now, *saved} if now.get(p) != saved.get(p))
        note("save", label, not other and n == 1, json.dumps({"files changed": other, "times the runtime left the save alone": n, "the core": got}))
    use(PKG.stem, EARLY); b, n = gb_session("again", gid, PKG.stem, settle); note("save", "again", right(b) and b["saved"] == "OK" and starts(b) == starts(a) + 1 and not n, json.dumps(b))
    _, n = gb_session("at-once", gid, PKG.stem, at_once); note("save", "at-once", not n, "Stop right after the start"); c, n = gb_session("last", gid, PKG.stem, settle)
    # The start before may have ended before the cartridge counted it.
    note("save", "last", right(c) and c["saved"] == "OK" and starts(c) - starts(b) in (1, 2) and not n, json.dumps(c)); time.sleep(5); s = shot("home"); note("home", "Home after the last Stop", bool(s) and s["colours"] > 2, json.dumps(s))


OWN = "http://127.0.0.1:8787/api/v1/"  # the kit's own host
KGAMES = "/run/fogcast/fesdata3/gb2-test-games"
KCARTS = {"grey": ("gb", "FES Grey Test", {"model": "01", "speed": "FF", "vram": "N/A", "hbl": "N/A", "banks": "0008"}),
          "colour": ("gbc", "FES Colour Test", {"model": "11", "speed": "FE", "vram": "OK", "hbl": "OK", "banks": "0008"})}
# What the catalog will say about this core. Without it the launcher takes the core for one nobody described and pairs no cartridge with it.
RECORD = {"source_id": "official", "core": {"core_id": "mister.gameboy", "system": "gb", "family_id": "gb", "label": "Game Boy", "description": "Game Boy, Game Boy Color and MegaDuck", "core_class": "handheld", "origin": "mister-port",
          "standing": "experimental", "release_scope": "v2", "version": "1", "license": "GPL-3.0-only", "media_profile": {"extensions": [".gbc", ".gb", ".bin"], "requires_media": True, "supports_saves": True}, "presentation": {"family_label": "Game Boy"}}}


def own(path, body=None, method=None):
    """One call to the kit's own host. A refusal comes back as {"error": status, "body": text}."""
    head = "-H 'Content-Type: application/json' --data-binary @- " if body is not None else ""
    cmd = f"curl -sS -m 100 -w '\\n%{{http_code}}' -X {method or ('GET' if body is None else 'POST')} {head}{shlex.quote(OWN + path)}"
    text, code = kit(cmd, data=json.dumps(body).encode() if body is not None else None, timeout=120).rsplit("\n", 1)
    return (json.loads(text) if text.strip() else {}) if code.startswith("2") else {"error": int(code), "body": text[:500]}


def pc(path, body=None, method="GET"):
    """The same for the harness's PC host, which holds the package."""
    q = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"}, method=method)
    try:
        with host.opener.open(q, timeout=180) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return {"error": e.code, "body": e.read().decode(errors="replace")[:500]}


class Hands:
    """The keyboard and the pad on the kit. They are there as long as this connection is."""
    def __init__(self):
        kit("cat > /tmp/kithand && chmod 700 /tmp/kithand", data=(K / "cart" / "kithand").read_bytes(), timeout=120)
        self.p = Popen(["/home/deano/lander-hilq/kits/kssh", os.environ["C_KIT"], "-i", "exec /tmp/kithand 2>&1"], stdin=PIPE, stdout=PIPE, text=True)
        self.q = queue.Queue(); threading.Thread(target=lambda: [self.q.put(x.strip()) for x in self.p.stdout], daemon=True).start()
        got = self.q.get(timeout=40)
        if got != "ready": raise RuntimeError(f"kithand: {got}")

    def __call__(self, *lines, gap=0.0):
        for line in lines:
            LAST[0] = time.time(); self.p.stdin.write(line + "\n"); self.p.stdin.flush(); got = self.q.get(timeout=60)
            if got != "ok": raise RuntimeError(f"{line}: {got}")
            time.sleep(gap)

    def close(self):
        try: self.p.stdin.close(); self.p.wait(20)
        finally: self.p.kill()


def own_idle(seconds):
    """Waits until the kit's own host has no game; what it says in the end."""
    end = time.time() + seconds
    while True:
        s = own("session").get("state", "?")
        if s == "idle" or time.time() > end: return s
        time.sleep(1)


def own_info():
    """Where the launcher keeps what the catalog says about this core."""
    conf = kit("p=$(pidof fogcast-tenfoot); tr '\\0' '\\n' < /proc/${p%% *}/environ | sed -n 's/^XDG_CONFIG_HOME=//p'").strip() or "/media/fat/fogcast/state"
    return f"{conf}/FogCast/core-info/{ME}.json"


def own_no_info(info):
    kit(f"rm -f {info}; rmdir $(dirname {info}) 2>/dev/null || true")


def own_package(was, kind="undo"):
    """The kit's core packages and selections as they were."""
    pid = PKG.stem; had = {p["package_id"] for p in was["packages"]["packages"]}; sel = {s["core_id"]: s["package_id"] for s in was["packages"]["selections"]}.get(ME)
    r = [pc(f"/api/v1/target/core-selections/{ME}", {"package_id": sel}, "PUT") if sel else pc(f"/api/v1/target/core-selections/{ME}", {"expected_package_id": pid}, "DELETE")]
    if pid not in had: r.append(pc(f"/api/v1/target/core-packages/{pid}", None, "DELETE"))
    now = pc("/api/v1/target/core-packages"); return note(kind, "package", now.get("selections") == was["packages"]["selections"] and {p["package_id"] for p in now["packages"]} == had, json.dumps(r)[:500])


def own_libraries(was, kind="undo"):
    """The library folders as they were."""
    r = own("library/settings", {"libraries": [{k: x[k] for k in ("id", "system", "root")} for x in was["libraries"]], "expected_libraries_revision": own("library/settings")["libraries_revision"]}, "PATCH")
    now = own("library/settings").get("libraries"); return note(kind, "libraries", now == was["libraries"], json.dumps([r.get("error"), r.get("body"), now])[:500])


# What the launcher calls the entries it makes for our two cartridges on a kit.
KLEFT = ("fpga-fes-grey-test-2-72e75fff5d55", "fpga-fes-colour-test-2-22de40cb0ef6")


def own_tidy():
    """Takes away what an earlier run left behind because its kit hung. Our folders among the library's say that there was one, or our package, or an entry that uses it. Then our entries, folders, package, selection and catalog entry are all its."""
    now = own("library/settings")["libraries"]; clean = [x for x in now if "/gb2-test-games/" not in x["root"]]
    packages = pc("/api/v1/target/core-packages"); entries = [e for e in (own("library/core-entries/" + x) for x in sorted({*KLEFT, *(e["game_id"] for e in own("library/core-entries").get("entries", []))})) if e.get("package_id") == PKG.stem]
    if clean == now and not entries and PKG.stem not in {p["package_id"] for p in packages["packages"]}: return
    info = own_info(); record = kit(f"cat {info} 2>/dev/null || true", binary=True); (OUT / "kit-left-behind.json").write_text(json.dumps({"libraries": now, "packages": packages, "entries": entries}, indent=1))
    was = {"libraries": clean, "packages": {"packages": [p for p in packages["packages"] if p["package_id"] != PKG.stem], "selections": [s for s in packages["selections"] if s["core_id"] != ME]}}
    if any(s["core_id"] == ME and s["package_id"] != PKG.stem for s in packages["selections"]) or record not in (b"", json.dumps(RECORD).encode()): raise RuntimeError("what is on the kit is not only ours: see kit-left-behind.json")
    ok = own_forget({slug: g["id"] for slug, (_, title, _) in KCARTS.items() for g in own("games?limit=10&availability=all&q=" + urllib.parse.quote(title)).get("games", []) if g["title"] == title}, "tidy")
    for e in entries:  # the ones that no scanned game led to
        if "error" not in own("library/core-entries/" + e["game_id"]): ok = own_remove(e, "entry " + e["game_id"], "tidy") and ok
    ok = own_libraries(was, "tidy") and ok; kit(f"rm -rf {KGAMES}"); ok = own_package(was, "tidy") and ok; own_no_info(info)
    if not ok: raise RuntimeError("the earlier run's things are not all gone")


def own_setup(undo, was):
    """The core, its catalog entry, the two folders and the hands. Each step first says how it is undone. Returns the hands and the two games' IDs."""
    pid = PKG.stem; info = own_info(); old = kit(f"cat {info} 2>/dev/null || true", binary=True)
    undo.append(("catalog entry", lambda: kit(f"cat > {info}", data=old) if old else own_no_info(info)))
    # First the entry, then the core: the launcher remembers a core that had none.
    kit(f"mkdir -p $(dirname {info}) && cat > {info}", data=json.dumps(RECORD).encode())
    undo.append(("package", lambda: own_package(was))); r = pc(f"/api/v1/target/core-selections/{ME}", {"package_id": pid}, "PUT"); note("kit", "core installed and selected", r.get("package_id") == pid, json.dumps(r)[:500])
    cores = [c for c in own("kit/local-cores").get("cores", []) if c["core_id"] == ME]; note("kit", "core in the kit host's own list", len(cores) == 1 and cores[0].get("cartridge") is True, json.dumps(cores))
    import mkcart
    undo.append(("games", lambda: kit(f"rm -rf {KGAMES}")))
    for system, title, _ in KCARTS.values():
        rom = mkcart.make(1, 8, 16, 4, "FES GBC TEST") if system == "gbc" else mkcart.make(0, 8, 4, 3, "FES GB TEST")
        kit(f"mkdir -p {KGAMES}/{system} && cat > '{KGAMES}/{system}/{title}.{system}'", data=rom[0])
    undo.append(("libraries", lambda: own_libraries(was)))
    for system, _, _ in KCARTS.values():
        r = own("library/settings", {"add_library": {"system": system, "root": f"{KGAMES}/{system}"}}, "PATCH")
        if "error" in r: raise RuntimeError(f"folder for {system}: {r}")
    for _ in range(60):
        time.sleep(1); scan = own("library/scan")
        if scan.get("running") is False: break
    games = {}
    for slug, (system, title, _) in KCARTS.items():
        got = own("games?limit=10&availability=all&q=" + urllib.parse.quote(title)).get("games", []); note("library", slug, len(got) == 1 and (got[0]["system"], got[0]["title"]) == (system, title), json.dumps(got)[:700]); games[slug] = got[0]["id"]
    LAST[0] = time.time()
    try: note("kit", "launcher restarted", True, kit(f"fes-kit-software restart-service fogcast-tenfoot --request-id {os.urandom(32).hex()}", timeout=240)[-400:])
    except Exception as e: note("kit", "launcher restarted", None, f"it goes on without: {e!r}"[:400])  # noqa: BLE001
    LAST[0] = time.time(); undo.append(("hands' program", lambda: kit("rm -f /tmp/kithand"))); hands = Hands(); undo.append(("hands", hands.close)); time.sleep(3); shot("own-home")
    return hands, games


def own_remove(e, label, kind="undo"):
    """Removes one entry that the launcher made. The host keeps such an entry to itself and takes it away only once it is an ordinary one, which giving its file a name makes it."""
    m = e["media"][0]; at = "library/core-entries/" + e["game_id"]
    named = own(at + "/media-name", {"unit": 0, "expected_package_id": PKG.stem, "media_id": m["media_id"], "media_name": m["name"]}, "PUT"); gone = own(at, None, "DELETE"); left = [x["game_id"] for x in own("library/core-entries").get("entries", [])]
    return note(kind, label, gone.get("game_id") == e["game_id"] and e["game_id"] not in left, json.dumps({"entry": e["game_id"], "named": named.get("error", "ok"), "removed": gone})[:500])


def own_forget(games, kind="undo"):
    """Removes the entries the launcher made for the two cartridges. The call that finds one makes it if it was never there."""
    good = []
    for slug, gid in games.items():
        e = own("library/local-core-entry", {"package_id": PKG.stem, "game_id": gid}); ids.add(e.get("game_id") or gid)
        good.append(own_remove(e, "entry " + slug, kind) if e.get("media") else note(kind, "entry " + slug, False, json.dumps(e)[:500]))
    return all(good)


def own_faults(at):
    """What the kit's log says of a fault since at: the harness's list without the refusals of the test's own screen pictures, and any room that failed, which the harness leaves out."""
    lines = kit(f"tail -c +{at + 1} {LOG}", binary=True).decode(errors="replace").splitlines()
    return [x for x in faults(at) if '"/v1/display/frame"' not in x] + [x for x in lines if x.startswith("rooms:")]


def own_frames(at):
    """The launcher's own frames since at: how many it sent and how many of those the display never showed (it was busy with something else)."""
    got = [(int(a), int(b)) for a, b in re.findall(r"menu present acknowledged seq=(\d+) generation=\d+ displayed_sequence=(\d+)", kit(f"tail -c +{at + 1} {LOG}", binary=True).decode(errors="replace"))]
    runs = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(got, got[1:]) if b[0] > a[0] and b[1] > a[1]]
    return {"sent": sum(a for a, _ in runs), "not shown": sum(max(a - b, 0) for a, b in runs)}


def own_events(after=0):
    """What the launcher told the kit's own host it did, from an event number on."""
    return own(f"debug/ui-events?after={after}").get("events", [])


def own_pictures(n):
    """Takes n pictures of the screen, one after the other. While the kit hands one out it refuses the launcher's frames. None is kept, and it doesn't matter if one fails."""
    for _ in range(n):
        try: host.opener.open(API + "/api/v1/session/frame?source=display&format=png", timeout=30).read()
        except Exception: pass  # noqa: BLE001, S110


def own_start(hands, label, title, busy):
    """Finds the title with Home's search and starts it with one Enter. Returns the log offset, how many Enters it took, and the cartridge's screen, or none after a start that came to nothing (see TRIES), which is cleared away."""
    at = logsize(); seen = max([e["sequence"] for e in own_events()], default=0)
    hands("key esc", "key esc", "key tab", gap=1); hands(*["key backspace 30"] * 24); hands("type " + title.lower()); time.sleep(3); hands("key enter"); time.sleep(4); shot(label + "-shelf"); r = None
    if busy: threading.Thread(target=own_pictures, args=(3,), daemon=True).start()
    for enters in range(1, 4):  # one must do; the others are there to learn more when it doesn't
        hands("key enter"); begun = time.time()
        while (time.time() < begun + 25 or time.time() < begun + 60 and own("session").get("state") in ("launching", "stopping")) and not (r and r["model"]):
            time.sleep(1)
            try: r = gb_read(label)
            except Exception: r = None  # noqa: BLE001
        LAST[0] = time.time()
        if r and r["model"]: return at, enters, r
        if said := gb_silent(at):
            (OUT / f"{label}.log").write_text(said); note("silent core", label, None, f"after {enters} Enter; session {own_idle(60)}"); time.sleep(5); shot(label + "-silent"); hands("key esc", gap=1); return at, enters, None  # Esc takes away the launcher's word of it
        if own("session").get("state") == "active" and gb_still(label + "-still"):
            own("session/stop", {}); note("still core", label, None, f"after {enters} Enter it stayed on the Game Boy's boot screen; stopped: {own_idle(40)}"); time.sleep(5); return at, enters, None
        shot(f"{label}-no-start-{enters}"); (OUT / f"{label}-no-start-{enters}.json").write_text(json.dumps({"session": own("session"), "events": own_events(seen)}, indent=1))
    raise RuntimeError(f"{label}: no picture from the cartridge; session {own('session')}"[:600])


def own_play(hands, label, slug, gid, busy=False):
    """Starts the title with one Enter and waits for the cartridge's verdict. With busy, the screen is asked for pictures at the same moment, so that some of the launcher's frames are refused. Returns the log offset and the screen."""
    _, title, want = KCARTS[slug]; most = 0
    for go in range(1, TRIES + 1):
        at, enters, r = own_start(hands, label if go == 1 else f"{label}-try{go}", title, busy); most = max(most, enters)
        if r: break
    else: raise RuntimeError(f"{label}: {TRIES} starts came to nothing")
    note("start", label + " with one Enter", most == 1, json.dumps({"Enters": most, "launcher's frames": own_frames(at)} | ({"starts": go} if go > 1 else {})))
    r = gb_settle(label, 30); note("start", label, r["ok"] and all(r[k] == v for k, v in want.items()), json.dumps(r))
    entry = own("library/local-core-entry", {"package_id": PKG.stem, "game_id": gid}); names = [m.get("name") for m in entry.get("media", [])]
    note("start", label + " file name", names == [f"{title}.{KCARTS[slug][0]}"], json.dumps(entry)[:600])
    q = gb_read(label + "-display", "display"); note("display", label, q["ok"] and all(q[k] == v for k, v in want.items()), json.dumps({k: q[k] for k in ("size", "model", "result")}))
    return at, r


def own_pads(hands, slug):
    """The pad's buttons one by one, as the cartridge sees them. A short press of Select is the cartridge's too, and so is a long one together with another button."""
    seen, wrong = 0, []
    for name, bit in (("right", 1), ("left", 2), ("up", 4), ("down", 8), ("a", 16), ("b", 32), ("start", 128)):
        hands("down " + name); time.sleep(0.4); held = gb_read(f"{slug}-pad-{name}"); hands("up " + name); time.sleep(0.4); free = gb_read(f"{slug}-pad-off"); seen |= bit
        if (held["pads"], free["pads"], free["seen"]) != (f"{bit:02X}", "00", f"{seen:02X}"): wrong.append([name, held["pads"], free["pads"], free["seen"]])
    # A picture takes too long to look at Select while it is held alone: SEEN says it arrived.
    hands("tap select 300"); time.sleep(0.4); free = gb_read(f"{slug}-pad-select"); seen |= 64
    if (free["pads"], free["seen"]) != ("00", f"{seen:02X}"): wrong.append(["a press of Select", "", free["pads"], free["seen"]])
    hands("down a", "down select"); time.sleep(1.6); held = gb_read(f"{slug}-pad-a-select"); plays = gb_read(f"{slug}-pad-a-select-display", "display")["ok"]; hands("up select", "up a"); time.sleep(0.4); free = gb_read(f"{slug}-pad-off")
    if (held["pads"], free["pads"], plays) != ("50", "00", True): wrong.append(["A and Select, long", held["pads"], free["pads"], "game shown" if plays else "game not shown"])
    note("pads", slug, not wrong, "wrong: " + json.dumps(wrong) if wrong else "right, left, up, down, A, B, Start and Select, each alone, and A with Select for 1.6 s")


def own_select(hands, slug):
    """Select held alone for a second opens the system's setup screen over the running game, X the core's settings in it, and B goes back to the game, which then has the pad again. Guide opens it at once, and there one press of Select goes back."""
    at = logsize(); seen = max([e["sequence"] for e in own_events()], default=0)
    hands("down select"); time.sleep(1.5); hands("up select"); time.sleep(3); shot(slug + "-select"); s = gb_read(slug + "-select-raw"); over = not gb_read(slug + "-select-display", "display")["ok"]
    hands("tap x 80"); time.sleep(3); shot(slug + "-select-settings"); backs = 0
    while not gb_read(slug + "-select-back", "display")["ok"] and backs < 5: hands("tap b 80"); time.sleep(2.5); backs += 1
    hands("down a"); time.sleep(0.4); held = gb_read(slug + "-select-a"); hands("up a")
    hands("tap guide 150"); time.sleep(3); shot(slug + "-guide"); guide = not gb_read(slug + "-guide-display", "display")["ok"]; hands("tap select 150"); time.sleep(2.5); back = gb_read(slug + "-guide-back", "display"); again = back["ok"] and back["pads"] == "00"
    rooms = [e.get("detail", {}).get("view") for e in own_events(seen) if e.get("kind") == "ui.nav"]; f = own_faults(at)
    note("setup screen", slug, over and s["pads"] == "00" and "room:example.system" in rooms and not f and 0 < backs < 5 and held["pads"] == "10" and guide and again,
         json.dumps({"shown over the game": over, "pad for the game meanwhile": s["pads"], "opened": rooms, "times B": backs, "A afterwards": held["pads"], "Guide opens it": guide, "Select goes back": again, "frames the game ran meanwhile": (int(held["frames"], 16) - int(s["frames"], 16)) % 65536, "faults": f})[:900])


def own_stop(hands, label, at):
    """Select and Start held together end the game, and Home comes back."""
    hands("down select", "down start"); time.sleep(1.5); hands("up start", "up select"); s = own_idle(40); note("stop", label, s == "idle", f"Select and Start held: session {s}")
    if s != "idle": own("session/stop", {}); own_idle(40)
    LAST[0] = time.time(); f = own_faults(at); note("log", label, not f, " | ".join(f)[:900] or "no fault lines"); time.sleep(5); shot(label + "-after")


def own_before(undo):
    """What the kit has before the test, and how its session ends."""
    was = {"packages": pc("/api/v1/target/core-packages"), "cores": own("kit/local-cores"), "session": own("session"), "storage": own("library/storage"), "entries": own("library/core-entries")} | {k: v for k, v in own("library/settings").items() if k in ("libraries", "error", "body")}
    (OUT / "kit-before.json").write_text(json.dumps(was, indent=1)); bad = {k: v for k, v in was.items() if isinstance(v, dict) and "error" in v}
    if bad or "libraries" not in was: raise RuntimeError(f"state before: {json.dumps(bad or was)[:900]}")
    undo.append(("session", lambda: note("undo", "session", own_idle(5) == "idle" or (own("session/stop", {}), own_idle(60))[1] == "idle", "the kit's own host has no game"))); return was


def own_screen(undo):
    hands, games = own_setup(undo, own_before(undo)); undo.append(("entries", lambda: own_forget(games)))
    for slug in KCARTS:
        at, a = own_play(hands, slug, slug, games[slug]); guard("pads", slug, own_pads, hands, slug)
        if slug == "colour": guard("setup screen", slug, own_select, hands, slug)
        own_stop(hands, slug, at); at, b = own_play(hands, slug + "-again", slug, games[slug], busy=True)
        note("save", slug, b["saved"] == "OK" and int(b["starts"], 16) == int(a["starts"], 16) + 1, json.dumps({"first start": [a["saved"], a["starts"]], "second start": [b["saved"], b["starts"]]})); own_stop(hands, slug + "-again", at)
    hands("key esc", "key ]", "key left", "key left", "key down", "key down", "key right", gap=1); shot("own-systems"); hands("key enter"); time.sleep(4); shot("own-core-screen"); hands("key esc", "key [", gap=1.5)
    note("core screen", "Game Boy", None, "pictures own-systems and own-core-screen: it lists both folders' games")


def own_setup_done():
    """Stops a test that presses keys when the kit still shows the first-time setup: there the keys would choose cores to install, as they did on kit 461 on 24 December 2026."""
    said = kit("cat /media/fat/fogcast/state/FogCast/tenfoot.json 2>/dev/null || true"); prefs = json.loads(said) if said.strip() else {}
    rooms = [e.get("detail", {}).get("view", "") for e in own_events() if e.get("kind") == "ui.nav"]; page = rooms[-1] if rooms else ""
    if prefs.get("setup_done") is not True or "setup-" in page: raise RuntimeError(f"not started, no key pressed: the first-time setup is open (setup_done {prefs.get('setup_done')}, step {prefs.get('setup_step')}, page {page or 'unknown'})")


def gb2(test=own_screen):
    own_setup_done(); undo = []
    try: own_tidy(); test(undo)
    finally:
        # The session first (it was noted first, so it is put at the end of the list here), then the rest from the last step back.
        for label, step in undo[:1] + undo[:0:-1]:
            LAST[0] = time.time(); guard("undo", label, step)
        guard("undo", "launcher's events", lambda: (OUT / "ui-events.json").write_text(json.dumps(own_events(), indent=1)))
        guard("undo", "what stays", lambda: note("undo", "what stays", None, json.dumps({"storage": own("library/storage"), "entries": own("library/core-entries"), "cores": [c["core_id"] for c in own("kit/local-cores").get("cores", [])]})[:900]))
    time.sleep(5); s = shot("home"); note("home", "Home at the end", bool(s) and s["colours"] > 2, json.dumps(s))


# The launcher's pixel font (Press Start 2P), 8 x 8: what a machine tile's bottom line can say.
PIXEL = dict(zip(map(bytes.fromhex, ("384cc6c6c6643800 1838181818187e00 7cc60e3c78e0fe00 7e0c183c06c67c00 1c3c6cccfe0c0c00 fcc0fc0606c67c00 3c60c0fcc6c67c00 fec60c1830303000 78c4e4789e867c00 7cc6c67e060c7800 0018187e18180000 0000000000303000 "
                                     "fcc6c6c6fcc0c000 7cc6c6c6c6c67c00 fcc6c6cef8dcce00 7e18181818181800 c6e6f6decec6c600 00007cc6c6c67c00 00007ec6c67e067c 00007c067ec67e00 0000fcb6b6b6b600 00007cc6fec07c00 00007cc07c06fc00").split()), "0123456789+.PORTNogames"))


def own_line(label):
    """The bottom line of the first tile on the SYSTEMS wall, word by word. The tile's place and width depend on the safe area, so its PORT badge is looked for first. Each of the font's pixels is two by two on the screen."""
    px, w, h = read_cart.picture(OUT / f"{label}.png"); at = lambda x, y: px[3 * (y * w + x):3 * (y * w + x) + 3]  # noqa: E731
    ink = lambda x, y, ground: sum(abs(a - b) for a, b in zip(at(x, y), ground)) > 90  # noqa: E731
    char = lambda x, y, ground: PIXEL.get(bytes(sum(ink(x + 2 * i, y + 2 * j, ground) << 7 - i for i in range(8)) for j in range(8)))  # noqa: E731
    for y in range(80, h - 80):
        for x in range(240, w - 80):
            ground = at(x + 14, y + 14)  # the font leaves its last row and column free
            if at(x, y) == ground or at(x + 12, y) != ground or at(x, y) != at(x + 10, y) or "".join(char(x + 16 * i, y, ground) or " " for i in range(4)) != "PORT": continue
            words, at_x, gap = [], x - 150, 99
            while at_x < x + 64:
                c = char(at_x, y, ground)
                if c: words = [*words[:-1], words[-1] + c] if gap < 8 else [*words, c]; at_x += 16; gap = 0
                else: at_x += 1; gap += 1
            return words
    return []


def own_count():
    """How many Game Boy and Game Boy Color games the kit's own library lists, asked as the launcher asks."""
    return own("games/window?platform=gb&platform=gbc&availability=all&grouped=1&limit=1").get("total")


def own_wall(hands, label, want):
    """Goes to the first tile of the Handhelds on the SYSTEMS wall, whatever Home shows, and reads its bottom line: the count must be the library's, whole, beside the PORT badge."""
    hands("key esc", "key esc", "key tab", gap=1); hands(*["key backspace 30"] * 24); hands("key enter", "key ]", *["key left"] * 8, *["key down"] * 4, "key up", "key up", "key right", gap=0.5); n = own_count()
    right = lambda got: got in ([str(n), "PORT"], [str(n), "game" if n == 1 else "games", "PORT"])  # a tile too narrow for both leaves the word out  # noqa: E731
    for _ in range(8):  # the number comes a little after the tile
        time.sleep(2); shot(label); got = own_line(label)
        if right(got): break
    note("tile", label, right(got) and n == want, json.dumps({"the tile says": got, "in the kit's library": n, "expected": want}))


def own_tile(undo):
    """fes PR 1037: the SYSTEMS wall counts the cartridges in the kit's folders. Two more with our two, no third after one was played (the launcher makes a hidden entry for it), one less when its folder goes."""
    was = own_before(undo); start = own_count(); hands, games = own_setup(undo, was); undo.append(("entries", lambda: own_forget(games)))
    own_wall(hands, "tile-both", start + 2); hands("tap y 80"); time.sleep(3); shot("tile-info"); note("tile", "Info", None, f"picture tile-info: In your library: {start + 2} games"); hands("tap b 80"); time.sleep(1.5)
    at, _ = own_play(hands, "tile-play", "grey", games["grey"]); own_stop(hands, "tile-play", at); own_wall(hands, "tile-played", start + 2)
    now = own("library/settings"); keep = [{k: x[k] for k in ("id", "system", "root")} for x in now["libraries"] if not x["root"].endswith("/gb2-test-games/gbc")]
    r = own("library/settings", {"libraries": keep, "expected_libraries_revision": now["libraries_revision"]}, "PATCH"); note("kit", "one folder removed", "error" not in r and len(keep) == len(now["libraries"]) - 1, json.dumps(r)[:300])
    if "error" not in r: del games["colour"]  # never played, so it has no entry to remove, and the kit no longer knows it
    end = time.time() + 60
    while own_count() != start + 1 and time.time() < end: time.sleep(1)
    # Home reads its counts again when another screen closes: the machine's own, which lists what is left.
    hands("key enter"); time.sleep(4); shot("tile-core-screen"); hands("key esc"); time.sleep(2); own_wall(hands, "tile-one", start + 1); hands("key [", gap=1.5)


def gb5():
    gb2(own_tile)
