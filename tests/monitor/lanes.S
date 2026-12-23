.section .text.crt,"ax",@progbits
.globl _start
.option norvc
.word 0x88776655             # Data at the lower edge, code starts at +4.
_start:
    lui x8, 0xf0000
    lw x10, 0(x8)
    lui x8, 0xf0010
    addi x8, x8, -4          # Last word in the TCM
    sw x10, 0(x8)
    addi x9, x0, -2
    sb x9, 0(x8)
    sb x9, 1(x8)
    sb x9, 2(x8)
    sb x9, 3(x8)
    lb x11, 3(x8)
    lbu x12, 3(x8)
    sh x10, 0(x8)
    sh x9, 2(x8)
    lh x13, 2(x8)
    lhu x14, 2(x8)
    lw x15, 0(x8)
    j .
