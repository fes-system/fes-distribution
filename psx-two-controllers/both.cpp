// both START.bin MAXMS pal|ntsc [biosregion=N] [start=CLOCKS] [watch=MS every=MS] [vram=FILE] : the PSX core twice, each with its own SDRAM controller, from the same start file.
// biosregion: where the start file lies, 3 on the kit. start: clk_1x clocks before the reset ends, which moves the refreshes against the program.
// Prints the POST codes, the GPU's control writes and the first memory write or read word that differs.
#include "Vold.h"
#include "Vold___024root.h"
#include "Vnew.h"
#include "Vnew___024root.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <deque>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <chrono>
struct Ev { uint64_t clk; uint32_t adr, data; uint8_t kind, be; }; // kind 0 write, 1 single read, 2 line, 3 dma read, 4 answer to a read, 5 POST, 6 GP1, 7 GP0
struct Queue { std::mutex m; std::condition_variable c; std::deque<std::vector<Ev>> q; bool done=false;
 void put(std::vector<Ev>&&v){ std::unique_lock<std::mutex> l(m); c.wait(l,[&]{return q.size()<64;}); q.push_back(std::move(v)); c.notify_all(); }
 bool get(std::vector<Ev>&v){ std::unique_lock<std::mutex> l(m); c.wait(l,[&]{return !q.empty()||done;}); if(q.empty()) return false; v=std::move(q.front()); q.pop_front(); c.notify_all(); return true; }
 void end(){ std::unique_lock<std::mutex> l(m); done=true; c.notify_all(); } };
static std::vector<uint32_t> bios; static double maxms; static bool pal; static const char* out=""; static int bregion=3, start=100; static double watch=0, every=20;
// where the controller puts word W (address bits 24..1) in the chip: {bank,row,column}
#define UP(w) ((((w)>>22)&3)<<23|(((w)>>9)&0x1fff)<<10|((w)&0x1ff))
#define FES(w) ((((w)>>9)&3)<<23|(((w)>>11)&0x1fff)<<10|((w)&0x1ff))
#ifndef PLACE_old
#define PLACE_old UP
#endif
#ifndef PLACE_new
#define PLACE_new UP
#endif
static uint32_t place_old(uint32_t w){ return PLACE_old(w); } static uint32_t place_new(uint32_t w){ return PLACE_new(w); }
#define P(x) r->top__DOT__psx__DOT__ipsx_top__DOT__##x
template<class T> static void run(T*t,Queue&q,const char*name,uint32_t(*at)(uint32_t)){ auto r=t->rootp; double vh=3.82, vnext=3.82; uint64_t n1=0; std::vector<Ev> v; v.reserve(4096); uint32_t reg=pal?2:0;
 bool look=watch>0 && !strcmp(name,"old"); double nextdump=watch; t->watch=look; t->dump=0; t->init=1; t->reset_in=1; t->isPal=pal; t->region=reg; t->biosregion=bregion; t->dl_active=0; t->dl_wr=0; t->eval();
 for(size_t i=0;i<bios.size();i++){ uint32_t a=(0x800000|(bregion<<19)|(i*4))>>1; r->top__DOT__mon__DOT__mem[at(a)]=bios[i]&0xffff; r->top__DOT__mon__DOT__mem[at(a+1)]=bios[i]>>16; }
 uint64_t maxt=(uint64_t)(maxms*1e6/2.4605); auto t0=std::chrono::steady_clock::now(); uint32_t lastadr=0; int lastkind=-1;
 for(uint64_t tick=0;tick<maxt;tick++){ int k=tick%12;
  t->clk3x=(k%4)<2; t->clkcap=((k+1)%4)<2; t->clk2x=(k%6)<3; t->clk1x=k<6; if(tick>=vnext){ t->clkvid=!t->clkvid; vnext+=vh; }
  t->eval();
  if(k==0){ n1++;
   if(r->top__DOT__ena){ int c=r->top__DOT__rnw?(r->top__DOT__dma?3:r->top__DOT__cache?2:1):0; lastadr=r->top__DOT__adr; lastkind=c; v.push_back({n1,lastadr,c?0:r->top__DOT__din,(uint8_t)c,(uint8_t)(c?0:r->top__DOT__be)}); }
   static thread_local bool pend=false; // the word is on the port in the clock of the answer
   if(r->top__DOT__rack) v.push_back({n1,lastadr,r->top__DOT__dout32,4,0});
   if(P(bus_exp2_write)&&P(bus_exp2_addr)==0x41) v.push_back({n1,0x41,(uint32_t)P(bus_exp2_datawrite),5,0});
   if(P(bus_gpu_write)) v.push_back({n1,0,(uint32_t)P(bus_gpu_datawrite),(uint8_t)(((P(bus_gpu_addr)>>2)&1)?6:7),0});
   (void)pend;(void)lastkind;
   if(v.size()>=4000){ q.put(std::move(v)); v=std::vector<Ev>(); v.reserve(4096); }
   if((n1%8000000)==0){ printf("  %s: %.0f ms of the console, %d s, picture %dx%d, refreshes %d, broken chip rules %d\n",name,tick*2.4605e-6,(int)std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count(),(int)t->DisplayWidth,(int)t->DisplayHeight,(int)r->top__DOT__nref,(int)r->top__DOT__bad); fflush(stdout); }
  }
  if(k==1){ if(look){ t->dump=0; double ms=tick*2.4605e-6; if(ms>=nextdump){ nextdump+=every; t->dump=1; printf("%.1f ms of the console, input/output of the %s side since the last list\n",ms,name); fflush(stdout); } } if(n1==20) t->init=0; if(n1==(uint64_t)start) t->reset_in=0; } }
 q.put(std::move(v)); q.end();
 if(*out){ std::string f=std::string(out)+"."+name; FILE*o=fopen(f.c_str(),"wb"); for(uint32_t a=0;a<1024*512/4;a++){ uint64_t x=r->top__DOT__ddr[a]; fwrite(&x,8,1,o);} fclose(o); } }
struct Side { Queue q; std::vector<Ev> buf; size_t i=0; std::deque<Ev> hist; bool next(Ev&e){ while(i>=buf.size()){ i=0; buf.clear(); if(!q.get(buf)) return false; } e=buf[i++]; hist.push_back(e); if(hist.size()>40) hist.pop_front(); return true; } };
static const char* K[]={"write","read","line","dma","answer","POST","GP1","GP0"};
static void line(const char*n,const Ev&e){ printf("  %s clk %lu (%.3f ms) %s %07x %08x be %x\n",n,e.clk,e.clk*12*2.4605e-6,K[e.kind],e.adr,e.data,e.be); }
int main(int argc,char**argv){ FILE*f=fopen(argv[1],"rb"); uint32_t w; while(fread(&w,4,1,f)==1) bios.push_back(w); fclose(f); maxms=atof(argv[2]); pal=!strcmp(argv[3],"pal"); for(int i=4;i<argc;i++) { if(!strncmp(argv[i],"vram=",5)) out=argv[i]+5; if(!strncmp(argv[i],"biosregion=",11)) bregion=atoi(argv[i]+11); if(!strncmp(argv[i],"start=",6)) start=atoi(argv[i]+6); if(!strncmp(argv[i],"watch=",6)) watch=atof(argv[i]+6); if(!strncmp(argv[i],"every=",6)) every=atof(argv[i]+6); }
 Side a,b; auto*vo=new Vold; auto*vn=new Vnew; std::thread ta([&]{run(vo,a.q,"old",place_old);}), tb([&]{run(vn,b.q,"new",place_new);});
 uint64_t same=0, posts=0; bool differ=false; Ev x,y; int gp=0;
 while(!differ){ bool p=a.next(x), q=b.next(y); if(!p||!q){ printf("end of one side: old %d new %d after %lu equal events\n",p,q,same); break; }
  if(x.kind!=y.kind||x.adr!=y.adr||x.data!=y.data||x.be!=y.be){ differ=true; printf("FIRST DIFFERENCE after %lu equal events\n",same); for(auto&e:a.hist) line("old",e); puts("  --"); for(auto&e:b.hist) line("new",e); fflush(stdout); break; }
  same++; if(x.kind==5){ printf("POST %02x old %.3f ms new %.3f ms (%lu events equal)\n",x.data,x.clk*12*2.4605e-6,y.clk*12*2.4605e-6,same); fflush(stdout); posts++; } if(x.kind==6&&gp++<200){ printf("GP1 %08x at %.3f ms\n",x.data,x.clk*12*2.4605e-6); fflush(stdout); } }
 // afterwards each side for itself: only POST codes and GP1
 auto rest=[&](Side&s,const char*n){ Ev e; int c=0; while(s.next(e)) if(e.kind==5||(e.kind==6&&c++<400)){ printf("%s: %s %08x at %.3f ms\n",n,K[e.kind],e.data,e.clk*12*2.4605e-6); fflush(stdout); } };
 std::thread ra([&]{rest(a,"old");}), rb([&]{rest(b,"new");}); ta.join(); tb.join(); ra.join(); rb.join(); fflush(stdout); vo->final(); vn->final(); puts("done"); return 0; }
