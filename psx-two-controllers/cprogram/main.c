// Copies the compiled programs into RAM, runs each copy, and gives every value to the debug port (1F802080).
typedef unsigned int u32; typedef unsigned char u8;
#define POST(x) (*(volatile u8*)0x1F802041=(x))
#define R32(a) (*(volatile u32*)(a))
#define SAY(x) (R32(0x1F802080)=(x))
#define RAMCODE __attribute__((section(".ramtext"),noinline))
#include "want.h"
extern u32 __ram_load[], __ram_start[], __ram_end[];
struct work; u32 run_0(struct work*,u32),run_1(struct work*,u32),run_2(struct work*,u32),run_3(struct work*,u32),run_s(struct work*,u32);
static u32 (*const fn[5])(struct work*,u32) __attribute__((section(".ramtext.t"))) ={run_0,run_1,run_2,run_3,run_s};
RAMCODE static void ram_main(void){ u32 bad=0; POST(0x40);
 for(u32 i=0;i<ROUNDS;i++) for(u32 k=0;k<5;k++){ POST(0x50+k); u32 v=fn[k]((struct work*)(0x80060000+k*0x4400+i*0x1000),0x1234567u+i*0x9E3779B9u); SAY(v); if(v!=want[i]) bad++; }
 SAY(0xBAD00000|bad); POST(bad?0xBD:0xAA); for(;;); } // AA: every value is the PC's, BD: at least one is not
void main(void){ POST(3); u32*s=__ram_load; for(u32*d=__ram_start;d<__ram_end;) *d++=*s++; ram_main(); }
