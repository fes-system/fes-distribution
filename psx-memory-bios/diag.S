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
 li $t0,0x1F
 sb $t0,0x2041($t1)          # POST 1F
 li $t0,0x00400000           # exceptions stay in the ROM
 mtc0 $t0,$12
 nop
 # flush the instruction cache by its tags, as the console's start does
 li $t0,0x804
 lui $t2,0xFFFE
 sw $t0,0x130($t2)
 li $t0,0x00410000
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
 li $t0,0x00400000
 mtc0 $t0,$12
 nop
 li $t0,0x1E988
 sw $t0,0x130($t2)
 li $sp,0x1F8003F0           # the stack is in the scratchpad, which is inside the FPGA: no SDRAM but for the ROM's own words
 la $t0,main
 jr $t0
 nop
 .org 0x180
 # any exception: the registers go to the screen, then stop
 li $sp,0x1F8003F0
 mfc0 $a0,$13
 mfc0 $a1,$14
 mfc0 $a2,$8
 move $a3,$ra
 la $t0,trap
 jr $t0
 nop
