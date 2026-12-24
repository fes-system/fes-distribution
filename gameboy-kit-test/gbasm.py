"""A small Game Boy (SM83) assembler: asm(text, org, env) -> (bytes, labels). One instruction a line, 'name:' labels, 'db a,b,..', ';' comments, '@' = this address."""
import re
R8=['b','c','d','e','h','l','(hl)','a']; R16=['bc','de','hl','sp']; RP=['bc','de','hl','af']; CC=['nz','z','nc','c']
T={}
def t(op,s,k=''): T.setdefault(s,(op,k))
for i,s in {0:'nop',0x10:'stop',0x76:'halt',0xF3:'di',0xFB:'ei',7:'rlca',15:'rrca',23:'rla',31:'rra',39:'daa',47:'cpl',55:'scf',63:'ccf',0xC9:'ret',0xD9:'reti',0xE9:'jp hl',0xF9:'ld sp,hl',
            2:'ld (bc),a',10:'ld a,(bc)',0x12:'ld (de),a',0x1A:'ld a,(de)',0x22:'ld (hl+),a',0x2A:'ld a,(hl+)',0x32:'ld (hl-),a',0x3A:'ld a,(hl-)',0xE2:'ldh (c),a',0xF2:'ldh a,(c)'}.items(): t(bytes([i]),s)
for i,r in enumerate(R16): t(bytes([1+16*i]),f'ld {r},#','w'); t(bytes([9+16*i]),f'add hl,{r}'); t(bytes([3+16*i]),f'inc {r}'); t(bytes([11+16*i]),f'dec {r}')
for i,r in enumerate(RP): t(bytes([0xC1+16*i]),f'pop {r}'); t(bytes([0xC5+16*i]),f'push {r}')
for i,r in enumerate(R8): t(bytes([4+8*i]),f'inc {r}'); t(bytes([5+8*i]),f'dec {r}'); t(bytes([6+8*i]),f'ld {r},#','b')
for i,d in enumerate(R8):
    for j,s in enumerate(R8):
        if i!=6 or j!=6: t(bytes([0x40+8*i+j]),f'ld {d},{s}')
for i,o in enumerate(['add a,','adc a,','sub ','sbc a,','and ','xor ','or ','cp ']):
    for j,s in enumerate(R8): t(bytes([0x80+8*i+j]),o+s)
    t(bytes([0xC6+8*i]),o+'#','b')
for i,c in enumerate(CC): t(bytes([0x20+8*i]),f'jr {c},#','r'); t(bytes([0xC2+8*i]),f'jp {c},#','w'); t(bytes([0xC4+8*i]),f'call {c},#','w'); t(bytes([0xC0+8*i]),f'ret {c}')
t(b'\x18','jr #','r'); t(b'\xC3','jp #','w'); t(b'\xCD','call #','w'); t(b'\xE0','ldh (#),a','b'); t(b'\xF0','ldh a,(#)','b'); t(b'\xEA','ld (#),a','w'); t(b'\xFA','ld a,(#)','w'); t(b'\x08','ld (#),sp','w')
for i,o in enumerate(['rlc','rrc','rl','rr','sla','sra','swap','srl']):
    for j,s in enumerate(R8): t(bytes([0xCB,8*i+j]),f'{o} {s}')
for i,o in enumerate(['bit','res','set']):
    for n in range(8):
        for j,s in enumerate(R8): t(bytes([0xCB,0x40+0x40*i+8*n+j]),f'{o} {n},{s}')
P=[(re.compile('^'+re.escape(s).replace(r'\#','(.+)').replace('#','(.+)')+'$'),v) for s,v in T.items() if '#' in s]
P.sort(key=lambda x:-len(x[0].pattern))
def asm(text,org,env):
    lab=dict(env)
    for last in (0,1):
        out=bytearray(); defined=set()
        for no,l in enumerate(text.split('\n'),1):
            l=l.split(';')[0].strip()
            while (m:=re.match(r'^(\w+):\s*',l)): lab[m[1]]=org+len(out); l=l[m.end():]
            if not l: continue
            here=org+len(out); lab['at']=here; l=re.sub(r'\s*,\s*',',',re.sub(r'\s+',' ',l)).replace('@','at')
            ev=lambda e: eval(re.sub(r'\$([0-9a-fA-F]+)',r'0x\1',e).replace('/','//'),{},lab if last else __import__('collections').defaultdict(int,lab))
            if l.startswith('db '):
                for e in l[3:].split(','): out.append(ev(e)&255)
                continue
            if l in T and '#' not in l: out+=T[l][0]; continue
            for p,(op,k) in P:
                m=p.match(l)
                if not m: continue
                e=m[1]
                if k=='b' and re.fullmatch(r'\(.*\)',e) and not op in (b'\xE0',b'\xF0'): continue
                v=ev(e); out+=op
                if k=='b': assert -128<=v<65536 and (v<256 or v>=0xFF00),(no,l); out.append(v&255)
                elif k=='w': out+=bytes([v&255,v>>8&255])
                else:
                    d=v-(here+2); assert not last or -128<=d<128,(no,l,d); out.append(d&255)
                break
            else: raise SystemExit(f'line {no}: {l}')
    return bytes(out),lab
