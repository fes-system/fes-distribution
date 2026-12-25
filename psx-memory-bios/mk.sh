#!/bin/bash
# mk.sh OUT PAL SCALE BLOCKS : makes OUT (512 KB; ROMTOP smaller for the simulation)
cd "$(dirname "$0")"; OUT=$1; PAL=${2:-0}; SCALE=${3:-1}; BLOCKS=${4:-700}; T=$(mktemp -d)
C="mipsel-linux-gnu-gcc -EL -march=mips1 -mfp32 -msoft-float -G0 -mno-abicalls -fno-pic -ffreestanding -nostdlib -fno-builtin -O2 -mlong-calls -Wno-attributes -Wall"
python3 font.py && python3 gen.py 5 $BLOCKS > $T/ram.S && $C -c $T/ram.S -o $T/ram.o && python3 genline.py 7 400 > $T/line.S && $C -c $T/line.S -o $T/line.o && $C -c diag.S -o $T/crt0.o && $C -DPAL=$PAL -DSCALE=$SCALE -c diag.c -o $T/main.o &&
mipsel-linux-gnu-ld -EL -T diag.ld $T/crt0.o $T/main.o $T/line.o $T/ram.o -o $OUT.elf && mipsel-linux-gnu-objcopy -O binary $OUT.elf $T/x.bin && python3 - $T/x.bin $OUT <<'PY'
import sys,struct
p=open(sys.argv[1],'rb').read(); N=0x80000; F=0x20000
assert len(p)<=F, len(p)
def rnd(s):
    s&=0xffffffff; s^=(s<<13)&0xffffffff; s^=s>>17; s^=(s<<5)&0xffffffff; return s
o=bytearray(p.ljust(F,b'\0'))
for a in range(F,N,4): o+=struct.pack('<I',rnd((a*0x9E3779B1+0x5bd1e995)&0xffffffff))
open(sys.argv[2],'wb').write(o); print(len(p),'bytes of program,',len(o),'in all')
PY
rm -rf $T
