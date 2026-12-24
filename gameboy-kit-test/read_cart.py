"""read_cart.py <picture> [picture ...]: the text on the test cartridge's screen, read from a picture of it at any scale and with any border.
Exit 0 when every picture shows a cartridge that passed. Needs ffmpeg and nothing else; text() and judge() take the pixels directly."""
import re,struct,subprocess,sys
from mkcart import glyph,CH
G={bytes(glyph(c)):c for c in CH}
def lit(px,w,h,level=96):
    """The box around everything that isn't black: x, y, width, height."""
    rows=[y for y in range(h) if max(px[3*w*y:3*w*(y+1)])>level]
    if not rows: return None
    y0,y1=rows[0],rows[-1]; x0,x1=w,-1
    for y in range(y0,y1+1,max(1,(y1-y0)//32)):
        r=px[3*w*y:3*w*(y+1)]; on=[i//3 for i,v in enumerate(r) if v>level]
        if on: x0,x1=min(x0,on[0]),max(x1,on[-1])
    return x0,y0,x1-x0+1,y1-y0+1
def text(px,w,h):
    """18 rows of 20 characters from RGB pixels; '~' is a tile that is no known character. The picture is what isn't black,
    or, inside the TV frame that the launcher draws around it, the largest 10:9 box in the middle."""
    W=min(w,h*10//9); H=W*9//10; got=[read(px,w,h,b) for b in (lit(px,w,h),((w-W)//2,(h-H)//2,W,H))]
    return min(got,key=lambda t:sum(r.count('~') for r in t))
def read(px,w,h,b):
    if not b or b[2]<150 or b[3]<136: return ['~'*20]*18
    X,Y,W,H=b; v=[[sum(px[(o:=3*(w*(Y+int((y+.5)*H/144))+X+int((x+.5)*W/160))):o+3]) for x in range(160)] for y in range(144)]
    lo=min(map(min,v)); hi=max(map(max,v)); t=(lo+hi)/2
    if hi-lo<150: return ['~'*20]*18
    return [''.join(G.get(bytes(sum((v[r*8+y][c*8+x]<t)<<(7-x) for x in range(8)) for y in range(8)),'~') for c in range(20)).rstrip() for r in range(18)]
FIELDS={'model':r'MODEL (\w\w)','speed':r'SPEED (\w\w)','oam':r'OAM DMA +(\S+)','vram':r'VRAM DMA +(\S+)','hbl':r'HBL DMA +(\S+)','banks':r'ROM BANKS (\w{4})','reading':r'READING +(\w{4})',
        'bad':r'BAD (\w{4})','rounds':r'ROUNDS +(\w{4})','saved':r'SAVED RAM (\S+)','starts':r'STARTS +(\w{4})','pads':r'PADS (\w\w)','seen':r'SEEN (\w\w)','frames':r'FRAMES +(\w{4})','result':r'RESULT (\S+)'}
def judge(t):
    j='\n'.join(t); r={k:(m[1] if (m:=re.search(p,j)) else None) for k,p in FIELDS.items()}
    r['ok']=t[0].strip()=='FES GAME BOY TEST' and r['result']=='PASS' and r['bad']=='0000' and r['saved'] in('OK','NEW') and r['oam']=='OK' and r['vram'] in('OK','N/A') and r['hbl'] in('OK','N/A') and '~' not in j
    return r
def picture(path):
    """A picture file's RGB pixels and size."""
    r=subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-i',str(path),'-f','image2pipe','-c:v','ppm','-pix_fmt','rgb24','-'],stdin=subprocess.DEVNULL,capture_output=True).stdout
    m=re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s',r); return r[m.end():],int(m[1]),int(m[2])
if __name__=='__main__':
    bad=0
    for p in sys.argv[1:]:
        t=text(*picture(p)); r=judge(t); bad+=not r['ok']; print('\n'.join(t)); print(p,r)
    sys.exit(bad>0)
