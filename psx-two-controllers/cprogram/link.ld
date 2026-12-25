OUTPUT_ARCH(mips) ENTRY(_start)
SECTIONS { . = 0xBFC00000; .boot : { *(.boot) } .text : { main.o(.text* .rodata*) } . = ALIGN(16);
 __ram_load = .; .ramtext 0x80100000 : AT(__ram_load) { __ram_start = .; *(.ramtext*) p*.o(.text* .rodata* .data*) . = ALIGN(16); __ram_end = .; }
 /DISCARD/ : { *(.reginfo) *(.MIPS.abiflags) *(.comment) *(.gnu.attributes) *(.pdr) *(.mdebug*) *(.note*) *(.eh_frame) *(.bss) } }
