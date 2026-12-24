"""mkcart.py <out dir> [banks banks]: our own Game Boy test cartridges for the kit, GBTEST.gb (1 MB, 32 KB saved RAM) and GBTEST.gbc (8 MB, 128 KB saved RAM,
double CPU speed). Both read every ROM bank over and over and compare it with a table, check OAM, general and H-blank DMA and the RAM the last
start saved, play 440 Hz left and 659 Hz right, and show it all as text. read_cart.py reads a picture of the screen. No code from anywhere else."""
import sys,random,pathlib
from gbasm import asm
FONT=dict(zip('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ',[bytes.fromhex(x) for x in '''3E5149453E 00427F4000 4261514946 2141454B31 1814127F10 2745454539 3C4A494930 0171090503 3649494936 064949291E
7E1111117E 7F49494936 3E41414122 7F4141221C 7F49494941 7F09090901 3E4149497A 7F0808087F 00417F4100 2040413F01 7F08142241 7F40404040 7F020C027F 7F0408107F 3E4141413E
7F09090906 3E4151215E 7F09192946 4649494931 01017F0101 3F4040403F 1F2040201F 3F4038403F 6314081463 0708700807 6151494543'''.split()]))
FONT.update({' ':bytes(5),'.':bytes([0,0x60,0x60,0,0]),':':bytes([0,0x36,0x36,0,0]),'-':bytes([8]*5),'/':bytes([0x20,0x10,8,4,2]),'?':bytes([2,1,0x51,9,6])})
CH=''.join(FONT)               # tile n is CH[n], so a hex digit is its own tile
def glyph(c): return bytes(sum(((FONT[c][x]>>y)&1)<<(6-x) for x in range(5)) for y in range(8))
ROWS={0:'FES GAME BOY TEST',1:'MODEL ?? SPEED ?? V1',3:'OAM DMA  ...',4:'VRAM DMA ...',5:'HBL DMA  ...',7:'ROM BANKS ????',8:'READING   ????',9:'BAD ???? FIRST ????',
      10:'ROUNDS    ????',12:'SAVED RAM ...',13:'STARTS    ????',15:'PADS ?? SEEN ??',16:'FRAMES    ????',17:'RESULT RUNNING'}
SH=0xC100                      # the screen, copied to the tile map a third a frame
def at(r,c): return SH+r*32+c
def sig(d,a=0):
    for v in d: a=(a+v)&255; a=(a<<1|a>>7)&255
    return a
CODE='''
 di
 ld sp,$dff0
 ldh ($90),a            ; the model: 01 Game Boy, 11 Game Boy Color
 call lcdoff
 xor a
 ld ($4000),a
 ld ($3000),a
 ld a,$0a
 ld (0),a               ; cartridge RAM on
 ld hl,$c000            ; clear the work RAM the program uses
 ld bc,$1000
clr: xor a
 ld (hl+),a
 dec bc
 ld a,b
 or c
 jr nz,clr
 ld hl,$ff91
 ld b,$60
clh: xor a
 ld (hl+),a
 dec b
 jr nz,clh
 ld a,DS
 or a
 jr z,slow
 ld a,1
 ldh ($4d),a
 stop
 nop
slow:
 ; the font, both bit planes
 ld hl,FONTAT
 ld de,$8000
 ld bc,NCH*8
f1: ld a,(hl+)
 ld (de),a
 inc de
 ld (de),a
 inc de
 dec bc
 ld a,b
 or c
 jr nz,f1
 ld hl,TEXT             ; the text into the shadow screen
 ld de,SH
 ld bc,$240
t1: ld a,(hl+)
 ld (de),a
 inc de
 dec bc
 ld a,b
 or c
 jr nz,t1
 ld a,CGB
 or a
 jr z,map0
 ld a,1                 ; attributes: palette 0, bank 0
 ldh ($4f),a
 xor a
 call fillmap
 xor a
 ldh ($4f),a
map0: ld a,SPACE
 call fillmap
 ld a,$e4
 ldh ($47),a
 ld a,$80
 ldh ($68),a
 ld a,$ff               ; Game Boy Color palette 0: white, two greys, black
 ldh ($69),a
 ld a,$7f
 ldh ($69),a
 ld a,$b5
 ldh ($69),a
 ld a,$56
 ldh ($69),a
 ld a,$4a
 ldh ($69),a
 ld a,$29
 ldh ($69),a
 xor a
 ldh ($69),a
 ldh ($69),a
 xor a
 ldh ($42),a
 ldh ($43),a
 ldh ($4a),a
 ldh a,($90)
 ld hl,P_MODEL
 call hex2
 ldh a,($4d)
 ld hl,P_SPEED
 call hex2
 ; OAM DMA from ROM, by a routine in high RAM
 ld hl,oamcode
 ld de,$ff80
 ld b,oamend-oamcode
o1: ld a,(hl+)
 ld (de),a
 inc e
 dec b
 jr nz,o1
 ld a,$21
 call $ff80
 ld hl,$fe00
 ld de,$2100
 ld bc,$a0
 call compare
 ld hl,P_OAM
 call verdict
 ld hl,$fe00            ; no sprites
 ld b,$a0
o2: xor a
 ld (hl+),a
 dec b
 jr nz,o2
 ld a,CGB
 or a
 jp z,nocgb
 ; general DMA, 2 KB of ROM to the second video RAM bank
 ld a,1
 ldh ($4f),a
 ld hl,$2200
 ld de,$8800
 call dmaregs
 ld a,$7f
 ldh ($55),a
 ld hl,$8800
 ld de,$2200
 ld bc,$800
 call compare
 ld hl,P_VRAM
 call verdict
 ; H-blank DMA, 1 KB with the LCD on, waiting for it in HALT as games do
 ld hl,$2a00
 ld de,$9000
 call dmaregs
 ld a,$91
 ldh ($40),a
h0: ldh a,($44)
 cp 4
 jr nz,h0
 ld a,$bf
 ldh ($55),a
 ld a,$08               ; wake at each H-blank
 ldh ($41),a
 ld a,2
 ldh ($ff),a
h1: ldh a,($41)          ; a CPU that enters HALT in H-blank and wakes in the next one gets no DMA, so leave H-blank first
 and 3
 jr z,h1
 xor a
 ldh ($0f),a
 halt
 nop
 ldh a,($55)
 cp $ff
 jr nz,h1
 xor a
 ldh ($41),a
 ldh ($ff),a
 call lcdoff
 ld hl,$9000
 ld de,$2a00
 ld bc,$400
 call compare
 ld hl,P_HBL
 call verdict
 xor a
 ldh ($4f),a
 jr saved
nocgb: ld hl,P_VRAM
 call none
 ld hl,P_HBL
 call none
 ; the RAM the last start left: 'FESG', the count and its complement, then a pattern of address, bank and count
saved: xor a
 ld ($4000),a
 ld hl,$a000
 ld a,(hl+)
 cp $46
 jr nz,new
 ld a,(hl+)
 cp $45
 jr nz,new
 ld a,(hl+)
 cp $53
 jr nz,new
 ld a,(hl+)
 cp $47
 jr nz,new
 ld a,(hl+)
 ld c,a
 ld a,(hl+)
 ld b,a
 ld a,(hl+)
 cpl
 cp c
 jr nz,new
 ld a,(hl+)
 cpl
 cp b
 jr nz,new
 push bc
 ld a,c
 ld de,rd
 call sweep             ; Z: every byte right
 ld hl,P_SAVE
 call verdict
 pop bc
 jr store
new: ld hl,P_SAVE
 ld de,s_new
 call str3
 ld bc,0
store: inc bc
 push bc
 ld a,c
 ld de,wr
 call sweep
 pop bc
 xor a
 ld ($4000),a
 ld hl,$a000
 ld a,$46
 ld (hl+),a
 ld a,$45
 ld (hl+),a
 ld a,$53
 ld (hl+),a
 ld a,$47
 ld (hl+),a
 ld a,c
 ld (hl+),a
 ld a,b
 ld (hl+),a
 ld a,c
 cpl
 ld (hl+),a
 ld a,b
 cpl
 ld (hl+),a
 ld hl,P_STARTS
 ld a,b
 call hex2
 ld a,c
 call hex2
 ld hl,P_BANKS
 ld a,NB/256
 call hex2
 ld a,NB%256
 call hex2
 ld hl,P_ROUNDS
 xor a
 call hex2
 xor a
 call hex2
 call showbad
 ; sound: 440 Hz on the left, 659 Hz on the right
 ld a,$80
 ldh ($26),a
 ld a,$33
 ldh ($24),a
 ld a,$12
 ldh ($25),a
 xor a
 ldh ($10),a
 ld a,$80
 ldh ($11),a
 ldh ($12),a
 ldh ($16),a
 ldh ($17),a
 ld a,$d6
 ldh ($13),a
 ld a,$86
 ldh ($14),a
 ld a,$39
 ldh ($18),a
 ld a,$87
 ldh ($19),a
 xor a
 ldh ($0f),a
 ld a,1
 ldh ($ff),a
 ld a,$91
 ldh ($40),a
 ei
 ; read the whole ROM for ever: bank number in BC
round: ld bc,0
bank: ld a,c
 ld ($2000),a
 ld a,b
 ld ($3000),a
 ld hl,P_READ
 ld a,b
 call hex2
 ld a,c
 call hex2
 ld hl,$4000
 ld d,$80
 ld a,b
 or c
 jr nz,b1
 ld hl,$2000            ; bank 0: its upper half, which holds no program
 ld d,$40
b1: xor a
b2:
'''+' add a,(hl)\n rlca\n inc l\n'*32+'''
 jp nz,b2
 inc h
 ld e,a
 ld a,h
 cp d
 ld a,e
 jp nz,b2
 ld e,a
 ld a,1                 ; the table is in bank 0: any bank will do
 ld hl,SIGS
 add hl,bc
 ld a,(hl)
 cp e
 jr z,bok
 ld hl,$c006            ; count it, and keep the first
 inc (hl)
 jr nz,nc1
 inc hl
 inc (hl)
nc1: ld a,($c00a)
 or a
 jr nz,had
 inc a
 ld ($c00a),a
 ld a,c
 ld ($c008),a
 ld a,b
 ld ($c009),a
had: ld a,1
 ld ($c00b),a
 call showbad
bok: inc bc
 ld a,b
 cp NB/256
 jp nz,bank
 ld a,c
 cp NB%256
 jp nz,bank
 ld hl,$c004            ; a round is done
 inc (hl)
 jr nz,nr
 inc hl
 inc (hl)
nr: ld hl,P_ROUNDS
 ld a,($c005)
 call hex2
 ld a,($c004)
 call hex2
 ld a,($c00b)
 or a
 ld de,s_pass
 jr z,rs
 ld de,s_fail
rs: ld hl,P_RESULT
 ld b,7
r1: ld a,(de)
 inc de
 ld (hl+),a
 dec b
 jr nz,r1
 jp round

showbad: push bc
 ld hl,P_BAD
 ld a,($c007)
 call hex2
 ld a,($c006)
 call hex2
 ld hl,P_FIRST
 ld a,($c009)
 call hex2
 ld a,($c008)
 call hex2
 pop bc
 ret
; hex2: A as two digits at HL
hex2: push af
 swap a
 and 15
 ld (hl+),a
 pop af
 and 15
 ld (hl+),a
 ret
; compare BC bytes at HL and DE: Z when equal
compare: ld a,(de)
 cp (hl)
 ret nz
 inc hl
 inc de
 dec bc
 ld a,b
 or c
 jr nz,compare
 ret
; verdict: OK when Z, else BAD and the result fails
verdict: ld de,s_ok
 jr z,str3
 ld a,1
 ld ($c00b),a
 ld de,s_bad
 jr str3
none: ld de,s_none
str3: ld b,3
v1: ld a,(de)
 inc de
 ld (hl+),a
 dec b
 jr nz,v1
 ret
; sweep: call DE for every page of the cartridge RAM with HL its start and B the first byte's value; A = the count
sweep: ld ($c010),a
 ld c,0
sw1: ld a,c
 ld ($4000),a
 ld hl,$a000
 ld a,c
 or a
 jr nz,sw2
 ld l,8                 ; bank 0 starts with the header
sw2: ld a,h             ; value = count + 53*bank + 3*page + low address
 add a,a
 add a,h
 ld b,a
 ld a,($c010)
 add a,b
 add a,l
 ld b,a
 push de
 call jpde
 pop de
 ret nz
 ld a,h
 cp $c0
 jr nz,sw2
 ld a,($c010)
 add a,53
 ld ($c010),a
 inc c
 ld a,c
 cp RB
 jr nz,sw1
 xor a
 ret
jpde: push de
 ret
wr: ld a,b
 ld (hl),a
 inc b
 inc l
 jr nz,wr
 inc h
 xor a
 ret
rd: ld a,(hl)
 cp b
 ret nz
 inc b
 inc l
 jr nz,rd
 inc h
 xor a
 ret
dmaregs: ld a,h
 ldh ($51),a
 ld a,l
 ldh ($52),a
 ld a,d
 ldh ($53),a
 ld a,e
 ldh ($54),a
 ret
lcdoff: ldh a,($40)
 bit 7,a
 ret z
w1: ldh a,($44)
 cp 145
 jr nz,w1
 xor a
 ldh ($40),a
 ret
fillmap: ld d,a
 ld hl,$9800
 ld bc,$400
m1: ld a,d
 ld (hl+),a
 dec bc
 ld a,b
 or c
 jr nz,m1
 ret
oamcode: ldh ($46),a
 ld a,$28
 dec a
 jr nz,@-1
 ret
oamend:
; V-blank: count it, read the pad, show the next third of the screen
vbl: push af
 push bc
 push de
 push hl
 ld a,($c002)           ; which third
 ld hl,thirds
 add a,l
 ld l,a
 ld a,(hl+)
 ld e,a
 ld a,(hl+)
 ld d,a
 ld h,d
 ld l,e
 ld a,d
 add a,$98-SH/256
 ld d,a
 ld b,6
c1:
'''+' ld a,(hl+)\n ld (de),a\n inc e\n'*20+'''
 ld a,l
 add a,12
 ld l,a
 jr nc,c2
 inc h
c2: ld a,e
 add a,12
 ld e,a
 jr nc,c3
 inc d
c3: dec b
 jp nz,c1
 ld a,($c002)
 add a,2
 cp 6
 jr nz,c4
 xor a
c4: ld ($c002),a
 ld hl,$c000
 inc (hl)
 jr nz,c5
 inc hl
 inc (hl)
c5: ld hl,P_FRAMES
 ld a,($c001)
 call hex2
 ld a,($c000)
 call hex2
 ld a,$20               ; directions
 ldh ($00),a
 ldh a,($00)
 ldh a,($00)
 cpl
 and 15
 ld b,a
 ld a,$10               ; buttons
 ldh ($00),a
 ldh a,($00)
 ldh a,($00)
 ldh a,($00)
 ldh a,($00)
 cpl
 and 15
 swap a
 or b
 ld b,a
 ld a,$30
 ldh ($00),a
 ld hl,P_PADS
 ld a,b
 call hex2
 ld a,($c003)
 or b
 ld ($c003),a
 ld hl,P_SEEN
 call hex2
 pop hl
 pop de
 pop bc
 pop af
 reti
'''
def tiles(s): return [CH.index(c) for c in s]
def make(cgb,banks,rambanks,code5,name):
    rnd=random.Random(20251224+cgb); rom=bytearray(rnd.randbytes(banks*16384)); rom[0:0x2000]=bytes(0x2000)
    text=bytearray(CH.index(' ') for _ in range(0x240))
    for r,s in ROWS.items(): text[r*32:r*32+len(s)]=bytes(tiles(s))
    font=b''.join(glyph(c) for c in CH)
    env=dict(DS=cgb,CGB=cgb,NB=banks,RB=rambanks,SH=SH,NCH=len(CH),SPACE=CH.index(' '),FONTAT=0x1000,TEXT=0x1300,SIGS=0x1600,
        P_MODEL=at(1,6),P_SPEED=at(1,15),P_OAM=at(3,9),P_VRAM=at(4,9),P_HBL=at(5,9),P_BANKS=at(7,10),P_READ=at(8,10),P_BAD=at(9,4),P_FIRST=at(9,15),P_ROUNDS=at(10,10),
        P_SAVE=at(12,10),P_STARTS=at(13,10),P_PADS=at(15,5),P_SEEN=at(15,13),P_FRAMES=at(16,10),P_RESULT=at(17,7))
    data='thirds: db '+','.join(f'{(SH+192*i)&255},{(SH+192*i)>>8}' for i in range(3))+'\n'
    data=' nop\n'+data
    for n,s in dict(s_ok='OK ',s_bad='BAD',s_none='N/A',s_new='NEW',s_pass='PASS   ',s_fail='FAIL   ').items(): data+=f'{n}: db '+','.join(map(str,tiles(s)))+'\n'
    # the thirds table must not cross a page
    b,l=asm(CODE+data,0x150,env); assert (l['thirds']&255)<250,hex(l['thirds']); assert 0x150+len(b)<0x1000,len(b)
    rom[0x40:0x43]=bytes([0xC3,l['vbl']&255,l['vbl']>>8]); rom[0x48]=0xD9; rom[0x150:0x150+len(b)]=b
    rom[0x1000:0x1000+len(font)]=font; rom[0x1300:0x1540]=text
    assert 0x1600+banks<=0x2000
    logo=bytes.fromhex('CEED6666CC0D000B03730083000C000D0008111F8889000EDCCC6EE6DDDDD999BBBB67636E0EECCCDDDC999FBBB9333E')
    rom[0x100:0x104]=b'\x00\xc3\x50\x01'; rom[0x104:0x134]=logo; rom[0x134:0x143]=name.encode().ljust(15,b'\0'); rom[0x143]=0xC0 if cgb else 0
    rom[0x147]=0x1B; rom[0x148]=banks.bit_length()-2; rom[0x149]=code5; rom[0x14A]=1; rom[0x14B]=0
    for n in range(banks): rom[0x1600+n]=sig(rom[0x2000:0x4000] if n==0 else rom[n*16384:(n+1)*16384])
    x=0
    for i in range(0x134,0x14D): x=(x-rom[i]-1)&255
    rom[0x14D]=x; s=(sum(rom)-rom[0x14E]-rom[0x14F])&0xFFFF; rom[0x14E]=s>>8; rom[0x14F]=s&255
    return bytes(rom),len(b)
if __name__=='__main__':
    o=pathlib.Path(sys.argv[1]); o.mkdir(parents=True,exist_ok=True)
    n=[int(x) for x in sys.argv[2:4]] or [64,512]     # ROM banks of the two, fewer for a simulation
    for f,a in {'GBTEST.gb':(0,n[0],4,3,'FES GB TEST'),'GBTEST.gbc':(1,n[1],16,4,'FES GBC TEST')}.items():
        r,n=make(*a); (o/f).write_bytes(r); print(f,len(r),'code',n)
