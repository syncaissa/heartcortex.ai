/* Linux port of HEART Line v1, for trying the template on a PC.
 * Template: heart/embeddedstandard/c-baremetal/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 * Build: cc -std=c99 -Wall -o heart heart_line.c port_linux.c
 * Run:   ./heart | python3 heart_bridge.py --stdin */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <unistd.h>
#include "heart_line.h"

static void put(char c) {
    putchar(c);
    if (c == '\n') fflush(stdout);
}

/* CHANGE: your product's real check. This demo fails while fault.flag exists. */
static int check(void) { return access("fault.flag", F_OK) != 0; }

int main(void) {
    const heart_port port = {put, check};
    heart_line_start(&port);
    for (;;) {
        heart_line_tick(&port);
        sleep(HEART_PULSE_SEC);
    }
}
