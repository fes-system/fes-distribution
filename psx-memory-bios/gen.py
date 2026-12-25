# gen.py SEED BLOCKS > ram.S : random blocks of code in RAM, joined by jumps in a random order, far more than the 4 KB cache holds.
import random,sys
seed=int(sys.argv[1]); n=int(sys.argv[2]); r=random.Random(seed)
print(' .set noreorder\n .set noat\n .section .ramtext,"ax"\n .globl rnd_code\nrnd_code:\n addiu $sp,$sp,-8\n sw $ra,0($sp)\n lui $a0,0x800C\n lui $a1,0xA00C\n ori $a1,$a1,0x8000')
regs=['$t0','$t1','$t2','$t3','$t4','$t5','$t6','$t7']
for i,x in enumerate(regs): print(f' lui {x},{r.getrandbits(16)}\n ori {x},{x},{r.getrandbits(16)}')
order=list(range(n)); r.shuffle(order); nxt={order[i]:(order[i+1] if i+1<n else None) for i in range(n)}
print(f' j b{order[0]}\n nop')
def ins():
    k=r.random(); a,b,c=r.choice(regs),r.choice(regs),r.choice(regs)
    if k<.45: return [f' {r.choice(["addu","xor","subu","or","nor"]) if r.random()<.9 else "addu"} {a},{b},{c}']
    if k<.6: return [f' addiu {a},{b},{r.randrange(-32768,32768)}']
    if k<.68: return [f' {r.choice(["sll","srl","sra"])} {a},{b},{r.randrange(1,8)}',f' addu {a},{a},{c}']
    if k<.80: base=r.choice(['$a0','$a1']); return [f' sw {a},{r.randrange(0,2048)*4}({base})']
    if k<.84: base=r.choice(['$a0','$a1']); return [f' sb {a},{r.randrange(0,8192)}({base})']
    if k<.88: base=r.choice(['$a0','$a1']); return [f' sh {a},{r.randrange(0,4096)*2}({base})']
    base=r.choice(['$a0','$a1']); return [f' lw $t8,{r.randrange(0,2048)*4}({base})',' nop',f' addu {a},{a},$t8']
for i in range(n):
    print(f'b{i}:')
    for _ in range(r.randrange(1,14)):
        for l in ins(): print(l)
    t=nxt[i]
    if t is None: print(' j done\n nop'); continue
    d=ins()[0] if r.random()<.6 else ' nop'
    if d.startswith(' lw'): d=' nop'
    k=r.random()
    if k<.5: print(f' j b{t}\n{d}')
    elif k<.8: print(f' la $t9,b{t}\n jr $t9\n{d}')
    else: print(f' beq $zero,$zero,1f\n{d}\n nop\n1: j b{t}\n nop')
print('done:')
print(' move $v0,$t0')
for x in regs[1:]: print(f' sll $v1,$v0,5\n srl $v0,$v0,27\n or $v0,$v0,$v1\n xor $v0,$v0,{x}')
print(' lw $ra,0($sp)\n nop\n jr $ra\n addiu $sp,$sp,8')
