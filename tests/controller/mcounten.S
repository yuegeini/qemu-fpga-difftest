.section .text.crt,"ax",@progbits
.globl _start
.option norvc
_start:
    csrr x6, 0x7e0
    j .
