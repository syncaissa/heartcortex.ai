@ HEART Line v1 starter in ARM Thumb-2 assembly (Cortex-M3, M4, M7, M33; GNU as).
@ Template: heart/embeddedstandard/asm-arm-cortex-m/v1.2611.6
@ SPDX-License-Identifier: Apache-2.0
@
@ NOT TESTED in this release: no ARM assembler was available. The logic
@ follows the tested x86-64 template line for line.
@
@ Sends HEART Line v1 on a UART: a card line at start, then every PULSE
@ seconds a pulse line, plus an alert when the main job stops and a resolved
@ line when it returns. The HEART bridge turns the lines into HEART Basic.
@ Call heart_start once, then heart_tick every 30 s from your main loop (or a
@ low-priority task). Never from a safety interrupt (API Standard 15).
@ You provide product_main_job_ok (returns 1 or 0 in r0). Uses udiv (not on Cortex-M0).
@ Build: arm-none-eabi-as -mcpu=cortex-m4 -mthumb -o heart.o heart.s

        .syntax unified
        .cpu    cortex-m4
        .thumb

        .equ    USART_SR, 0x40011000            @ CHANGE: your UART status register
        .equ    USART_DR, 0x40011004            @ CHANGE: your UART data register
        .equ    TXE, 0x80

        .section .rodata
card:   .asciz  "{\"t\":\"card\",\"id\":\"org.example.my-device\",\"name\":\"My Device\",\"version\":\"0.1.0\",\"instance\":\"unit-1\",\"template\":\"heart/embeddedstandard/asm-arm-cortex-m/v1.2611.6\",\"interval\":30}\n"   @ CHANGE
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
        .thumb_func
put_char:                                       @ r0 = character
        ldr     r1, =USART_SR
1:      ldr     r2, [r1]
        tst     r2, #TXE
        beq     1b
        ldr     r1, =USART_DR
        str     r0, [r1]
        bx      lr

        .thumb_func
put_text:                                       @ r0 = zero-terminated text
        push    {r4, lr}
        mov     r4, r0
2:      ldrb    r0, [r4], #1
        cbz     r0, 3f
        bl      put_char
        b       2b
3:      pop     {r4, pc}

        .thumb_func
put_number:                                     @ r0 = unsigned value
        push    {r4, r5, lr}
        ldr     r4, =digits + 11
        movs    r1, #0
        strb    r1, [r4]                        @ terminator
        movs    r5, #10
4:      udiv    r1, r0, r5
        mls     r2, r1, r5, r0                  @ r2 = r0 - r1*10
        adds    r2, #'0'
        subs    r4, #1
        strb    r2, [r4]
        mov     r0, r1
        cmp     r0, #0
        bne     4b
        mov     r0, r4
        bl      put_text
        pop     {r4, r5, pc}

        .global heart_start
        .thumb_func
heart_start:
        push    {lr}
        ldr     r1, =was_ok
        movs    r0, #1
        str     r0, [r1]
        ldr     r0, =card
        bl      put_text
        pop     {pc}

        .global heart_tick
        .thumb_func
heart_tick:                                     @ Minimum Tending, with no network
        push    {r4, lr}
        bl      product_main_job_ok             @ r0 = 1 while working
        cmp     r0, #0
        ite     ne
        movne   r4, #1
        moveq   r4, #0
        ldr     r1, =seq
        ldr     r0, [r1]
        adds    r0, #1
        str     r0, [r1]
        ldr     r1, =was_ok
        ldr     r0, [r1]
        cmp     r0, r4
        beq     5f
        str     r4, [r1]
        cmp     r4, #0
        ite     eq
        ldreq   r0, =alert
        ldrne   r0, =fixed
        bl      put_text
5:      ldr     r0, =p_head
        bl      put_text
        ldr     r1, =seq
        ldr     r0, [r1]
        bl      put_number
        cmp     r4, #0
        ite     ne
        ldrne   r0, =p_ok
        ldreq   r0, =p_bad
        bl      put_text
        pop     {r4, pc}
        .ltorg
