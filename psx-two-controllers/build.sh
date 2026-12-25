#!/bin/bash
# build.sh OUT OLD.sv NEW.sv : makes ./OUT from the converted core (psx_mister.v.xz) and two SDRAM controllers. Needs verilator and g++.
# sdram_62ecd64c.sv is upstream's order of commands, sdram_8bba6893.sv the first try at the chips' row timing (black on the
# kit), sdram_1afdeaff.sv its correction.
set -e; cd "$(dirname "$0")"; OUT=${1:?name}; A=${2:-sdram_62ecd64c.sv}; B=${3:-sdram_1afdeaff.sv}
[ -f psx_mister.v ] || xz -dk psx_mister.v.xz
mkdir -p "b_$OUT"; D=""
for s in old new; do
 F=$A; [ $s = new ] && F=$B
 grep -q "function \[24:0\] place" "$F" && D="$D -DPLACE_$s=FES"
 verilator --cc --prefix V$s -O3 --x-assign fast --x-initial fast --noassert +define+SHOWM=0 -CFLAGS "-O2" -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN --top-module top --Mdir "b_$OUT/$s" top.sv models.v psx_mister.v "$F" fes_sdram_capture.v fes_sdram_chip.v > "b_$OUT/$s.log" 2>&1 || { tail -20 "b_$OUT/$s.log"; exit 1; }
 make -j4 -C "b_$OUT/$s" -f V$s.mk V${s}__ALL.a verilated.o verilated_threads.o > "b_$OUT/$s.make.log" 2>&1 || { tail -20 "b_$OUT/$s.make.log"; exit 1; }
done
VR=$(verilator --getenv VERILATOR_ROOT)
g++ -std=c++17 -O2 -pthread $D -I$VR/include -I$VR/include/vltstd -I"b_$OUT/old" -I"b_$OUT/new" both.cpp "b_$OUT/old/Vold__ALL.a" "b_$OUT/new/Vnew__ALL.a" "b_$OUT/old/verilated.o" "b_$OUT/old/verilated_threads.o" -o "$OUT"
ls -la "$OUT"; echo "$OUT: old $A, new $B$D"
