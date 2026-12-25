import sys,numpy as np
from PIL import Image
a=np.frombuffer(open(sys.argv[1],'rb').read(),dtype='<u2').reshape(512,1024)
h=int(sys.argv[3]) if len(sys.argv)>3 else 256
r=((a&31)*255//31).astype('u1'); g=(((a>>5)&31)*255//31).astype('u1'); b=(((a>>10)&31)*255//31).astype('u1')
Image.fromarray(np.dstack([r,g,b])[:h,:int(sys.argv[4]) if len(sys.argv)>4 else 320]).resize((640,h*2),0).save(sys.argv[2])
