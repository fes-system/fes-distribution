#!/usr/bin/env python3
"""claude: runs an Atari ST program up to its disk protection on a small 68000 model and logs what it asks of the disk."""
import sys, struct
M=bytearray(0x100000); D=[0]*8; A=[0]*8; PC=0; SR=0x0300; OSP=0x9f000; N=0
MASK={1:0xff,2:0xffff,4:0xffffffff}; 
class Stop(Exception): pass
def sx(v,s): v&=MASK[s]; return v-(1<<8*s) if v>>(8*s-1) else v
def setsr(v):
    global SR,OSP
    v&=0xa71f
    if (v^SR)&0x2000: A[7],OSP=OSP,A[7]
    SR=v
def rd(a,s):
    a&=0xffffff
    if s>1 and a&1: raise Stop("odd read %x pc %x"%(a,PC))
    if a<len(M): return int.from_bytes(M[a:a+s],"big")
    if s==4: return rd(a,2)<<16|rd(a+2,2)
    return ior(a,s)
def wr(a,v,s):
    a&=0xffffff; v&=MASK[s]
    if s>1 and a&1: raise Stop("odd write %x pc %x"%(a,PC))
    if a<len(M): M[a:a+s]=v.to_bytes(s,"big"); return
    if s==4: wr(a,v>>16,2); wr(a+2,v,2); return
    iow(a,v,s)
def f16():
    global PC
    v=rd(PC,2); PC+=2; return v
def f(s):
    if s==4: h=f16(); return h<<16|f16()
    return f16()&MASK[s]
def push(v,s): A[7]=(A[7]-s)&0xffffffff; wr(A[7],v,s)
def pop(s): v=rd(A[7],s); A[7]=(A[7]+s)&0xffffffff; return v
def idx(b):
    e=f16(); r=(A if e>>15 else D)[e>>12&7]; r=r if e&0x800 else sx(r,2); return (b+r+sx(e,1))&0xffffffff
def ea(m,r,s):
    """operand as ('d',n) ('a',n) ('m',addr) ('i',v)"""
    if m==0: return("d",r)
    if m==1: return("a",r)
    if m==2: return("m",A[r])
    if m==3: v=A[r]; A[r]=(v+(2 if r==7 and s==1 else s))&0xffffffff; return("m",v)
    if m==4: A[r]=(A[r]-(2 if r==7 and s==1 else s))&0xffffffff; return("m",A[r])
    if m==5: return("m",(A[r]+sx(f16(),2))&0xffffffff)
    if m==6: return("m",idx(A[r]))
    if r==0: return("m",sx(f16(),2)&0xffffffff)
    if r==1: return("m",f(4))
    if r==2: b=PC; return("m",(b+sx(f16(),2))&0xffffffff)
    if r==3: return("m",idx(PC))
    if r==4: return("i",f(s))
    raise Stop("bad ea")
def g(o,s): k,v=o; return (D[v]&MASK[s] if k=="d" else A[v]&MASK[s] if k=="a" else v if k=="i" else rd(v,s))
def p(o,v,s):
    k,n=o; v&=MASK[s]
    if k=="d": D[n]=D[n]&~MASK[s]&0xffffffff|v
    elif k=="a": A[n]=sx(v,s)&0xffffffff
    elif k=="m": wr(n,v,s)
    else: raise Stop("write imm")
def cc(n=None,z=None,v=None,c=None,x=None):
    global SR
    for b,q in((8,n),(4,z),(2,v),(1,c),(16,x)):
        if q is not None: SR=SR|b if q else SR&~b
def log_(v,s): cc(v>>(8*s-1)&1,v&MASK[s]==0,0,0)
def add(a,b,s,x=0,ext=False):
    r=a+b+x; q=r&MASK[s]; t=8*s-1
    cc(q>>t,(q==0) and (not ext or bool(SR&4)),(~(a^b)&(a^q))>>t&1,r>MASK[s],r>MASK[s]); return q
def sub(a,b,s,x=0,ext=False,cmp=False):
    r=a-b-x; q=r&MASK[s]; t=8*s-1
    cc(q>>t,(q==0) and (not ext or bool(SR&4)),((a^b)&(a^q))>>t&1,r<0,None if cmp else r<0); return q
def cond(c):
    C=SR&1;V=SR>>1&1;Z=SR>>2&1;n=SR>>3&1
    return [1,0,not C and not Z,C or Z,not C,C,not Z,Z,not V,V,not n,n,n==V,n!=V,not Z and n==V,Z or n!=V][c]
def exc(vec,ret):
    global PC,SR
    s=SR; setsr((SR|0x2000)&~0x8000); push(ret,4); push(s,2); h=rd(vec*4,4)
    if h==0 or vec*4 in HOOK: 
        HOOK.get(vec*4,lambda:(_ for _ in()).throw(Stop("exception %d at %x"%(vec,ret))))(); return
    PC=h
HOOK={}
SZ={0:1,1:2,2:4}
def shift(ty,left,v,n,s):
    b=8*s; m=MASK[s]; v&=m; c=0; ov=0; x=SR>>4&1
    if n==0: cc(v>>(b-1),v==0,0,x if ty==2 else 0); return v
    for _ in range(n):
        if left:
            c=v>>(b-1)&1; o=v; v=v<<1&m|(c if ty==3 else x if ty==2 else 0); ov|=(o^v)>>(b-1)&1
        else:
            c=v&1; v=v>>1|((c if ty==3 else x if ty==2 else (v>>(b-1)&1) if ty==0 else 0)<<(b-1))
        if ty==2: x=c
    cc(v>>(b-1),v==0,ov if ty==0 and left else 0,c,None if ty==3 else c); return v
def step():
    global PC,SR,N
    N+=1; at=PC; tr=SR&0x8000
    if PC in TRAP: TRAP[PC](); return
    op=f16(); ok=ex(op,at)
    if ok is False: PC=at; exc(4,at); return
    if tr: exc(9,PC)
def ex(op,at):
    global PC,SR
    h=op>>12; m=op>>3&7; r=op&7; R=op>>9&7; s=SZ.get(op>>6&3)
    if m==7 and r>4 and h not in(6,7,10,15): return False
    if h==0:
        if op&0x138==0x108:
            a=(A[r]+sx(f16(),2)); t=4 if op&0x40 else 2
            if op&0x80: 
                for i in range(t): wr(a+2*i,D[R]>>(8*(t-1-i)),1)
            else:
                v=0
                for i in range(t): v=v<<8|rd(a+2*i,1)
                p(("d",R),v,t)
            return
        if op&0x100 or R==4:
            n=D[R] if op&0x100 else f16(); q=op>>6&3
            if m==0: v=D[r]; b=n&31; z=4
            else: o=ea(m,r,1); v=g(o,1); b=n&7; z=1
            cc(z=not v>>b&1)
            if q:
                v=v^(1<<b) if q==1 else v&~(1<<b) if q==2 else v|1<<b
                if m==0: D[r]=v&0xffffffff
                else: p(o,v,1)
            return
        if s is None or R==7: return False
        i=f(s)
        if m==7 and r==4:
            if s==2 and not SR&0x2000: raise Stop("privilege")
            v=SR if s==2 else SR&0xff
            v=v|i if R==0 else v&i if R==1 else v^i
            if s==2: setsr(v)
            else: SR=SR&0xff00|v&0x1f
            return
        o=ea(m,r,s); a=g(o,s)
        if R==6: sub(a,i,s,cmp=True); return
        v=a|i if R==0 else a&i if R==1 else a^i if R==5 else sub(a,i,s) if R==2 else add(a,i,s)
        if R in(0,1,5): log_(v,s)
        p(o,v,s); return
    if h in(1,2,3):
        s={1:1,2:4,3:2}[h]; o=ea(m,r,s); v=g(o,s); M2=op>>6&7
        if M2==7 and R>1: return False
        d=ea(M2,R,s); p(d,v,s)
        if M2!=1: log_(v,s)
        return
    if h==4:
        if op==0x4afc: return False
        if op==0x4e71: return
        if op==0x4e75: PC=pop(4); return
        if op==0x4e73:
            if not SR&0x2000: raise Stop("priv")
            v=pop(2); PC=pop(4); setsr(v); return
        if op==0x4e77: v=pop(2); SR=SR&0xff00|v&0x1f; PC=pop(4); return
        if op==0x4e72: setsr(f16()); raise Stop("stop")
        if op==0x4e70: return
        if op&0xfff0==0x4e40: exc(32+(op&15),PC); return
        if op&0xfff8==0x4e50: push(A[r],4); A[r]=A[7]; A[7]=(A[7]+sx(f16(),2))&0xffffffff; return
        if op&0xfff8==0x4e58: A[7]=A[r]; A[r]=pop(4); return
        if op&0xfff0==0x4e60:
            global OSP
            if op&8: A[r]=OSP
            else: OSP=A[r]
            return
        if op&0xff80==0x4e80:
            if m<2 or m in(3,4): return False
            _,a=ea(m,r,4)
            if not op&0x40: push(PC,4)
            PC=a&0xffffff; return
        if op>>8==0x4e: return False
        if op&0x1c0==0x1c0:
            if m<2 or m in(3,4): return False
            A[R]=ea(m,r,4)[1]; return
        if op&0xff80 in(0x4880,0x4c80):
            z=4 if op&0x40 else 2
            if m==0 and not op&0x400:
                v=sx(D[r],z//2); p(("d",r),v,z); log_(v&MASK[z],z); return
            l=f16(); regs=[(D,i) for i in range(8)]+[(A,i) for i in range(8)]
            if op&0x400:
                a=A[r] if m==3 else ea(m,r,z)[1]
                for i in range(16):
                    if l>>i&1: q,n=regs[i]; q[n]=sx(rd(a,z),z)&0xffffffff; a+=z
                if m==3: A[r]=a&0xffffffff
            elif m==4:
                a=A[r]
                for i in range(16):
                    if l>>i&1: q,n=regs[15-i]; a-=z; wr(a,q[n],z)
                A[r]=a&0xffffffff
            else:
                a=ea(m,r,z)[1]
                for i in range(16):
                    if l>>i&1: q,n=regs[i]; wr(a,q[n],z); a+=z
            return
        if op&0xffc0==0x4840:
            if m==0: v=D[r]; D[r]=(v>>16|v<<16)&0xffffffff; log_(D[r],4); return
            push(ea(m,r,4)[1],4); return
        q=op>>8&15
        if s is None:
            if q==0: o=ea(m,r,2); p(o,SR,2); return
            if q==4: SR=SR&0xff00|g(ea(m,r,2),2)&0x1f; return
            if q==6:
                if not SR&0x2000: raise Stop("priv")
                setsr(g(ea(m,r,2),2)); return
            if q==10: o=ea(m,r,1); v=g(o,1); log_(v,1); p(o,v|0x80,1); return
            return False
        if q not in(0,2,4,6,10): return False
        o=ea(m,r,s); v=g(o,s)
        if q==10: log_(v,s); return
        if q==0: v=sub(0,v,s,SR>>4&1,True)
        elif q==4: v=sub(0,v,s)
        else: v=0 if q==2 else ~v&MASK[s]; log_(v,s)
        p(o,v,s); return
    if h==5:
        if s is None:
            c=op>>8&15
            if m==1:
                b=PC; d=sx(f16(),2)
                if not cond(c):
                    v=(D[r]-1)&0xffff; p(("d",r),v,2)
                    if v!=0xffff: PC=b+d
                return
            p(ea(m,r,1),0xff if cond(c) else 0,1); return
        i=R or 8
        if m==1: A[r]=(A[r]+(-i if op&0x100 else i))&0xffffffff; return
        o=ea(m,r,s); v=g(o,s); p(o,sub(v,i,s) if op&0x100 else add(v,i,s),s); return
    if h==6:
        b=PC; d=sx(op,1) if op&0xff else sx(f16(),2); c=op>>8&15
        if c==1: push(PC,4); PC=b+d
        elif c==0 or cond(c): PC=b+d
        return
    if h==7: v=sx(op,1)&0xffffffff; D[R]=v; log_(v,4); return
    if h in(10,15): PC=at; exc(h,at); return
    if h in(8,12) and op&0xc0==0xc0:
        b=g(ea(m,r,2),2)
        if h==12: v=(sx(b,2)*sx(D[R],2) if op&0x100 else b*(D[R]&0xffff))&0xffffffff; D[R]=v; log_(v,4); return
        if b==0: raise Stop("div0")
        a=sx(D[R],4) if op&0x100 else D[R]; b=sx(b,2) if op&0x100 else b
        q=abs(a)//abs(b)*(1 if (a<0)==(b<0) else -1); w=a-q*b
        if not(-32768<=q<32768 if op&0x100 else q<65536): cc(v=1,c=0); return
        D[R]=(w&0xffff)<<16|q&0xffff; log_(q&0xffff,2); return
    if h==12 and op&0x1f8 in(0x140,0x148,0x188):
        k=op&0x1f8; a,b=(D,D) if k==0x140 else (A,A) if k==0x148 else (D,A); a[R],b[r]=b[r],a[R]; return
    if h==14:
        if s is None:
            if R>3: return False
            o=ea(m,r,2); p(o,shift(R,op>>8&1,g(o,2),1,2),2); return
        n=(D[R]&63) if op&0x20 else R or 8; p(("d",r),shift(op>>3&3,op>>8&1,D[r],n,s),s); return
    if h in(9,13,11) and s is None:
        z=4 if op&0x100 else 2; v=sx(g(ea(m,r,z),z),z)&0xffffffff
        if h==11: sub(A[R],v,4,cmp=True)
        else: A[R]=(A[R]+(v if h==13 else -v))&0xffffffff
        return
    if op&0x130==0x100 and h in(9,13):
        o=("d",r) if m==0 else ea(4,r,s); b=g(o,s); q=("d",R) if m==0 else ea(4,R,s); a=g(q,s); F=add if h==13 else sub
        p(q,F(a,b,s,SR>>4&1,True),s); return
    if op&0x138==0x108 and h==11:
        b=g(ea(3,r,s),s); a=g(ea(3,R,s),s); sub(a,b,s,cmp=True); return
    if op&0x130==0x100 and h in(8,12): raise Stop("bcd %04x"%op)
    o=ea(m,r,s); v=g(o,s); d=D[R]&MASK[s]
    if h==11 and not op&0x100: sub(d,v,s,cmp=True); return
    a,b=(v,d) if op&0x100 else (d,v)
    w={8:lambda:a|b,12:lambda:a&b,11:lambda:a^b,9:lambda:sub(a,b,s),13:lambda:add(a,b,s)}[h]()
    if h in(8,11,12): log_(w,s)
    p(o if op&0x100 else ("d",R),w,s)

# ---- the machine: disk controller, DMA and a few clocks
ST=open("/tmp/exo.st","rb").read(); ODD=open("/tmp/exo-odd.bin","rb").read()
fdc={"mode":0,"cnt":0,"trk":0,"sec":1,"dat":0,"cmd":0,"st":0x80,"irq":0,"dma":0,"head":0}; PSG=0; LOG=[]
def say(*a):
    l=" ".join(str(x) for x in a)
    if not LOG or LOG[-1][0]!=l: LOG.append([l,1]); print("%9d %06x"%(N,PC),l)
    else: LOG[-1][1]+=1
def sector(t,n):
    if n<=10: return ST[(t*10+n-1)*512:][:512],0
    k=(t*2+n-11)*515; d=ODD[k+1:k+513]; return (d,8) if len(d)==512 else (None,16)
def command(c):
    fdc["irq"]=1; t=c>>4; fdc["cmd"]=c
    say("COMMAND %02x track %d sector %d data %d dma %x count %d"%(c,fdc["trk"],fdc["sec"],fdc["dat"],fdc["dma"],fdc["cnt"]))
    st=0x80
    if t==0: fdc["trk"]=fdc["head"]=0; st=0xa4
    elif t==1: fdc["head"]+=fdc["dat"]-fdc["trk"]; fdc["trk"]=fdc["dat"]; st=0xa0|(4 if fdc["head"]==0 else 0)
    elif t<8:
        fdc["head"]=max(0,fdc["head"]+(-1 if t>=6 else 1)); st=0xa0|(4 if fdc["head"]==0 else 0)
    elif t in(8,9):
        d,e=sector(fdc["head"],fdc["sec"]); st=0x80|e
        if d:
            k=fdc["cnt"]*512; d=d[:k]; a=fdc["dma"]; M[a:a+len(d)]=d; fdc["dma"]+=len(d); fdc["cnt"]-=len(d)//512
    elif t==13: st=0x80 if c&8==0 else 0x80
    else: raise Stop("command %02x"%c)
    fdc["st"]=st
def ior(a,s):
    if a==0xff8604:
        if fdc["mode"]&16: return 0xff00|fdc["cnt"]
        k=fdc["mode"]>>1&3
        if k==0: fdc["irq"]=0; say("status %02x"%fdc["st"]); return 0xff00|fdc["st"]
        return 0xff00|[0,fdc["trk"],fdc["sec"],fdc["dat"]][k]
    if a==0xff8606: return 1|(2 if fdc["cnt"] else 0)
    if a in(0xff8609,0xff860b,0xff860d): return fdc["dma"]>>{0xff8609:16,0xff860b:8,0xff860d:0}[a]&0xff
    if a==0xfffa01: return 0xdf if fdc["irq"] else 0xff
    if a==0xff8800: return PSGR.get(PSG,0xff)
    if a in(0xff8205,0xff8207,0xff8209): return N>>{0xff8205:16,0xff8207:8,0xff8209:0}[a]&0xff
    if a==0xfffc00: return 2
    say("READ %06x.%d"%(a,s)); return VAL.get(a,0xff if s==1 else 0xffff)
PSGR={14:0x25}; VAL={}
def iow(a,v,s):
    global PSG
    if a==0xff8604:
        if fdc["mode"]&16: fdc["cnt"]=v&0xff; return
        k=fdc["mode"]>>1&3
        if k==0: command(v&0xff)
        else: fdc[["","trk","sec","dat"][k]]=v&0xff
        return
    if a==0xff8606:
        if (v^fdc["mode"])&0x100: fdc["cnt"]=0
        fdc["mode"]=v; return
    if a in(0xff8609,0xff860b,0xff860d):
        b={0xff8609:16,0xff860b:8,0xff860d:0}[a]; fdc["dma"]=fdc["dma"]&~(0xff<<b)|(v&0xff)<<b; return
    if a==0xff8800: PSG=v>>8&15 if s==2 else v&15; return
    if a==0xff8802: PSGR[PSG]=v>>8 if s==2 else v; say("PSG%d=%02x"%(PSG,PSGR[PSG])); return
    VAL[a]=v; say("WRITE %06x.%d %x"%(a,s,v))
def rte():
    global PC
    v=pop(2); PC=pop(4); setsr(v)
def gemdos():
    global N
    u=OSP if not (rd(A[7],2)&0x2000) else A[7]+6; n=rd(u,2)
    if n==0x20:
        a=rd(u+2,4); say("Super(%x)"%a); fr=rd(A[7],2)
        if a==1: D[0]=0xffffffff if fr&0x2000 else 0
        elif not fr&0x2000:
            D[0]=(A[7]+6)&0xffffffff; globals()["OSP"]=OSP
            wr(A[7],fr|0x2000,2); pc=rd(A[7]+2,4); ssp=a or OSP
            # the caller goes on in supervisor mode on its own stack
            A[7]=ssp; globals()["PC"]=pc; globals()["SR"]=fr|0x2000; return
        else: wr(A[7],fr&~0x2000,2); D[0]=0
        rte(); return
    say("GEMDOS %x"%n,hex(rd(u+2,4)))
    if n in(0x3d,0x4e): a=rd(u+2,4); print("   name",bytes(M[a:a+20]).split(b"\0")[0]); raise Stop("the game goes on to load its files")
    if n==0x48: D[0]=0x80000
    elif n==0: raise Stop("exit")
    else: D[0]=0
    rte()
def bios():
    u=OSP if not (rd(A[7],2)&0x2000) else A[7]+6; n=rd(u,2)
    if n==5:
        v=rd(u+2,2); a=rd(u+4,4); D[0]=rd(v*4,4)
        if a!=0xffffffff: wr(v*4,a,4)
        say("Setexc %x %x"%(v,a))
    else: say("BIOS",n); D[0]=0
    rte()
def xbios():
    u=OSP if not (rd(A[7],2)&0x2000) else A[7]+6; n=rd(u,2); say("XBIOS",n,hex(rd(u+2,4)))
    if n==38:
        f_=rd(u+2,4); push(0xf00,4); TRAP[0xf00]=rte; globals()["PC"]=f_; return
    D[0]={2:0x78000,3:0x78000,4:0}.get(n,0); rte()
def panic(): raise Stop("unhandled exception at %06x"%rd(A[7]+2,4))
TRAP={0xe10:gemdos,0xe20:bios,0xe30:xbios,0xe40:panic}
for v in range(2,64): wr(v*4,0xe40,4)
wr(33*4,0xe10,4); wr(45*4,0xe20,4); wr(46*4,0xe30,4); wr(0x4ba,0,4); wr(0x4f2,0x3000,4)
wr(0x426,0,4); wr(0x43e,0,2); wr(0x446,0,2); wr(0x4a6,1,2)
E=open("/tmp/exo-auto.prg","rb").read(); t,d,b,sy=struct.unpack(">4I",E[2:18]); B=0x10100; M[B:B+t+d]=E[28:28+t+d]
if struct.unpack(">H",E[26:28])[0]==0:
    o=28+t+d+sy; q=struct.unpack(">I",E[o:o+4])[0]; o+=4
    if q:
        wr(B+q,rd(B+q,4)+B,4)
        while E[o]:
            q+=254 if E[o]==1 else E[o]
            if E[o]!=1: wr(B+q,rd(B+q,4)+B,4)
            o+=1
BP=0x10000; wr(BP,BP,4); wr(BP+4,0xf8000,4); wr(BP+8,B,4); wr(BP+12,t,4); wr(BP+16,B+t,4); wr(BP+20,d,4); wr(BP+24,B+t+d,4); wr(BP+28,b,4)
A[7]=0xf7ff0; wr(0xf7ff4,BP,4); PC=B
from collections import Counter
tail=[]; LIM=int(sys.argv[1]) if len(sys.argv)>1 else 3000000
try:
    while N<LIM:
        if not N&255 : wr(0x4ba,N//2000,4); wr(0x462,N//8000,4)
        tail.append(PC); tail=tail[-40:] if len(tail)>400 else tail
        step()
    print("limit; loop:",Counter("%06x"%x for x in tail).most_common(12))
except Stop as x: print("STOP",x,"n",N,"pc %06x sr %04x"%(PC,SR))
print("D"," ".join("%08x"%x for x in D)); print("A"," ".join("%08x"%x for x in A)); print("last"," ".join("%x"%x for x in tail[-16:]))
