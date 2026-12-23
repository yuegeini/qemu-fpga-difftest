.section .text.crt,"ax",@progbits
.globl _start
.option norvc
_start:
    sw x5,0(x8)
    sw x5,0(x8)
    sb x6,1(x8)
    lw x7,0(x8)
    sw x5,0(x9)
    lw x10,0(x9)
    sw x7,0(x13)
    lw x14,0(x13)
    sw x11,0(x12)
    sw x5,1(x8)
.org 0x80
trap:
    j trap
