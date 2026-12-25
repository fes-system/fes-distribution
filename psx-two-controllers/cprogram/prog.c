// Ordinary C, compiled several times at different levels; every copy must give the value the PC gives.
typedef unsigned int u32; typedef unsigned short u16; typedef unsigned char u8; typedef int s32;
#ifndef FN
#define FN(x) x
#endif
#ifndef SEC
#define SEC
#endif
#define F SEC __attribute__((noinline)) static
struct work { u32 crc[256]; s32 a[96]; u8 text[512]; u8 pack[768]; u8 back[512]; s32 m[3][8][8]; u16 heap[128]; u8 maze[24][32]; };
F u32 rnd(u32*s){ u32 x=*s; x^=x<<13; x^=x>>17; x^=x<<5; return *s=x; }
F void crc_make(struct work*w){ for(u32 i=0;i<256;i++){ u32 c=i; for(int k=0;k<8;k++) c=(c&1)?0xEDB88320u^(c>>1):c>>1; w->crc[i]=c; } }
F u32 crc_of(struct work*w,const u8*p,u32 n){ u32 c=~0u; while(n--) c=w->crc[(c^*p++)&255]^(c>>8); return ~c; }
F void sort_quick(s32*a,int lo,int hi){ while(lo<hi){ s32 p=a[(lo+hi)>>1]; int i=lo,j=hi; while(i<=j){ while(a[i]<p) i++; while(a[j]>p) j--; if(i<=j){ s32 t=a[i]; a[i]=a[j]; a[j]=t; i++; j--; } } if(j-lo<hi-i){ sort_quick(a,lo,j); lo=i; } else { sort_quick(a,i,hi); hi=j; } } }
F int num(u8*o,s32 v,int base){ u8 b[34]; int n=0,k=0; u32 u=v<0?0u-(u32)v:(u32)v; if(v<0) o[k++]='-'; do { u32 d=u%(u32)base; b[n++]=d<10?'0'+d:'a'+d-10; u/=(u32)base; } while(u); while(n) o[k++]=b[--n]; return k; }
F int text_make(struct work*w,u32*s){ static const char*const word[8] SEC2 ={"shell","disc","card","memory","pad","sound","play","station"}; int k=0; while(k<470){ u32 r=rnd(s); switch(r&7){ case 0: k+=num(w->text+k,(s32)r>>9,10); break; case 1: k+=num(w->text+k,(s32)(r>>5),16); break; case 2: w->text[k++]='\n'; break; case 3: w->text[k++]=','; break; default: { const char*p=word[(r>>3)&7]; while(*p) w->text[k++]=*p++; } } w->text[k++]=' '; } while(k<512) w->text[k++]='.'; return k; }
F int lz_pack(const u8*in,int n,u8*o){ int k=0,i=0; while(i<n){ int best=0,at=0; for(int j=i>255?i-255:0;j<i;j++){ int l=0; while(l<18&&i+l<n&&in[j+l]==in[i+l]) l++; if(l>best){ best=l; at=i-j; } } if(best>=4){ o[k++]=0x80|(best-3); o[k++]=at; i+=best; } else { o[k++]=in[i++]&0x7f; } } return k; }
F int lz_open(const u8*in,int n,u8*o){ int k=0; for(int i=0;i<n;){ u8 c=in[i++]; if(c&0x80){ int l=(c&0x7f)+3,d=in[i++]; while(l--){ o[k]=o[k-d]; k++; } } else o[k++]=c; } return k; }
F void mat(struct work*w,u32*s){ for(int i=0;i<8;i++) for(int j=0;j<8;j++){ w->m[0][i][j]=(s32)rnd(s)>>20; w->m[1][i][j]=(s32)rnd(s)>>20; } for(int i=0;i<8;i++) for(int j=0;j<8;j++){ s32 t=0; for(int k=0;k<8;k++) t+=w->m[0][i][k]*w->m[1][k][j]; w->m[2][i][j]=t; } }
F void heap_sort(u16*h,int n){ for(int i=n/2-1;i>=0;i--){ int p=i; for(;;){ int c=2*p+1; if(c>=n) break; if(c+1<n&&h[c+1]>h[c]) c++; if(h[p]>=h[c]) break; u16 t=h[p]; h[p]=h[c]; h[c]=t; p=c; } } for(int e=n-1;e>0;e--){ u16 t=h[0]; h[0]=h[e]; h[e]=t; int p=0; for(;;){ int c=2*p+1; if(c>=e) break; if(c+1<e&&h[c+1]>h[c]) c++; if(h[p]>=h[c]) break; t=h[p]; h[p]=h[c]; h[c]=t; p=c; } } }
F u32 isqrt(u32 v){ u32 r=0,b=1u<<30; while(b>v) b>>=2; while(b){ if(v>=r+b){ v-=r+b; r=(r>>1)+b; } else r>>=1; b>>=2; } return r; }
F int walk(struct work*w,int y,int x,int d){ if(y<0||x<0||y>=24||x>=32||w->maze[y][x]) return 0; w->maze[y][x]=1+(d&63); if(d>300) return 1; int n=1; switch((y*7+x*3+d)&3){ case 0: n+=walk(w,y+1,x,d+1); n+=walk(w,y,x+1,d+1); break; case 1: n+=walk(w,y,x-1,d+1); n+=walk(w,y+1,x,d+1); break; case 2: n+=walk(w,y-1,x,d+1); n+=walk(w,y,x-1,d+1); break; default: n+=walk(w,y,x+1,d+1); n+=walk(w,y-1,x,d+1); } return n; }
F u32 vm(u32*s,struct work*w){ // a small interpreter: a jump table, as many game programs have
 u32 r[4]={rnd(s),rnd(s),rnd(s),rnd(s)}; for(int pc=0,n=0;n<600;n++){ u8 op=w->text[pc]; pc=(pc+1)&511; u32*d=&r[op>>1&3],*e=&r[op>>3&3]; switch(op&15){ case 0:*d+=*e; break; case 1:*d-=*e; break; case 2:*d^=*e; break; case 3:*d|=1u<<(*e&31); break; case 4:*d=*d<<3|*d>>29; break; case 5:*d*=5; break; case 6: if(*e&1) pc=(pc+7)&511; break; case 7:*d=~*e; break; case 8:*d=(*d>>1)+*e; break; case 9: if((s32)*d<0)*d=0u-*d; break; case 10:*d=w->crc[*e&255]; break; case 11:*d&=*e|0xff; break; case 12:*d+=pc; break; case 13:*d=(*d&0xffff)*(*e&0xffff); break; case 14:*d=isqrt(*e); break; default:*d^=*d>>7; } } return r[0]^r[1]*3^r[2]*5^r[3]*7; }
SEC u32 FN(run)(struct work*w,u32 seed){ u32 s=seed,h=0; crc_make(w);
 int n=text_make(w,&s); h=h*31+crc_of(w,w->text,n);
 int k=lz_pack(w->text,512,w->pack); h=h*31+crc_of(w,w->pack,k); k=lz_open(w->pack,k,w->back); h=h*31+crc_of(w,w->back,k)+k; for(int i=0;i<512;i++) if(w->back[i]!=w->text[i]) h^=0x55555555u+i;
 for(int i=0;i<96;i++) w->a[i]=(s32)rnd(&s); sort_quick(w->a,0,95); for(int i=1;i<96;i++) if(w->a[i-1]>w->a[i]) h^=0xAAAA0000u+i; h=h*31+crc_of(w,(u8*)w->a,sizeof w->a);
 mat(w,&s); h=h*31+crc_of(w,(u8*)w->m[2],sizeof w->m[2]);
 for(int i=0;i<128;i++) w->heap[i]=rnd(&s)>>16; heap_sort(w->heap,128); h=h*31+crc_of(w,(u8*)w->heap,sizeof w->heap);
 for(int y=0;y<24;y++) for(int x=0;x<32;x++) w->maze[y][x]=(rnd(&s)&7)==0; h=h*31+walk(w,12,16,1); h=h*31+crc_of(w,&w->maze[0][0],sizeof w->maze);
 for(int i=0;i<20;i++) h=h*31+isqrt(rnd(&s)); h=h*31+vm(&s,w); return h; }
