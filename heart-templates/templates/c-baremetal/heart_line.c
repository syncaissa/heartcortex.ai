/* HEART Line v1 core. Template: heart/embeddedstandard/c-baremetal/v1.2611.6 */
/* SPDX-License-Identifier: Apache-2.0 */
#include "heart_line.h"

static unsigned long sequence;
static int was_working = 1;

static void put_text(const heart_port *p, const char *s) {
    while (*s) p->put(*s++);
}

static void put_number(const heart_port *p, unsigned long n) {
    char d[20];
    int i = 0;
    do { d[i++] = (char)('0' + n % 10); n /= 10; } while (n && i < 20);
    while (i) p->put(d[--i]);
}

void heart_line_start(const heart_port *p) {
    put_text(p, "{\"t\":\"card\",\"id\":\"" HEART_SYSTEM_ID "\",\"name\":\"" HEART_NAME "\",\"version\":\"" HEART_VERSION
                "\",\"instance\":\"" HEART_INSTANCE "\",\"template\":\"" HEART_TEMPLATE "\",\"interval\":");
    put_number(p, HEART_PULSE_SEC);
    put_text(p, "}\n");
}

/* Minimum Tending on the device itself: notice, and say so, with no network. */
void heart_line_tick(const heart_port *p) {
    int working = p->check() ? 1 : 0;
    sequence++;
    if (working != was_working) {
        put_text(p, working ? "{\"t\":\"resolved\",\"code\":\"system.main-function-lost\"}\n"
                            : "{\"t\":\"alert\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\"}\n");
        was_working = working;
    }
    put_text(p, "{\"t\":\"pulse\",\"seq\":");
    put_number(p, sequence);
    put_text(p, working ? ",\"status\":\"healthy\"}\n" : ",\"status\":\"failing\"}\n");
}
