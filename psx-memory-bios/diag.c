// A small start program of our own for the PSX core: it checks the SDRAM through the CPU and the DMA and paints the results. Our own code, nothing of the console's.
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8;
#define POST(x) (*(volatile u8*)0x1F802041=(x))
#define R32(a) (*(volatile u32*)(a))
#define GP0 R32(0x1F801810)
#define GP1 R32(0x1F801814)
#ifndef SCALE
#define SCALE 1
#endif
#ifndef PAL
#define PAL 0
#endif
#ifndef ROMTOP
#define ROMTOP 0x80000
#endif
#include "font.h"
extern u32 rnd_code(void); extern u32 line_code(void); extern u32 line_want;
extern u32 __ram_load[], __ram_start[], __ram_end[];
#define RAMCODE __attribute__((section(".ramtext"),noinline))
static inline u32 rnd(u32 s){ s^=s<<13; s^=s>>17; s^=s<<5; return s; }
// what a test leaves: number of wrong words and the first one
typedef struct { u32 n,adr,got,want; } res;
static inline void bad(res*r,u32 a,u32 g,u32 w){ if(!r->n){ r->adr=a; r->got=g; r->want=w; } r->n++; }

// ---- screen (runs from the ROM, stack in the scratchpad)
static void gwait(void){ for(u32 i=0;i<20000;i++) if(R32(0x1F801814)&0x04000000) return; }
static void chr(u32 x,u32 y,u32 c,u32 col){ const u8*g=font[(c-32)&63]; gwait(); GP0=0xA0000000; GP0=(y<<16)|x; GP0=(8<<16)|8;
 for(u32 l=0;l<8;l++){ u32 b=g[l]; for(u32 k=0;k<4;k++){ GP0=((b&0x80)?col:0)|((b&0x40)?col<<16:0); b<<=2; } } }
static u32 str(u32 x,u32 y,const char*s,u32 col){ for(;*s;s++,x+=8) chr(x,y,(u8)*s,col); return x; }
static u32 hex(u32 x,u32 y,u32 v,u32 col){ for(u32 i=0;i<8;i++,x+=8,v<<=4){ u32 d=v>>28; chr(x,y,d<10?'0'+d:'A'+d-10,col); } return x; }
#define WHITE 0x7FFF
#define GREEN 0x03E0
#define RED   0x001F
#define YELL  0x03FF
static void show(u32 y,const char*name,res*r){ u32 x=str(16,y,name,WHITE); if(!r->n) str(136,y,"OK                                  "+0,GREEN); else { (void)x; x=hex(136,y,r->n,RED); x=hex(x+8,y,r->adr,YELL); x=hex(16,y+8,r->got,YELL); hex(x+8,y+8,r->want,WHITE); } }

void trap(u32 cause,u32 epc,u32 badv,u32 ra){ POST(0xEE); u32 x=str(16,208,"TRAP ",RED); x=hex(x,208,cause,YELL); x=hex(x+8,208,epc,YELL); x=hex(x+8,208,badv,YELL); hex(16,216,ra,YELL); for(;;); }

// ---- tests that can run from either place
#define BODY_WORDS(base,n,seed) { volatile u32*p=(u32*)(base); u32 s=seed; for(u32 i=0;i<(n);i++){ s=rnd(s); p[i]=s; } s=seed; for(u32 i=0;i<(n);i++){ s=rnd(s); u32 v=p[i]; if(v!=s) bad(r,(u32)&p[i],v,s); } }
static void rom_words(res*r,u32 base,u32 n,u32 seed) BODY_WORDS(base,n,seed)
static void rom_pattern(res*r,u32 base,u32 from,u32 to){ for(u32 o=from;o<to;o+=4){ u32 w=rnd(o*0x9E3779B1u+0x5bd1e995u), v=R32(base+o); if(v!=w) bad(r,base+o,v,w); } }
RAMCODE static void t_words(res*r,u32 base,u32 n,u32 seed) BODY_WORDS(base,n,seed)
RAMCODE static void t_bytes(res*r,u32 base,u32 n,u32 seed){ volatile u8*p=(u8*)base; u32 s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); p[i]=s>>8; } s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); u8 v=p[i],w=s>>8; if(v!=w) bad(r,(u32)&p[i],v,w); }
 volatile u16*h=(u16*)base; s=seed; for(u32 i=0;i<n/2;i++){ s=rnd(s); h[i]=s>>4; } s=seed; for(u32 i=0;i<n/2;i++){ s=rnd(s); u16 v=h[i],w=s>>4; if(v!=w) bad(r,(u32)&h[i],v,w); } }
RAMCODE static void t_mix(res*r,u32 base,u32 mask,u32 n,u32 seed){ u32 s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); u32 a=base+(s&mask&~3u), b=base+((s>>7)&mask&~3u); if(a==b) continue; R32(a)=s; R32(b)=~s; u32 v=R32(a); if(v!=s) bad(r,a,v,s); v=R32(b); if(v!=~s) bad(r,b,v,~s); } }
RAMCODE static void copyw(volatile u32*d,volatile u32*s,u32 n){ while(n>=4){ u32 a=s[0],b=s[1],c=s[2],e=s[3]; d[0]=a; d[1]=b; d[2]=c; d[3]=e; d+=4; s+=4; n-=4; } while(n--) *d++=*s++; }
RAMCODE static void t_copy(res*r,u32 a,u32 b,u32 n,u32 seed){ volatile u32*p=(u32*)a,*q=(u32*)b; u32 s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); p[i]=s; } copyw(q,p,n); s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); u32 v=q[i]; if(v!=s) bad(r,(u32)&q[i],v,s); } }
RAMCODE static int dma_wait(u32 chcr){ for(u32 i=0;i<400000;i++) if(!(R32(chcr)&0x01000000)) return 0; return 1; }
RAMCODE static void t_otc(res*r,u32 a,u32 n){ R32(0x1F8010F0)=0x0F6F4B21|0x08000000; R32(0x1F8010E0)=(a+4*(n-1))&0xFFFFFF; R32(0x1F8010E4)=n; R32(0x1F8010E8)=0x11000002; if(dma_wait(0x1F8010E8)) bad(r,0x1F8010E8,1,0); volatile u32*p=(u32*)a; for(u32 i=0;i<n;i++){ u32 v=p[i], w=i?((a+4*(i-1))&0xFFFFFF):0xFFFFFF; if(v!=w) bad(r,(u32)&p[i],v,w); } }
RAMCODE static void t_gpudma(res*r,u32 a,u32 seed){ volatile u32*p=(u32*)a; u32 s=seed; for(u32 i=0;i<1024;i++){ s=rnd(s); p[i]=s; }
 R32(0x1F8010F0)=0x0F6F4B21|0x0800|0x8000000; GP1=0x04000002; GP0=0xA0000000; GP0=(256<<16)|400; GP0=(32<<16)|64;
 R32(0x1F8010A0)=a; R32(0x1F8010A4)=(64<<16)|16; R32(0x1F8010A8)=0x01000201; if(dma_wait(0x1F8010A8)){ bad(r,0x1F8010A8,1,0); return; }
 for(u32 i=0;i<100000 && !(R32(0x1F801814)&0x04000000);i++); GP0=0xC0000000; GP0=(256<<16)|400; GP0=(32<<16)|64; for(u32 i=0;i<100000 && !(R32(0x1F801814)&0x08000000);i++);
 GP1=0x04000003; volatile u32*q=(u32*)(a+0x4000); R32(0x1F8010A0)=a+0x4000; R32(0x1F8010A4)=(64<<16)|16; R32(0x1F8010A8)=0x01000200; if(dma_wait(0x1F8010A8)){ bad(r,0x1F8010A8,2,0); return; }
 s=seed; for(u32 i=0;i<1024;i++){ s=rnd(s); u32 v=q[i]; if(v!=s) bad(r,(u32)&q[i],v,s); }
 GP1=0x04000000; for(u32 i=0;i<100000 && !(R32(0x1F801814)&0x04000000);i++); }
RAMCODE static void fill(u32 base,u32 n,u32 seed){ volatile u32*p=(u32*)base; u32 s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); p[i]=s; } }
RAMCODE static void check(res*r,u32 base,u32 n,u32 seed){ volatile u32*p=(u32*)base; u32 s=seed; for(u32 i=0;i<n;i++){ s=rnd(s); u32 v=p[i]; if(v!=s) bad(r,(u32)&p[i],v,s); } }
RAMCODE static u32 fib(u32 n){ return n<2?n:fib(n-1)+fib(n-2); }

#define CLR(x) do{ (x).n=0; (x).adr=0; (x).got=0; (x).want=0; }while(0)
#define LINE(k) (28+(k)*16)
void main(void){
 POST(1); GP1=0; GP1=0x03000000; GP1=0x08000001|(PAL<<3); GP1=0x05000000; GP1=0x06C60260; GP1=PAL?0x07046C2Bu:0x07040010u;
 GP0=0xE1000400; GP0=0xE2000000; GP0=0xE3000000; GP0=0xE4000000|(511<<10)|1023; GP0=0xE5000000; GP0=0xE6000000;
 // a blue screen: the CPU runs from the ROM
 GP0=0x02600000; GP0=0; GP0=(256u<<16)|320;
 POST(2); str(16,8,"FES PSX MEMORY TEST 2",WHITE); str(200,8,PAL?"PAL":"NTSC",WHITE);
 res z,*r=&z; u32 total=0;
 for(u32 pass=0;;pass++){
  hex(240,8,pass,WHITE); u32 k=0;
  POST(3); CLR(z); rom_pattern(r,0xBFC00000,ROMTOP-0x60000/SCALE,ROMTOP); show(LINE(k),"ROM WORDS",r); total+=z.n; k++;
  POST(4); CLR(z); rom_words(r,0xA0020000,16384/SCALE,0x1234567+pass); show(LINE(k),"RAM FROM ROM",r); total+=z.n; k++;
  POST(5); CLR(z); { volatile u32*d=(u32*)((u32)__ram_start|0x20000000); for(u32*s=__ram_load;d<(u32*)((u32)__ram_end|0x20000000);) *d++=*s++; d=(u32*)((u32)__ram_start|0x20000000); for(u32*s=__ram_load;d<(u32*)((u32)__ram_end|0x20000000);d++,s++){ u32 v=*d,w=*s; if(v!=w) bad(r,(u32)d,v,w); } } show(LINE(k),"PROGRAM COPY",r); total+=z.n; k++;
  POST(6); str(16,LINE(k),"CODE IN RAM",WHITE); str(136,LINE(k),"RUNS",YELL); CLR(z); { u32 f=fib(16); if(f!=987) bad(r,0,f,987); } show(LINE(k),"CODE IN RAM",r); total+=z.n; k++;
  POST(7); CLR(z); t_words(r,0x80020000,65536/SCALE,0x2345678+pass); t_words(r,0xA0060000,16384/SCALE,0x3456789+pass); show(LINE(k),"RAM WORDS",r); total+=z.n; k++;
  POST(8); CLR(z); t_bytes(r,0x80030000,65536/SCALE,0x456789A+pass); t_mix(r,0x80040000,0x7FFFF,100000/SCALE,0x56789AB+pass); show(LINE(k),"RAM MIXED",r); total+=z.n; k++;
  POST(9); CLR(z); t_copy(r,0x80080000,0x80090100,16000/SCALE,0x6789ABC+pass); t_otc(r,0x80050000,16000/SCALE); show(LINE(k),"COPY AND OTC",r); total+=z.n; k++;
  POST(10); CLR(z); for(u32 q=0;q<16/SCALE+1;q++) t_gpudma(r,0x80040000+q*0x10000/16*4,0x789ABCD+pass+q); show(LINE(k),"GPU DMA",r); total+=z.n; k++;
  POST(11); CLR(z); u32 a; { fill(0x800C0000,2048,0x9ABCDEFu); fill(0x800C8000,2048,0x9ABCDF0u); a=rnd_code(); for(u32 q=0;q<100/SCALE+1;q++){ fill(0x800C0000,2048,0x9ABCDEFu); fill(0x800C8000,2048,0x9ABCDF0u); u32 b=rnd_code(); if(b!=a) bad(r,q,b,a); } R32(0x1F802080)=a; } show(LINE(k),"RANDOM CODE",r); if(!z.n) hex(216,LINE(k),a,WHITE); total+=z.n; k++;
  POST(13); CLR(z); for(u32 q=0;q<400/SCALE+1;q++){ u32 b=line_code(); if(b!=line_want) bad(r,q,b,line_want); } show(LINE(k),"JUMP IN LINE",r); total+=z.n; k++;
  POST(12); CLR(z); fill(0x80120000,(0xC0000/4)/SCALE,0x89ABCDFu+pass); { u32 w=0; for(u32 i=0;i<200000/SCALE;i++) w+=R32(0xBFC00000); (void)w; } check(r,0x80120000,(0xC0000/4)/SCALE,0x89ABCDFu+pass); show(LINE(k),"HOLDS",r); total+=z.n; k++;
  str(16,LINE(k),"ALL ERRORS",WHITE); hex(136,LINE(k),total,total?RED:GREEN);
  POST(0xAA);
 }
}
