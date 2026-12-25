 .set noreorder
 .set noat
 .section .boot,"ax"
 .globl _start
_start:
 lui $t1,0x1F80
 li $t0,0x0013243F
 sw $t0,0x1010($t1)
 nop
 li $t0,0xB88
 sw $t0,0x1060($t1)
 nop
 li $t0,0x31125
 sw $t0,0x1020($t1)
 li $t0,0x1F000000
 sw $t0,0x1000($t1)
 li $t0,0x1F802000
 sw $t0,0x1004($t1)
 li $t0,0x3022
 sw $t0,0x100C($t1)
 li $t0,0x1F
 sb $t0,0x2041($t1)          # POST 1F
 mtc0 $zero,$12
 nop
 # cache control as the console's own start code: flush the instruction cache by its tags
 li $t0,0x804
 lui $t2,0xFFFE
 sw $t0,0x130($t2)
 li $t0,0x10000
 mtc0 $t0,$12
 nop
 nop
 move $t3,$zero
 li $t4,0x1000
1: sw $zero,0($t3)
 addiu $t3,$t3,16
 bne $t3,$t4,1b
 nop
 li $t0,0x800
 sw $t0,0x130($t2)
 nop
 move $t3,$zero
2: sw $zero,0($t3)
 addiu $t3,$t3,4
 bne $t3,$t4,2b
 nop
 mtc0 $zero,$12
 nop
 li $t0,0x1E988
 sw $t0,0x130($t2)
 li $t0,1
 sb $t0,0x2041($t1)          # POST 01
 sw $zero,0x1814($t1)        # GP1(00): reset the GPU
 li $sp,0x801FFF00
 la $t0,main
 jr $t0
 nop
