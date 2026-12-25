#!/usr/bin/env python3
"""make_bios.py pal|ntsc OUT: the 512 KB start program from its .b64 file: the program, zeros up to 128 KB, then a known pattern that the program checks."""
import base64, hashlib, pathlib, struct, sys
SUM = {'pal': '42ef355ce296019f9ee400a4980f27337f81d0657770f65ceb02c48fd32b94a1',
       'ntsc': 'c2cd6bd03ea1472dc3b1510bb5fc6a9b9623d4d32bf4522efc8b5a5a3b7c4d2d'}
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
