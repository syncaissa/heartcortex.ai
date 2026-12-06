# HEART Line v1 starter in x86-64 assembly (Linux, GNU as).
# Template: heart/embeddedstandard/asm-x86-64-linux/v1.2611.6
# SPDX-License-Identifier: Apache-2.0
#
# A device too small for HTTP speaks HEART Line v1: one short JSON line per
# event on its serial port (here, standard output). The HEART bridge turns the
# lines into HEART Basic. This program:
#   1. announces who it is (a "card" line),
#   2. checks its main job every PULSE seconds and sends a "pulse" line,
#   3. sends an "alert" line when the job stops, and "resolved" when it is back.
# No libc, no heap: only the write, access and nanosleep system calls.
# Build: as -o heart.o heart.s && ld -o heart heart.o
# Run:   ./heart | python3 heart_bridge.py --stdin
# Change the card line (CHANGE) and check_main_function.

        .intel_syntax noprefix
        .equ    PULSE, 30                       # seconds between pulses

        .section .rodata
card:   .ascii  "{\"t\":\"card\",\"id\":\"org.example.my-device\",\"name\":\"My Device\",\"version\":\"0.1.0\","   # CHANGE
        .ascii  "\"instance\":\"unit-1\",\"template\":\"heart/embeddedstandard/asm-x86-64-linux/v1.2611.6\",\"interval\":30}\n"
        .equ    card_len, . - card
alert:  .ascii  "{\"t\":\"alert\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\"}\n"
        .equ    alert_len, . - alert
fixed:  .ascii  "{\"t\":\"resolved\",\"code\":\"system.main-function-lost\"}\n"
        .equ    fixed_len, . - fixed
p_head: .ascii  "{\"t\":\"pulse\",\"seq\":"
        .equ    p_head_len, . - p_head
p_ok:   .ascii  ",\"status\":\"healthy\"}\n"
        .equ    p_ok_len, . - p_ok
p_bad:  .ascii  ",\"status\":\"failing\"}\n"
        .equ    p_bad_len, . - p_bad
flag:   .asciz  "fault.flag"
nap:    .quad   PULSE, 0                        # struct timespec

        .bss
digits: .skip   24

        .text
        .globl  _start

# write(1, rsi, rdx)
send:
        mov     eax, 1
        mov     edi, 1
        syscall
        ret

# CHANGE: return eax = 1 while the product does its main job, else 0.
# This demo fails while a file named fault.flag exists (access syscall).
check_main_function:
        mov     eax, 21
        lea     rdi, [rip + flag]
        xor     esi, esi
        syscall
        test    eax, eax
        setnz   al                              # file missing -> 1 (working)
        movzx   eax, al
        ret

# Sends the pulse line for sequence number rbx and state r12d (1 = healthy).
pulse:
        lea     rsi, [rip + p_head]
        mov     edx, p_head_len
        call    send
        lea     rdi, [rip + digits + 23]        # unsigned decimal, written backwards
        mov     rax, rbx
        mov     ecx, 10
1:      xor     edx, edx
        div     rcx
        add     dl, '0'
        mov     [rdi], dl
        dec     rdi
        test    rax, rax
        jnz     1b
        lea     rsi, [rdi + 1]
        lea     rdx, [rip + digits + 24]
        sub     rdx, rsi
        call    send
        lea     rsi, [rip + p_ok]
        mov     edx, p_ok_len
        test    r12d, r12d
        jnz     2f
        lea     rsi, [rip + p_bad]
        mov     edx, p_bad_len
2:      jmp     send

_start:
        lea     rsi, [rip + card]
        mov     edx, card_len
        call    send
        xor     ebx, ebx                        # rbx: sequence number
        mov     r13d, 1                         # r13d: was working last time
tick:
        inc     rbx
        call    check_main_function
        mov     r12d, eax                       # r12d: working now
        cmp     r12d, r13d
        je      3f
        lea     rsi, [rip + alert]              # it changed: stopped, or came back
        mov     edx, alert_len
        test    r12d, r12d
        jz      4f
        lea     rsi, [rip + fixed]
        mov     edx, fixed_len
4:      call    send
3:      mov     r13d, r12d
        call    pulse
        mov     eax, 35                         # nanosleep(&nap, 0)
        lea     rdi, [rip + nap]
        xor     esi, esi
        syscall
        jmp     tick
