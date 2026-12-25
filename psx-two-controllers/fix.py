import re
p='/tmp/psxcore/v/psx_mister.v'; t=open(p).read()
t,n=re.subn(r'  always @\*\n    (\S+) = ([^;]+); // \(isignal\)\n  initial\n    \1 = [^;]+;',r'  assign \1 = \2; // (isignal)',t)
print('isignal blocks turned into assigns:',n,'left:',len(re.findall(r'\(isignal\)\n  initial',t)))
open(p,'w').write(t)
