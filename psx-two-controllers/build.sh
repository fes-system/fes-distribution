#!/bin/bash
# build.sh : makes ./both from the converted core (psx_mister.v.xz) and the two controllers. Needs verilator and g++.
cd "$(dirname "$0")"; [ -f psx_mister.v ] || xz -dk psx_mister.v.xz
for s in old new; do
 verilator --cc --prefix V$s -O3 --x-assign fast --x-initial fast --noassert -CFLAGS "-O2" -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN --top-module top --Mdir $s top.sv models.v psx_mister.v sdram_$s.sv fes_sdram_capture.v > $s.log 2>&1 || { tail -20 $s.log; exit 1; }
 make -j4 -C $s -f V$s.mk V${s}__ALL.a verilated.o verilated_threads.o > $s.make.log 2>&1 || { tail -20 $s.make.log; exit 1; }
done
VR=$(verilator --getenv VERILATOR_ROOT); g++ -std=c++17 -O2 -pthread -I$VR/include -I$VR/include/vltstd -Iold -Inew both.cpp old/Vold__ALL.a new/Vnew__ALL.a old/verilated.o old/verilated_threads.o -o both && ls -la both
