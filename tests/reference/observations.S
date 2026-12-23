/* Each instruction is an independent probe. GDB sets the starting PC. */
.section .text.crt,"ax",@progbits
.globl _start
.option norvc
_start:
    csrw mtvec, x5
    csrr x6, 0x7e0
    csrr x6, 0xbf0
    lw x6, 1(x8)
    sw x6, 1(x8)
    .word 0x02001013   /* invalid SLLI immediate for RV32I */
    ecall
    .word 0x006293b3   /* sll x7, x5, x6 */
    .word 0x4062c3b3   /* xnor x7,x5,x6 (Zbb, not in this SCR1) */
    .org 0x80
trap:
    j trap
