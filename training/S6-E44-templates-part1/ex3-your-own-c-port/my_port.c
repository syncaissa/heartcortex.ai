/* Your own port for the bare-metal C template (heart_line.c), for trying it on a PC.
 * SPDX-License-Identifier: Apache-2.0
 *
 * The template's core needs exactly two functions from you:
 *   put(c)   send one character on the serial line (here: standard output)
 *   check()  1 while the product does its main job, else 0
 * This check borrows the Arduino template's idea: a sensor that reads exactly 0 or 1023,
 * the two ends of a 10-bit analog range, is open or shorted. The "sensor" here is a file,
 * sensor.txt, holding one number, so you can change the reading by hand.
 *
 * Build: cc -std=c99 -Wall -o heart heart_line.c my_port.c
 * Run:   ./heart | python3 heart_bridge.py --stdin
 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <unistd.h>
#include "heart_line.h"

static void put(char c) {
    putchar(c);
    if (c == '\n') fflush(stdout); /* one whole line at a time to the bridge */
}

/* Stand-in for analogRead(): the number in sensor.txt, or -1 if there is none. */
static int read_sensor(void) {
    int v = -1;
    FILE *f = fopen("sensor.txt", "r");
    if (f) {
        if (fscanf(f, "%d", &v) != 1) v = -1;
        fclose(f);
    }
    return v;
}

/* The one function you write: is the product doing its main job? */
static int check(void) {
    int v = read_sensor();
    return v > 0 && v < 1023; /* 0 or 1023: open or shorted; no reading: not working either */
}

int main(void) {
    const heart_port port = {put, check};
    unsigned seconds = 0;
    heart_line_start(&port);
    /* The product's main loop. The Heart's tick is called from here, every HEART_PULSE_SEC
     * seconds, never from a safety interrupt: the Heart watches, it is never part of the safety chain. */
    for (;;) {
        if (seconds % HEART_PULSE_SEC == 0) heart_line_tick(&port);
        /* ... the product's own work would go here ... */
        sleep(1);
        seconds++;
    }
}
