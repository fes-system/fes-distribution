import re
p='/tmp/psxcore/v/psx_mister.v'; t=open(p).read()
t,n=re.subn(r'  always @\*\n    (\S+) = ([^;]+); // \(isignal\)\n  initial\n    \1 = [^;]+;',r'  assign \1 = \2; // (isignal)',t)
print('isignal blocks turned into assigns:',n,'left:',len(re.findall(r'\(isignal\)\n  initial',t)))
open(p,'w').write(t)
# GHDL 4.1.0 writes an arithmetic shift as "$signed(x) >> n", which Verilog takes as a logical one
t=open(p).read(); t,n=re.subn(r'(\$signed\(\w+\)) >> ',r'\1 >>> ',t); print('arithmetic shifts put right:',n); open(p,'w').write(t)
