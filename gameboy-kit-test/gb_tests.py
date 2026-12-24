"""gb_tests.py: the Game Boy kit jobs. net.py runs this file in its own namespace, so host, kit, note, press, must, done, pace, recorder and the rest are the harness's.

gb1: our two test cartridges (a .gb and a .gbc, started by title from the scanned library), the two acid2 pictures and a few real games, all over the network."""
import hashlib
import math

sys.path.insert(0, str(K / "cart"))
import read_cart  # noqa: E402

FAST = 109  # the pad's X, which the core uses for fast forward
FPS = 59.7275
CARTS = {"gb-test": ("gb", "FES Game Boy Test", {"model": "01", "speed": "FF", "vram": "N/A", "hbl": "N/A", "banks": "0040"}, 20),
         "gbc-test": ("gbc", "FES Game Boy Color Test", {"model": "11", "speed": "FE", "vram": "OK", "hbl": "OK", "banks": "0200"}, 45)}
ACID = {"dmg-acid2": ("gb", "dmg-acid2", "dmg-acid2-dmg.png"), "cgb-acid2": ("gbc", "cgb-acid2", "cgb-acid2.png")}


def gb_find(want):
    """Game IDs by slug from the scanned library; want is {slug: (system, title)}. Each must be there once, and Ready."""
    host.opener.open(urllib.request.Request(API + "/api/v1/library/scan", data=b"", method="POST"), timeout=45).read(); time.sleep(1)
    for _ in range(120):
        if host.req("/api/v1/library/scan").get("running") is False: break
        time.sleep(1)
    out = {}
    for slug, (system, title) in want.items():
        got = [x for x in host.req("/api/v1/games?q=" + urllib.parse.quote(title)).get("games", []) if x["system"] == system]
        hit = [x for x in got if x["title"].lower() == title.lower()] or [x for x in got if x["title"].lower().startswith(title.lower())][:1]
        note("library", slug, len(hit) == 1 and bool(hit[0].get("launchable")), json.dumps([[x["system"], x["title"], x.get("launchable"), x["id"][-12:]] for x in (hit or got)[:4]]))
        out[slug] = hit[0]["id"] if len(hit) == 1 else None
        if out[slug]: ids.add(out[slug])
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
    _, _, want, wait = CARTS[slug]; right = lambda r: r["ok"] and all(r[k] == v for k, v in want.items())  # noqa: E731
    old = manifest(); at = must(slug, gid); base = fields(); r = gb_settle(slug + "-first", wait); note("cartridge", slug, right(r), json.dumps(r))
    guard("shape", slug, aspect, slug, False); q = gb_read(slug + "-display", "display"); note("display", slug, right(q), json.dumps({k: q[k] for k in ("size", "model", "banks", "result")}))
    guard("pads", slug, gb_pads, slug); guard("fast forward", slug, gb_fast, slug)
    if slug == "gb-test": guard("settings", slug, gb_palette, slug)
    LAST[0] = time.time(); rec = recorder(slug + "-sound"); guard("pacing", slug, pace, slug, FPS); rec.stop(); guard("tones", slug, gb_tones, slug, rec.path)
    e = gb_read(slug + "-last"); now = fields(); note("cartridge", slug + " at the end", right(e) and int(e["rounds"], 16) > int(r["rounds"], 16), json.dumps(e))
    note("underflows", slug, now["underflows"] == base["underflows"] and not now["error"], json.dumps({"after the start": base, "at the end": now})); done(slug, at)
    new = manifest(); files = [[p, int(kit(f"stat -c %s '{DATA}/{p}'").strip() or 0)] for p in new if new[p] != old.get(p)]; note("save", slug + " files", None, json.dumps(files)[:900])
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
                      "host-api": "for u in session library/scan 'games?limit=3' kit/local-cores settings; do echo \"== $u\"; curl -s -m 10 http://127.0.0.1:8787/api/v1/$u | sed 's/\\(token[a-z_]*\": *\"\\)[^\"]*/\\1-/gI' | head -c 4000; echo; done", "space": f"df -h {root} /tmp"}.items():
        try: (OUT / f"kit-{name}.txt").write_text(kit(cmd, timeout=60))
        except Exception as e: note("facts", name, None, repr(e)[:150])  # noqa: BLE001
    try: gb_frame("kit-home", "display")
    except Exception as e: note("facts", "home", None, repr(e)[:150])  # noqa: BLE001


def gb1():
    guard("facts", "kit", gb_facts); games = {}
    for i, line in enumerate(x for x in (K / DIR / "games.txt").read_text().splitlines() if x.strip()):
        system, title = line.split("\t"); games[f"game{i + 1}-{re.sub('[^a-z0-9]+', '-', title.lower()).strip('-')[:24]}"] = (system, title)
    found = gb_find({s: v[:2] for s, v in CARTS.items()} | {s: v[:2] for s, v in ACID.items()} | games)
    for slug in CARTS:
        if found[slug]: guard("cartridge", slug, gb_cart, slug, found[slug])
    for slug, (_, _, ref) in ACID.items():
        if found[slug]: guard("picture", slug, gb_acid, slug, found[slug], ref)
    for slug in games:
        if found[slug]: guard("game", slug, gb_game, slug, found[slug])
    time.sleep(5); s = shot("home"); note("home", "Home after the last Stop", bool(s) and s["colours"] > 2, json.dumps(s))
