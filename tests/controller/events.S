.section .text.crt,"ax",@progbits
.globl _start
_start:
    lui x8, 0xf0000
    addi x8, x8, 256
    c.li x9, 13
    c.li x10, 2
repeat:
    c.sw x9, 0(x8)     # Same PC, data and address on steps 5 and 8.
    c.addi x10, -1
    c.bnez x10, repeat
    c.li x9, -1
    sh x9, 2(x8)       # 0xffff, byte lanes 2 and 3.
    lb x11, 3(x8)      # 0xff in memory, 0xffffffff in x11.
    c.lw x12, 0(x8)
    sw x9, 1(x8)       # Misaligned store traps without a memory callback.
    j .

    # Initialize the scratch word on every load, including a warm FPGA.
    .org 0x100
    .word 0
