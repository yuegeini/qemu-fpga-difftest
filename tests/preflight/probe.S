.section .text.crt,"ax",@progbits
.globl _start
_start:
    c.li x5, 3
    c.li x6, 4
    mul x7, x5, x6
    addi x7, x7, 1
    .option norvc
    lui x8, 0xf0000
    sw x7, 256(x8)
    sb x5, 257(x8)
    lw x9, 256(x8)
    j .

    # Initialize the scratch word on every load, including a warm FPGA.
    .org 0x100
    .word 0
