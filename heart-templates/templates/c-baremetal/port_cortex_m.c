/* Example port for an ARM Cortex-M microcontroller with an STM32-style USART.
 * Template: heart/embeddedstandard/c-baremetal/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 * NOT TESTED in this template release: adapt the register addresses, clock set-up
 * and timer to your chip and HAL. Link with heart_line.c.
 *
 * Keep the HEART out of the safety chain: call heart_line_tick() from the main
 * loop or a low-priority task, never from a safety interrupt (API Standard 15). */
#include <stdint.h>
#include "heart_line.h"

#define USART_SR (*(volatile uint32_t *)0x40011000u) /* CHANGE: status register of your UART */
#define USART_DR (*(volatile uint32_t *)0x40011004u) /* CHANGE: data register */
#define TXE      (1u << 7)

extern volatile uint32_t seconds_since_boot;        /* CHANGE: incremented by your 1 Hz timer interrupt */
extern int product_main_job_ok(void);               /* CHANGE: your product's real check */

static void put(char c) {
    while (!(USART_SR & TXE)) {}
    USART_DR = (uint32_t)c;
}

static int check(void) { return product_main_job_ok(); }

void heart_task(void) {                             /* call from your main loop */
    static const heart_port port = {put, check};
    static uint32_t next;
    static int started;
    if (!started) { heart_line_start(&port); started = 1; next = seconds_since_boot; }
    if ((int32_t)(seconds_since_boot - next) >= 0) { heart_line_tick(&port); next += HEART_PULSE_SEC; }
}
