#!/bin/bash
# mk.sh OUT [ROUNDS] : an ordinary C program, compiled at five levels (0 1 2 3 s), as a start file for the simulation.
# The values it must give come from the same source run on this PC. Needs gcc and mipsel-linux-gnu-gcc.
set -e; OUT=$(realpath -m "${1:?name}"); R=${2:-2}; cd "$(dirname "$0")"; T=$(mktemp -d)
gcc -O2 -w host.c -o $T/host; $T/host $R > $T/want.h; cat $T/want.h
C="mipsel-linux-gnu-gcc -EL -march=mips1 -mfp32 -msoft-float -G0 -mno-abicalls -fno-pic -ffreestanding -nostdlib -fno-builtin -mlong-calls -w"
$C -c crt0.S -o $T/crt0.o; $C -O2 -I$T -DROUNDS=$R -c main.c -o $T/main.o
for o in 0 1 2 3 s; do $C -O$o -DSEC2= "-DFN(x)=x##_$o" -c prog.c -o $T/p$o.o; done
cp link.ld $T/; (cd $T; mipsel-linux-gnu-ld -EL -T link.ld crt0.o main.o p0.o p1.o p2.o p3.o ps.o -o c.elf; mipsel-linux-gnu-objcopy -O binary c.elf c.bin; truncate -s 131072 c.bin; mv c.bin "$OUT")
rm -rf $T; ls -la "$OUT"
