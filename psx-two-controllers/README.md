# The PSX core in simulation, with two SDRAM controllers side by side

`build.sh OUT [OLD.sv NEW.sv]` makes `OUT` (Verilator and g++, about two minutes). `./OUT START.bin MS pal|ntsc` runs the
whole core twice from the same 512 KB start file, each side with its own controller, and compares every memory request,
every word read, every POST code and every GPU write until the first difference. About 2 ms of the console a second.

| Controller | What it is |
|---|---|
| `sdram_62ecd64c.sv` | upstream's order of commands (PSX_MiSTer 62ecd64c), right on the kits |
| `sdram_8bba6893.sv` | the chips' row timing, first try (PSX_MiSTer#14), black on the kits |
| `sdram_1afdeaff.sv` | its correction |

Options: `biosregion=N` (where the start file lies, 3 as on the kit), `start=CLOCKS` (when the reset ends, which moves the
refreshes against the program), `watch=MS every=MS` (lists what a program that waits is using: input/output registers with
their last values, the interrupt registers and the busiest program counters), `vram=FILE` (`vram.py FILE.old OUT.png` paints it).

- The words come from the shared chip model of fes (`fes_sdram_chip.v`), which also counts broken rules of the chip. The
  model prints a line for each: `grep -v VIOLATION`. The old controller breaks many, as known.
- `used words by age` counts the instructions taken from the cache by how many clk_3x clocks ago they were written. 0 is a fault.
- `cprogram/mk.sh OUT [ROUNDS]` makes a start file from an ordinary C program (sorting, packing, CRC, a small interpreter,
  recursion), compiled at five levels. It ends with POST `aa` when every value is the one the same source gives on the PC,
  with `bd` otherwise. So it checks the core itself, not only one controller against the other. One round is 540 ms of the
  console, about five minutes.
- `psx_mister.v.xz`: the core's VHDL (fes-system/PSX_MiSTer, `rtl/`, GPL-2.0) converted with GHDL 4.1, then `fix.py`.
  Changed for the conversion only: a few constructs GHDL's synthesis can't take, and the savestate unit's clearing of the
  memories is cut short (2 K, 2 K and 16 K words).
- Two faults of GHDL 4.1's Verilog output, both put right by `fix.py`. It writes an arithmetic shift as `$signed(x) >> n`,
  which Verilog takes as a logical one: the CPU's `sra` of a negative number came out wrong, on both sides alike, until
  25 December. And blocks that depend on constants only keep their start value.
- `top.sv`: the core, the controller, the chip and a functional DDR3. No disc drive.
- A start file that isn't ours stays on the machine where it is: no copy of it, and no listing of its words, goes in here.
