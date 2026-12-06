/* HEART Basic starter for C (POSIX). Template: heart/embeddedstandard/c-posix/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 *
 * Gives you HEART Basic at Autonomy Level A1: the Card, the Pulse and alerts,
 * a check of the main job every PULSE_SEC seconds, and escalation to a person.
 * One file, no dependencies, no heap allocation, single thread.
 * Build: cc -O2 -std=c99 -Wall -o heart heart.c      Run: ./heart
 * Change the lines marked CHANGE, and write check_main_function().
 */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define TEMPLATE  "heart/embeddedstandard/c-posix/v1.2611.6"
#define SYSTEM_ID "org.example.my-product" /* CHANGE: reverse-DNS name under a domain you own */
#define NAME      "My Product"             /* CHANGE */
#define VERSION   "0.1.0"                  /* CHANGE */
#define INSTANCE  "unit-1"                 /* CHANGE: must not identify a person */
#define BIND      "127.0.0.1"              /* Plain HTTP on loopback only. On a network, use TLS or a HEART Gateway. */
#define PORT      43278                    /* CHANGE only if 43278 is taken: the Card then gives the real port */
#define PULSE_SEC 30
#define MAX_ALERTS 16

static const char *API_ROOTS[] = {"actions", "ai", "arrhythmias", "artifacts", "ask", "audit", "batch", "capabilities",
    "card", "components", "config", "consents", "core", "custom", "data", "dependencies", "diagnostics", "evolution",
    "feedback", "fleet", "inbox", "lifecycle", "logs", "memory", "metrics", "native", "peers", "platform", "properties",
    "provisioning", "pulse", "reason", "receipts", "rhythm", "schedules", "security", "serve", "software",
    "subscriptions", "systems", "tending", "valve", 0};

/* CHANGE: return 1 while the product does its main job. Otherwise set *why and return 0.
 * This demo fails while a file named fault.flag exists. */
static int check_main_function(const char **why) {
    if (access("fault.flag", F_OK) == 0) {
        *why = "The product has stopped doing its main job. It needs attention.";
        return 0;
    }
    return 1;
}

/* CHANGE: tell a person, by a route the owner chose. */
static void escalate(const char *summary) { fprintf(stderr, "HEART escalate: %s\n", summary); }

struct alert { char id[37], detected[21], resolved[21]; int open; };
static struct alert alerts[MAX_ALERTS];
static int n_alerts, sequence, port;
static const char *status = "unknown";

static void now(char out[21]) {
    time_t t = time(0);
    strftime(out, 21, "%Y-%m-%dT%H:%M:%SZ", gmtime(&t));
}

static void uuid(char out[37]) {
    unsigned char b[16] = {0};
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd >= 0) { if (read(fd, b, 16) != 16) b[0] ^= (unsigned char)time(0); close(fd); }
    b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
    snprintf(out, 37, "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x", b[0], b[1], b[2], b[3],
             b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]);
}

static void tend(void) {
    const char *why = "";
    int ok = check_main_function(&why), i, open_i = -1;
    sequence++;
    for (i = 0; i < n_alerts; i++) if (alerts[i].open) open_i = i;
    if (!ok && open_i < 0) {
        if (n_alerts == MAX_ALERTS) { memmove(alerts, alerts + 1, sizeof alerts[0] * (MAX_ALERTS - 1)); n_alerts--; }
        struct alert *a = &alerts[n_alerts++];
        uuid(a->id); now(a->detected); a->resolved[0] = 0; a->open = 1;
        escalate("Main function lost");
        (void)why; /* Shown to people on the owner's side; Basic serves public fields only. */
    }
    if (ok && open_i >= 0) { alerts[open_i].open = 0; now(alerts[open_i].resolved); }
    status = ok ? "healthy" : "failing";
}

/* Appends a CloudEvents envelope head; the caller writes the data object and closes with "}". */
static int head(char *out, size_t cap, const char *type) {
    char id[37], t[21];
    uuid(id); now(t);
    return snprintf(out, cap, "{\"specversion\":\"1.0\",\"id\":\"%s\",\"source\":\"/heart/" SYSTEM_ID "/" INSTANCE "\","
                    "\"type\":\"%s\",\"time\":\"%s\",\"datacontenttype\":\"application/json\",\"heartversion\":\"1.0\","
                    "\"heartprivacy\":\"public\",\"data\":", id, type, t);
}

static int alert_json(char *out, size_t cap, const struct alert *a) {
    int n = head(out, cap, "heart.arrhythmia");
    n += snprintf(out + n, cap - n, "{\"id\":\"%s\",\"code\":"
                  "\"system.main-function-lost\",\"severity\":\"critical\",\"status\":\"%s\",\"detectedAt\":\"%s\"",
                  a->id, a->open ? "escalated" : "resolved", a->detected);
    if (!a->open) n += snprintf(out + n, cap - n, ",\"resolvedAt\":\"%s\"", a->resolved);
    return n + snprintf(out + n, cap - n, "}}");
}

static void reply(int fd, int code, const char *ctype, const char *body) {
    char h[256];
    const char *reason = code == 200 ? "OK" : code == 404 ? "Not Found" : code == 501 ? "Not Implemented" : "Bad Request";
    int n = snprintf(h, sizeof h, "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\nHeart-Version: 1.0\r\n"
                     "Connection: close\r\n\r\n", code, reason, ctype, strlen(body));
    if (write(fd, h, n) < 0 || write(fd, body, strlen(body)) < 0) return;
}

static void problem(int fd, int code, const char *c, const char *detail) {
    char body[400];
    snprintf(body, sizeof body, "{\"type\":\"https://heartcortex.ai/problems/%s\",\"title\":\"%s\",\"status\":%d,"
             "\"detail\":\"%s\",\"code\":\"%s\"}", c, code == 404 ? "not found" : "not implemented", code, detail, c);
    reply(fd, code, "application/problem+json", body);
}

static void handle(int fd) {
    static char req[2048], body[8192];
    ssize_t r = read(fd, req, sizeof req - 1);
    char method[8] = "", path[256] = "";
    int n, i;
    if (r <= 0) return;
    req[r] = 0;
    if (sscanf(req, "%7s %255s", method, path) != 2) return problem(fd, 400, "invalid-request", "Malformed request");
    char *q = strchr(path, '?'); if (q) *q = 0;
    n = (int)strlen(path); while (n > 1 && path[n - 1] == '/') path[--n] = 0;
    if (!strcmp(method, "GET")) {
        if (!strcmp(path, "/.well-known/heart-card.json")) {
            n = head(body, sizeof body, "heart.card");
            snprintf(body + n, sizeof body - n, "{\"system\":{\"id\":\"" SYSTEM_ID "\",\"name\":\"" NAME "\",\"version\":\""
                     VERSION "\"},\"featureSet\":\"basic\",\"bindings\":[\"http-server\"],\"endpoints\":{\"api\":\"http://" BIND
                     ":%d/heart/v1\"},\"pulse\":{\"intervalSec\":%d},\"modules\":[],\"shares\":{\"pulse\":\"public\"},"
                     "\"autonomy\":{\"level\":1},\"template\":\"" TEMPLATE "\"}}", port, PULSE_SEC);
            return reply(fd, 200, "application/cloudevents+json", body);
        }
        if (!strcmp(path, "/heart/v1/pulse")) {
            n = head(body, sizeof body, "heart.pulse");
            snprintf(body + n, sizeof body - n, "{\"system\":{\"id\":\"" SYSTEM_ID "\",\"name\":\"" NAME "\",\"version\":\""
                     VERSION "\",\"instance\":\"" INSTANCE "\"},\"status\":\"%s\",\"sequence\":%d,\"intervalSec\":%d}}",
                     status, sequence, PULSE_SEC);
            return reply(fd, 200, "application/cloudevents+json", body);
        }
        if (!strcmp(path, "/heart/v1/arrhythmias")) {
            n = snprintf(body, sizeof body, "{\"items\":[");
            for (i = n_alerts - 1; i >= 0; i--) {
                n += alert_json(body + n, sizeof body - n, &alerts[i]);
                if (i) n += snprintf(body + n, sizeof body - n, ",");
            }
            snprintf(body + n, sizeof body - n, "],\"nextCursor\":null}");
            return reply(fd, 200, "application/json", body);
        }
        if (!strncmp(path, "/heart/v1/arrhythmias/", 22)) {
            for (i = 0; i < n_alerts; i++)
                if (!strcmp(path + 22, alerts[i].id)) { alert_json(body, sizeof body, &alerts[i]); return reply(fd, 200, "application/cloudevents+json", body); }
            return problem(fd, 404, "not-found", "No such alert");
        }
    }
    if (!strncmp(path, "/heart/v1/", 10)) {
        char root[32] = "";
        sscanf(path + 10, "%31[^/]", root);
        for (i = 0; API_ROOTS[i]; i++)
            if (!strcmp(root, API_ROOTS[i])) return problem(fd, 501, "not-implemented", "Not offered by this system");
    }
    problem(fd, 404, "not-found", "No such operation");
}

int main(void) {
    int s = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    struct sockaddr_in a = {0};
    signal(SIGPIPE, SIG_IGN); /* a caller that hangs up early must not stop the HEART */
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    a.sin_family = AF_INET;
    inet_pton(AF_INET, BIND, &a.sin_addr);
    port = PORT;
    a.sin_port = htons(PORT);
    if (bind(s, (struct sockaddr *)&a, sizeof a) < 0 || listen(s, 16) < 0) {
        fprintf(stderr, "HEART: cannot bind %d. Free it, or set PORT to another port: the Card then gives the real port\n", PORT);
        return 1;
    }
    fprintf(stderr, "{\"heart\": \"" TEMPLATE "\", \"listening\": \"" BIND ":%d\"}\n", port);
    tend();
    time_t next = time(0) + PULSE_SEC;
    for (;;) {
        fd_set fds;
        struct timeval tv = {1, 0};
        FD_ZERO(&fds); FD_SET(s, &fds);
        if (select(s + 1, &fds, 0, 0, &tv) > 0) {
            int c = accept(s, 0, 0);
            if (c >= 0) { struct timeval to = {5, 0}; setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &to, sizeof to); handle(c); close(c); }
        }
        if (time(0) >= next) { tend(); next = time(0) + PULSE_SEC; }
    }
}
