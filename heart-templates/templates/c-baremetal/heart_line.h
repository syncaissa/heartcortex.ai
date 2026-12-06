/* HEART Line v1 for microcontrollers. Template: heart/embeddedstandard/c-baremetal/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 *
 * A device too small for HTTP sends short JSON lines on a serial port. The
 * HEART bridge (or a HEART Gateway) turns them into HEART Basic. This core is
 * portable C99: no heap, no stdio, no floating point, and a small code size (not yet measured on a target).
 * You provide two functions in a port file: put one character, and check the
 * main job. Call heart_line_start() once, then heart_line_tick() every
 * HEART_PULSE_SEC seconds. See port_linux.c (runs on a PC) and
 * port_cortex_m.c (an example for an STM32-style UART).
 */
#ifndef HEART_LINE_H
#define HEART_LINE_H

#define HEART_TEMPLATE  "heart/embeddedstandard/c-baremetal/v1.2611.6"
#define HEART_SYSTEM_ID "org.example.my-device" /* CHANGE: reverse-DNS name under a domain you own */
#define HEART_NAME      "My Device"             /* CHANGE */
#define HEART_VERSION   "0.1.0"                 /* CHANGE */
#define HEART_INSTANCE  "unit-1"                /* CHANGE: must not identify a person */
#define HEART_PULSE_SEC 30

typedef struct {
    void (*put)(char c);   /* send one character on the serial port */
    int (*check)(void);    /* 1 while the product does its main job, else 0 */
} heart_port;

void heart_line_start(const heart_port *port);
void heart_line_tick(const heart_port *port);

#endif
