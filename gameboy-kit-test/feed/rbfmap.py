"""rbfmap.py FILE...: what an FPGA core file looks like in 4 KiB blocks, one line for every 64 KiB, and the bytes at each 64 KiB step. Reads only."""
import collections
import hashlib
import math
import sys

BLOCK, STEP = 4096, 65536


def entropy(b):
    """Bits a byte: 0 for a block of one value, 8 for noise."""
    return -sum(n / len(b) * math.log2(n / len(b)) for n in collections.Counter(b).values())


for path in sys.argv[1:]:
    d = open(path, "rb").read(); heads = collections.Counter(d[o:o + 4] for o in range(0, len(d), BLOCK))
    print(f"\n== {path}\n   {len(d)} bytes = 0x{len(d):x}, sha256 {hashlib.sha256(d).hexdigest()}")
    print("   first words of a block that come more than once:", ", ".join(f"{k.hex()} x{n}" for k, n in heads.most_common(8) if n > 1) or "none")
    marks = {k: chr(65 + i) for i, (k, n) in enumerate((k, n) for k, n in heads.most_common(8) if n > 1 and k != bytes(4))}
    for o in range(0, len(d), STEP):
        row = "".join(str(min(9, int(e * 1.25))) if (e := entropy(d[p:p + BLOCK])) else "." for p in range(o, min(o + STEP, len(d)), BLOCK))
        head = "".join(marks.get(d[p:p + 4], "-") for p in range(o, min(o + STEP, len(d)), BLOCK))
        print(f"   {o:07x}  {row:16}  {head:16}  before {d[max(0, o - 16):o].hex()}  from here {d[o:o + 32].hex()}")
