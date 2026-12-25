# genline.py SEED N > line.S : N jumps whose delay slot is the first word of a cache line and whose target is a later word of the same line.
import random,sys
r=random.Random(int(sys.argv[1])); n=int(sys.argv[2])
print(' .set noreorder\n .set noat\n .section .ramtext,"ax"\n .globl line_code\n .align 4\nline_code:\n move $t0,$zero\n move $t1,$zero\n move $t2,$zero\n lui $a0,0x800C')
tot=[0,0,0]
for i in range(n):
    w=r.randrange(1,4)
    # three words before the jump: they move the line's request against the slower clock and behind a write, a read or a pause
    pre=[]
    for _ in range(3):
        k=r.random()
        pre.append(f' sw $t0,{r.randrange(0,1024)*4}($a0)' if k<.35 else f' lw $t8,{r.randrange(0,1024)*4}($a0)' if k<.6 else ' nop')
    print(' .align 4\n'+'\n'.join(pre)+f'\n j t{i}')
    a=r.randrange(1,30000); b=r.randrange(1,30000)
    print(f' addiu $t0,$t0,{a}'); tot[0]+=a
    for j in range(1,w): print(f' addiu $t1,$t1,{r.randrange(1,30000)}')
    print(f't{i}: addiu $t2,$t2,{b}'); tot[2]+=b
print(' sll $v0,$t1,16\n xor $v0,$v0,$t0\n sll $t2,$t2,7\n xor $v0,$v0,$t2\n jr $ra\n nop')
want=((tot[0]&0xffffffff)^((tot[2]<<7)&0xffffffff))
print(f' .globl line_want\nline_want: .word {want}')
