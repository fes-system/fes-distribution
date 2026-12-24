#!/usr/bin/env python3
"""Reads the lines of fes_pll_soak (fes branch claude/pll-charge-probe) and says what they mean.

    soak_words.py [--json] < what the core said on its serial line

H=<0x44 as configured, 8><switches, 8><first fault, 8>
S=<entry, 2><switches, 5><faults, 3><lock falls, 2><longest time to lock, 5><largest rate error, 2><0x44 in that setting, 4>0
"""
import json
import re
import sys

SETTINGS = ((1, 37, 38, "N64 NTSC"), (5, 144, 29, "N64 PAL"), (5, 248, 51, "N64 MPAL"), (5, 189, 22, "NES/SNES NTSC"), (3, 143, 28, "NES/SNES PAL"),
            (4, 189, 22, "Mega Drive NTSC"), (3, 83, 13, "Mega Drive PAL"), (1, 29, 15, "Neo Geo AES"), (1, 48, 25, "Neo Geo MVS"), (2, 83, 39, "PSX video PAL"),
            (5, 302, 45, "Game Boy"), (1, 58, 59, "Time Pilot"), (2, 65, 16, "PSX main"), (3, 151, 25, "GBA"), (1, 12, 20, "600 MHz"), (1, 64, 32, "3200 MHz"))
TABLE = ((2, "00011 10101 11111"), (7, "00011 10001 11010"), (10, "00010 10000 11000"), (15, "00010 01100 10010"), (23, "00001 01001 01110"),
         (43, "00000 01000 01100"), (64, "00000 00110 01001"), (85, "00000 00110 00110"), (124, "00000 00101 00101"), (160, "00000 00011 00011"), (320, "00000 00010 00010"))
PARTS = ("current written for each M", "current of M 37 kept", "current of M 302 kept")
WHAT = {0: "none", 1: "lock timed out", 2: "rate", 3: "lock fell", 4: "no clock"}


def fields(word):
    bits = f"{word >> 1 & 0x7fff:015b}"
    return f"{bits[:5]} {bits[5:10]} {bits[10:]}"


def altera(m):
    return next(row for top, row in TABLE if m <= top)


def main():
    text = sys.stdin.read()
    heads, rows = re.findall(r"H=([0-9a-f]{24})", text), {}
    for line in re.findall(r"S=([0-9a-f]{24})", text):  # the last one of each entry counts
        rows[int(line[:2], 16)] = line
    if not heads:
        sys.exit("no H= line")
    head = heads[-1]
    charge, total, fault = int(head[:8], 16), int(head[8:16], 16), int(head[16:], 16)
    first = {"entry": fault >> 24, "what": WHAT.get(fault >> 20 & 15, "?"), "periods": fault & 0xfffff}
    result = {"configured 0x44": f"{charge:08x}", "configured fields, M 37": fields(charge), "Altera's table, M 37": altera(37), "switches": total, "first fault": first if fault else None, "entries": []}
    for entry, line in sorted(rows.items()):
        n, m, c, who = SETTINGS[entry & 15]
        word = int(line[19:23], 16)
        result["entries"].append({"part": entry >> 4, "who": who, "n": n, "m": m, "c": c, "switches": int(line[2:7], 16), "faults": int(line[7:10], 16), "lock falls": int(line[10:12], 16),
                                  "longest ms to lock": round(int(line[12:17], 16) / 50e3, 3), "largest rate error, periods": int(line[17:19], 16), "fields": fields(word), "table": altera(m)})
    if "--json" in sys.argv[1:]:
        return print(json.dumps(result, indent=1))
    print(f"0x44 as Quartus configured it for M 37: {charge:08x} = {fields(charge)}; Altera's table: {altera(37)}")
    print(f"{total} switches, first fault: {first if fault else 'none'}")
    for part, name in enumerate(PARTS):
        print(f"part {part}, {name}")
        for e in result["entries"]:
            if e["part"] == part:
                print(f"  {e['who']:16s} N{e['n']} M{e['m']:<3d} C{e['c']:<2d} {e['switches']:6d} switches {e['faults']:4d} faults {e['lock falls']:3d} lock falls, lock within {e['longest ms to lock']:.3f} ms, "
                      f"rate within {e['largest rate error, periods']} periods, 0x44 {e['fields']}" + ("" if e["fields"] == e["table"] else f" (table {e['table']})"))
    return None


if __name__ == "__main__":
    main()
