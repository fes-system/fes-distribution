# A memory test in place of the PSX's BIOS

Our own start program for the PSX core on the DE25, for tests on a kit. Nothing in it is the console's.
It runs from the "ROM" with its stack in the scratchpad (inside the FPGA), checks the SDRAM through the
CPU and the DMA, and paints a line per test. `OK`, or the number of wrong words and the first one
(address, then got and wanted on the next line). The number at the top right counts the passes, one takes
a few seconds.

- A black screen: the CPU doesn't get through its first instructions, so single words of the ROM come wrong.
- A blue screen without text: the ROM's code runs, its data don't come right.
- `TRAP`: cause, address, bad address, return address.

`python3 make_bios.py pal OUT.bin` makes the 524,288 bytes and checks their SHA-256. `mk.sh` builds it from the
source (needs mipsel-linux-gnu-gcc).

| Line | What runs |
|---|---|
| ROM WORDS | 384 KB of a known pattern, word by word |
| RAM FROM ROM | words written and read by code in the ROM |
| PROGRAM COPY | the program's second half copied to RAM and compared |
| CODE IN RAM | a call into it, through the instruction cache |
| RAM WORDS / RAM MIXED | words, bytes, halfwords, runs of writes, pairs in rows far apart |
| COPY AND OTC | copy in blocks of four words, the DMA's ordering table |
| GPU DMA | blocks to the video memory and back |
| RANDOM CODE | 700 blocks of random code in a random order, from the same memory contents each time, so with the same result (8 digits on the right) |
| JUMP IN LINE | 400 jumps whose delay slot is the first word of a cache line that isn't in the cache yet, and whose target is a later word of the same line. A controller that hands the first word over too early fails here, mostly with a `TRAP` |
| HOLDS | 768 KB written, a pause, read back |
