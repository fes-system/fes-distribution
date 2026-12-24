#!/usr/bin/env python3
"""gate_rows.py: every finding of a MiSTer port's Quartus build that the DE25 package gate would refuse, not only its first one.

    gate_rows.py CHECKOUT REPORT [SIGNOFF.toml]

CHECKOUT is the fes checkout that built it, REPORT its golden_top.tq.drc.signoff.rpt, and SIGNOFF.toml the port's own table. It only
reads. It prints each row that no reviewed basis covers, or more than one, each basis that covers another number of rows than was
reviewed, and each failed rule that no table names. The gate itself has more to say about some of those rules (resets, HDMI), so
"no table" is a hint, not a verdict.
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1]).resolve() / "sources/misteross"
sys.path.insert(0, str(root))
from boards.de25nano.mister_shell import signoff_bases  # noqa: E402
from boards.de25nano.scanout import machine_findings as mf  # noqa: E402

drc = pathlib.Path(sys.argv[2]).read_text(errors="replace")
bases = [*signoff_bases.BASES, *(mf.port_bases("mister.gameboy", pathlib.Path(sys.argv[3]).read_bytes()) if len(sys.argv) > 3 else [])]
rules = re.findall(r"^; ([A-Z]+-\d+) - ([^;]+); (Critical|High|Medium|Low|Info)\s*;\s*" + mf.COUNT + r"\s*;\s*" + mf.COUNT + r"\s*;", drc, re.M)
for rule, title, severity, violations, waived in rules:
    if not (number := mf.count(violations)):
        continue
    ours = [b for b in bases if b["rule"] == rule]
    if not ours:
        print(f"{rule} ({severity}, {title.strip()}): {number} rows, {waived} waived, no table names it")
        continue
    header, rows = mf.table(drc, rule)
    found, bad = {b["name"]: 0 for b in ours}, 0
    for row in rows:
        hits = [b for b in ours if all(re.fullmatch(p, row[c]) for c, p in b["match"].items())]
        for b in hits:
            found[b["name"]] += 1
        if len(hits) != 1:
            bad += 1
            print(f"{rule}: covered by {[b['name'] for b in hits] or 'nothing'}: " + " ; ".join(row)[:600])
    for b in ours:
        if b["count"] is not None and not b.get("minimum", b["count"]) <= found[b["name"]] <= b["count"]:
            print(f"{rule}: {b['name']} covers {found[b['name']]} rows, reviewed {b.get('minimum', b['count'])} to {b['count']}")
    print(f"{rule} ({severity}): {number} rows, {len(rows)} listed, {bad} not covered")
