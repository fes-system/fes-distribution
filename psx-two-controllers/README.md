# The PSX core in simulation, with two SDRAM controllers side by side

`build.sh` makes `both` (Verilator and g++, about two minutes). `./both START.bin MS pal|ntsc [vram=FILE]` runs the
whole core twice from the same 512 KB start file, once with `sdram_old.sv` (PSX_MiSTer 62ecd64c) and once with
`sdram_new.sv` (8bba6893), and compares every memory request, every word read, every POST code and every GPU write,
until the first difference. About 2 ms of the console a second. `vram.py FILE.old OUT.png` paints the video memory.

- `psx_mister.v.xz`: the core's VHDL (fes-system/PSX_MiSTer, `rtl/`, GPL-2.0) converted with GHDL 4.1, then `fix.py`.
  Changed for the conversion only: a few constructs GHDL's synthesis can't take, and the savestate unit's clearing of the
  memories is cut short (2 K, 2 K and 16 K words).
- `top.sv`: the core, the controller, a functional SDRAM and a functional DDR3. No disc drive.
- A start file that isn't ours stays on the machine where it is: no copy of it, and no listing of its words, goes in here.
