"""read_cart.py <picture> [x y w h]: the text on the test cartridge's screen, read from a picture of it at any whole or broken scale
(the Game Boy picture's place in it may be given). Exit 0 when the cartridge says PASS and every line it can judge is right."""
import sys,re
from PIL import Image
from mkcart import glyph,CH
G={bytes(glyph(c)):c for c in CH}
def text(im,box=None):
    im=im.convert('L')
    if box: im=im.crop((box[0],box[1],box[0]+box[2],box[1]+box[3]))
    W,H=im.size; px=im.load(); v=[[px[int((x+.5)*W/160),int((y+.5)*H/144)] for x in range(160)] for y in range(144)]
    lo=min(map(min,v)); hi=max(map(max,v)); t=(lo+hi)/2; out=[]
    for r in range(18):
        s=''
        for c in range(20):
            g=bytes(sum((v[r*8+y][c*8+x]<t)<<(7-x) for x in range(8)) for y in range(8)) if hi-lo>40 else b'?'
            s+=G.get(g,'~')
        out.append(s.rstrip())
    return out
def judge(t):
    j='\n'.join(t); g=lambda p:(m[1] if (m:=re.search(p,j)) else None); r={}
    r['title']=t[0].strip()=='FES GAME BOY TEST'
    for k,p in {'model':r'MODEL (\w\w)','speed':r'SPEED (\w\w)','oam':r'OAM DMA +(\S+)','vram':r'VRAM DMA +(\S+)','hbl':r'HBL DMA +(\S+)','banks':r'ROM BANKS (\w{4})','reading':r'READING +(\w{4})',
                'bad':r'BAD (\w{4})','rounds':r'ROUNDS +(\w{4})','saved':r'SAVED RAM (\S+)','starts':r'STARTS +(\w{4})','pads':r'PADS (\w\w)','seen':r'SEEN (\w\w)','frames':r'FRAMES +(\w{4})','result':r'RESULT (\S+)'}.items(): r[k]=g(p)
    r['ok']=r['title'] and r['result']=='PASS' and r['bad']=='0000' and r['saved'] in('OK','NEW') and r['oam']=='OK' and '~' not in j
    return r
if __name__=='__main__':
    t=text(Image.open(sys.argv[1]),list(map(int,sys.argv[2:6])) or None); print('\n'.join(t)); r=judge(t); print(r); sys.exit(not r['ok'])
