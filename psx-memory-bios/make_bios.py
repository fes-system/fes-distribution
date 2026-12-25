#!/usr/bin/env python3
"""make_bios.py pal|ntsc OUT: the 512 KB start program from its .b64 file: the program, zeros up to 128 KB, then a known pattern that the program checks."""
import base64, hashlib, pathlib, struct, sys
SUM = {'pal': 'f42fcbb0fa395fbe3ba568f8068f1db639f2ed491d10cd4db0b8455937d279b9',
       'ntsc': '37de043be967a65e719f7624a30cb34a4e0c292973b1ed288dae4b4c4b6e0d64'}
M = 0xffffffff
def rnd(s):
    s ^= (s << 13) & M; s ^= s >> 17; s ^= (s << 5) & M
    return s
kind, out = sys.argv[1], sys.argv[2]
prog = base64.b64decode(pathlib.Path(__file__).with_name(f'program-{kind}.b64').read_text())
data = bytearray(prog.ljust(0x20000, b'\0'))
for a in range(0x20000, 0x80000, 4):
    data += struct.pack('<I', rnd((a * 0x9E3779B1 + 0x5bd1e995) & M))
assert len(data) == 524288 and hashlib.sha256(data).hexdigest() == SUM[kind], 'not the file that was checked in simulation'
pathlib.Path(out).write_bytes(data)
print(out, len(data), SUM[kind])
