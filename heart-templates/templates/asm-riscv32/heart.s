# HEART Line v1 starter in RISC-V assembly (RV32IM, GNU as).
# Template: heart/embeddedstandard/asm-riscv32/v1.2611.6
# SPDX-License-Identifier: Apache-2.0
#
# NOT TESTED in this release: no RISC-V assembler was available. The logic
# follows the tested x86-64 template line for line.
#
# Sends HEART Line v1 on a UART: a card line at start, then a pulse line each
# call to heart_tick (call it every 30 s), an alert when the main job stops,
# and a resolved line when it returns. The HEART bridge turns these into HEART Basic.
# You provide product_main_job_ok (returns 1 or 0 in a0). Never call from a safety interrupt.
# Build: riscv64-unknown-elf-as -march=rv32im -mabi=ilp32 -o heart.o heart.s

        .equ    UART_TX, 0x10013000             # CHANGE: transmit register (SiFive-style: bit 31 set = full)

        .section .rodata
card:   .asciz  "{\"t\":\"card\",\"id\":\"org.example.my-device\",\"name\":\"My Device\",\"version\":\"0.1.0\",\"instance\":\"unit-1\",\"template\":\"heart/embeddedstandard/asm-riscv32/v1.2611.6\",\"interval\":30}\n"   # CHANGE
alert:  .asciz  "{\"t\":\"alert\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\"}\n"
fixed:  .asciz  "{\"t\":\"resolved\",\"code\":\"system.main-function-lost\"}\n"
p_head: .asciz  "{\"t\":\"pulse\",\"seq\":"
p_ok:   .asciz  ",\"status\":\"healthy\"}\n"
p_bad:  .asciz  ",\"status\":\"failing\"}\n"

        .bss
        .align  2
seq:    .word   0
was_ok: .word   0
digits: .skip   12

        .text
put_char:                                       # a0 = character
        li      t0, UART_TX
1:      lw      t1, 0(t0)
        bltz    t1, 1b                          # wait while the FIFO is full
        sw      a0, 0(t0)
        ret

put_text:                                       # a0 = zero-terminated text
        addi    sp, sp, -8
        sw      ra, 4(sp)
        sw      s0, 0(sp)
        mv      s0, a0
2:      lbu     a0, 0(s0)
        beqz    a0, 3f
        call    put_char
        addi    s0, s0, 1
        j       2b
3:      lw      s0, 0(sp)
        lw      ra, 4(sp)
        addi    sp, sp, 8
        ret

put_number:                                     # a0 = unsigned value
        addi    sp, sp, -4
        sw      ra, 0(sp)
        la      t2, digits + 11
        sb      zero, 0(t2)
        li      t3, 10
4:      remu    t4, a0, t3
        divu    a0, a0, t3
        addi    t4, t4, '0'
        addi    t2, t2, -1
        sb      t4, 0(t2)
        bnez    a0, 4b
        mv      a0, t2
        call    put_text
        lw      ra, 0(sp)
        addi    sp, sp, 4
        ret

        .globl  heart_start
heart_start:
        addi    sp, sp, -4
        sw      ra, 0(sp)
        la      t0, was_ok
        li      t1, 1
        sw      t1, 0(t0)
        la      a0, card
        call    put_text
        lw      ra, 0(sp)
        addi    sp, sp, 4
        ret

        .globl  heart_tick
heart_tick:                                     # Minimum Tending, with no network
        addi    sp, sp, -8
        sw      ra, 4(sp)
        sw      s0, 0(sp)
        call    product_main_job_ok
        snez    s0, a0                          # s0 = working now
        la      t0, seq
        lw      t1, 0(t0)
        addi    t1, t1, 1
        sw      t1, 0(t0)
        la      t0, was_ok
        lw      t1, 0(t0)
        beq     t1, s0, 5f
        sw      s0, 0(t0)
        la      a0, alert
        beqz    s0, 6f
        la      a0, fixed
6:      call    put_text
5:      la      a0, p_head
        call    put_text
        la      t0, seq
        lw      a0, 0(t0)
        call    put_number
        la      a0, p_bad
        beqz    s0, 7f
        la      a0, p_ok
7:      call    put_text
        lw      s0, 0(sp)
        lw      ra, 4(sp)
        addi    sp, sp, 8
        ret
