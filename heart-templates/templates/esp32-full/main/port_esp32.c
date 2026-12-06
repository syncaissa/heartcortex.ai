/* HEART Full starter: the ESP32 port (ESP-IDF 5.2 or later). Template: heart/embeddedstandard/esp32-full/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 *
 * STATUS: written to ESP-IDF 5.x APIs but NOT YET COMPILED OR RUN on a chip. The portable core
 * (heart_core.c) is tested on Linux; this file is the part still to be proven. See README.md.
 *
 * What this file does:
 *   Wi-Fi and clock (SNTP)      the HEART works without them, but times show 1970 until the clock is set
 *   HTTPS on port 43278         the HEART API, with this device's own certificate
 *   mDNS _heart._tcp            so apps on the local network can find it (Part 4, Section 3.4)
 *   signals                     adc:N, gpio:N and sym:name sources from the generated heart_signals.h
 *   the button                  short press approves the one waiting action; hold 3 s to Stop
 *   the LED                     blinks while an action waits; the code is also printed on the console
 *   the Reasoning Gateway       analysis requests over HTTPS. No model API keys are ever on the chip.
 *   HEART Monitor               if turned on: reports health to heartcortex.ai or your own site (HTTPS, outbound only)
 *   brain (D36)                 if turned on: the monitor site is also the Command Center; the core renews a brain
 *                               lease and asks for analysis there, over the same HTTPS client. Untested on a chip.
 *   lifecycle                   restart (esp_restart) and deep sleep (esp_deep_sleep_start), waking on the timer or
 *                               the button; the last restart or sleep is kept in RTC memory, so it is reported after
 * Change the lines marked CHANGE.
 */
#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_https_server.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_random.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "soc/soc_caps.h"
#if SOC_PM_SUPPORT_EXT0_WAKEUP
#include "driver/rtc_io.h"
#endif
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "mdns.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "heart_core.h"
#include "heart_signals.h"

static const char *TAG = "heart";

#define SYSTEM_ID "org.example.fan-controller" /* CHANGE, with signals.json */
#define NAME      "Fan Controller"             /* CHANGE */
#define VERSION   "0.1.0"                      /* CHANGE */
#define PORT      43278
#define LONG_PRESS_MS 3000

/* CHANGE: the firmware variables your signal table names as sym:... sources. */
volatile float fan_rpm = 0, fan_speed_target = 40, display_brightness = 70;
static const struct { const char *name; volatile float *value; } SYMBOLS[] = {
    {"fan_rpm", &fan_rpm}, {"fan_speed_target", &fan_speed_target}, {"display_brightness", &display_brightness}, {0, 0}};

static SemaphoreHandle_t lock;
static adc_oneshot_unit_handle_t adc;
static volatile int64_t last_press_ms;
static volatile int blinking;
static char owner[65], api_url[96], host[32];   /* owner: the owner key's SHA-256, in hex */

/* ------------------------------------------------------------------ the port functions the core needs */

int64_t heart_port_ms(void) { return esp_timer_get_time() / 1000; }

/* Set by SNTP's first answer since boot: the clock then counts as set by a time source this device trusts. A port with
 * a GNSS receiver, or an RTC that keeps a valid flag, sets it the same way when that source sets the clock. */
static volatile int clock_from_source;
static void on_time_sync(struct timeval *tv) { (void)tv; clock_from_source = 1; }
int heart_port_clock_set(void) { return clock_from_source; }

int heart_port_utc(char out[21]) {
    time_t t = time(0);
    if (t < 1700000000) return 0;                      /* not set yet (no SNTP answer) */
    strftime(out, 21, "%Y-%m-%dT%H:%M:%SZ", gmtime(&t));
    return 1;
}

/* True random while Wi-Fi or Bluetooth is running (ESP-IDF, "Random number generation"). */
void heart_port_random(uint8_t *out, size_t n) { esp_fill_random(out, n); }

int heart_port_read(const heart_signal_t *s, double *value) {
    int raw, i;
    if (!strncmp(s->source, "adc:", 4)) {
        if (!adc || adc_oneshot_read(adc, (adc_channel_t)atoi(s->source + 4), &raw) != ESP_OK) return -1;
        *value = raw * s->scale + s->offset;
        return 0;
    }
    if (!strncmp(s->source, "gpio:", 5)) { *value = gpio_get_level((gpio_num_t)atoi(s->source + 5)); return 0; }
    if (!strncmp(s->source, "sym:", 4))
        for (i = 0; SYMBOLS[i].name; i++)
            if (!strcmp(SYMBOLS[i].name, s->source + 4)) { *value = *SYMBOLS[i].value * s->scale + s->offset; return 0; }
    return -1; /* modbus: and can: need esp-modbus or the TWAI driver: add them here. A missing value is reported as bad. */
}

int heart_port_write(const heart_signal_t *s, double value) {
    int i;
    if (!strncmp(s->source, "sym:", 4))
        for (i = 0; SYMBOLS[i].name; i++)
            if (!strcmp(SYMBOLS[i].name, s->source + 4)) { *SYMBOLS[i].value = (float)((value - s->offset) / s->scale); return 0; }
    if (!strncmp(s->source, "gpio:", 5)) return gpio_set_level((gpio_num_t)atoi(s->source + 5), value != 0) == ESP_OK ? 0 : -1;
    return -1;
}

/* CHANGE: return 1 while the product does its main job. This example: the fan should turn when asked to. */
int heart_port_main_job_ok(const char **why) {
    if (fan_speed_target > 10 && fan_rpm < 100) { *why = "The fan is not turning, although it should be."; return 0; }
    return 1;
}

int64_t heart_port_button_last_press_ms(void) { return last_press_ms; }

void heart_port_indicate(const char *code) {
    blinking = code != 0;
    if (code) ESP_LOGW(TAG, "Press the button to approve. Code: %s", code);
}

/* CHANGE: tell a person. Here it only goes to the console. */
void heart_port_escalate(const char *summary) { ESP_LOGE(TAG, "escalate: %s", summary); }

/* ------------------------------------------------------------------ lifecycle */

/* CHANGE: return 1 once the product's work is saved and it may restart or sleep (close files, park motors,
 * finish a write to flash). A graceful restart or sleep that is not ready by timeoutSec fails; it is never forced. */
int heart_port_lifecycle_ready(const char *operation) { (void)operation; return 1; }

void heart_port_lifecycle(const char *operation, long seconds) {
    if (strcmp(operation, "sleep")) { ESP_LOGW(TAG, "restarting"); esp_restart(); }
    ESP_LOGW(TAG, "deep sleep for %ld s; the timer or the button wakes it", seconds);
    esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000ULL);
#if SOC_PM_SUPPORT_EXT0_WAKEUP                                   /* ESP32, ESP32-S2, ESP32-S3: an RTC pin */
    rtc_gpio_pullup_en(CONFIG_HEART_BUTTON_GPIO);
    esp_sleep_enable_ext0_wakeup(CONFIG_HEART_BUTTON_GPIO, 0);   /* pressed is low */
#elif SOC_GPIO_SUPPORT_DEEPSLEEP_WAKEUP                          /* ESP32-C3, C6: GPIO 0 to 5 (C3) or 0 to 7 (C6) */
    esp_deep_sleep_enable_gpio_wakeup(1ULL << CONFIG_HEART_BUTTON_GPIO, ESP_GPIO_WAKEUP_GPIO_LOW);
#endif
    esp_wifi_stop();
    esp_deep_sleep_start();                                      /* RAM is lost; it starts again from app_main */
}

/* RTC memory keeps its contents through esp_restart and deep sleep, but not a power cut. */
RTC_NOINIT_ATTR static uint8_t retained[1024];
RTC_NOINIT_ATTR static uint32_t retained_len;

int heart_port_retained_load(void *p, size_t n) {
    if (esp_reset_reason() == ESP_RST_POWERON || esp_reset_reason() == ESP_RST_BROWNOUT || retained_len != n || n > sizeof retained) return 0;
    memcpy(p, retained, n);
    return 1;
}

void heart_port_retained_save(const void *p, size_t n) {
    if (n > sizeof retained) { ESP_LOGE(TAG, "retained state too large"); return; }
    memcpy(retained, p, n);
    retained_len = (uint32_t)n;
}

void heart_port_lock(void) { xSemaphoreTake(lock, portMAX_DELAY); }
void heart_port_unlock(void) { xSemaphoreGive(lock); }

int heart_port_gateway_post(const char *json, size_t len, char *reply, size_t cap) {
    esp_http_client_config_t c = {.url = CONFIG_HEART_GATEWAY_URL, .method = HTTP_METHOD_POST, .timeout_ms = 15000,
                                  .crt_bundle_attach = esp_crt_bundle_attach};
    esp_http_client_handle_t h;
    char auth[200];
    int status = -1, n;
    if (strncmp(CONFIG_HEART_GATEWAY_URL, "https://", 8)) return -1; /* never send data in the clear */
    if (!(h = esp_http_client_init(&c))) return -1;
    snprintf(auth, sizeof auth, "Bearer %s", CONFIG_HEART_GATEWAY_TOKEN);
    esp_http_client_set_header(h, "Content-Type", "application/json");
    esp_http_client_set_header(h, "Authorization", auth);
    if (esp_http_client_open(h, (int)len) == ESP_OK && esp_http_client_write(h, json, (int)len) == (int)len &&
        esp_http_client_fetch_headers(h) >= 0) {
        status = esp_http_client_get_status_code(h);
        n = esp_http_client_read_response(h, reply, (int)cap - 1);
        reply[n > 0 ? n : 0] = 0;
    }
    esp_http_client_cleanup(h);
    return status;
}

/* HEART Monitor (spec/HEART-Monitor-1.0.md). The identity lives in NVS; the claim code is shown on the console.
 * CHANGE for a product: print the claim code and a QR code of CONFIG_HEART_MONITOR_URL/register?id=... on a label. */
int heart_port_monitor_load(heart_monitor_id_t *m) {
    nvs_handle_t nv;
    size_t a = sizeof m->id, b = sizeof m->code, c = sizeof m->key, d = sizeof m->site, e;
    int ok;
    if (nvs_open("heart", NVS_READONLY, &nv) != ESP_OK) return 0;
    ok = nvs_get_str(nv, "mon_id", m->id, &a) == ESP_OK && nvs_get_str(nv, "mon_code", m->code, &b) == ESP_OK &&
         nvs_get_str(nv, "mon_key", m->key, &c) == ESP_OK;
    if (ok && nvs_get_str(nv, "mon_site", m->site, &d) != ESP_OK) m->site[0] = 0;   /* pinned at the first hello */
    e = sizeof m->lease; if (!ok || nvs_get_str(nv, "cc_lease", m->lease, &e) != ESP_OK) m->lease[0] = 0;  /* the Command Center's keys */
    e = sizeof m->cut; if (!ok || nvs_get_str(nv, "cc_cut", m->cut, &e) != ESP_OK) m->cut[0] = 0;
    e = sizeof m->lift; if (!ok || nvs_get_str(nv, "cc_lift", m->lift, &e) != ESP_OK) m->lift[0] = 0;
    e = sizeof m->answer; if (!ok || nvs_get_str(nv, "cc_answer", m->answer, &e) != ESP_OK) m->answer[0] = 0;
    e = sizeof m->rotated; if (!ok || nvs_get_str(nv, "cc_rotated", m->rotated, &e) != ESP_OK) m->rotated[0] = 0;  /* the last rotation */
    nvs_close(nv);
    return ok;
}

void heart_port_monitor_save(const heart_monitor_id_t *m) {
    nvs_handle_t nv;
    if (nvs_open("heart", NVS_READWRITE, &nv) == ESP_OK) {
        nvs_set_str(nv, "mon_id", m->id); nvs_set_str(nv, "mon_code", m->code); nvs_set_str(nv, "mon_key", m->key);
        nvs_set_str(nv, "mon_site", m->site);
        nvs_set_str(nv, "cc_lease", m->lease); nvs_set_str(nv, "cc_cut", m->cut); nvs_set_str(nv, "cc_lift", m->lift);
        nvs_set_str(nv, "cc_answer", m->answer); nvs_set_str(nv, "cc_rotated", m->rotated);
        nvs_commit(nv); nvs_close(nv);
    }
    printf("\n==== HEART Monitor ====\nRegister this device at %s/register?id=%s\nClaim code: %.5s-%.5s-%.5s-%.5s\n=======================\n\n",
           CONFIG_HEART_MONITOR_URL, m->id, m->code, m->code + 5, m->code + 10, m->code + 15);
}

int heart_port_monitor_post(const char *path, const char *bearer, const char *json, size_t len, char *reply, size_t cap) {
    char url[192], auth[64];
    esp_http_client_config_t c = {.url = url, .method = json ? HTTP_METHOD_POST : HTTP_METHOD_GET, .timeout_ms = 15000,
                                  .crt_bundle_attach = esp_crt_bundle_attach};
    esp_http_client_handle_t h;
    int status = -1, n;
    if (strncmp(CONFIG_HEART_MONITOR_URL, "https://", 8)) return -1;     /* reports go over HTTPS only */
    snprintf(url, sizeof url, "%s%s", CONFIG_HEART_MONITOR_URL, path);
    if (strstr(path, "/lease")) c.timeout_ms = 10000;    /* a lease renewal gives up after 10 s (Command Center 1.0, Section 3) */
    if (!(h = esp_http_client_init(&c))) return -1;
    esp_http_client_set_header(h, "Content-Type", "application/json");
    if (bearer) { snprintf(auth, sizeof auth, "Bearer %s", bearer); esp_http_client_set_header(h, "Authorization", auth); }
    if (!json) len = 0;                                  /* a GET (GET /cc/v1/keys) */
    if (esp_http_client_open(h, (int)len) == ESP_OK && (!len || esp_http_client_write(h, json, (int)len) == (int)len) &&
        esp_http_client_fetch_headers(h) >= 0) {
        status = esp_http_client_get_status_code(h);
        n = esp_http_client_read_response(h, reply, (int)cap - 1);
        reply[n > 0 ? n : 0] = 0;
    }
    esp_http_client_cleanup(h);
    return status;
}

/* The brain's cut set, epoch and seen IDs (a few KB): one NVS blob, so it survives restarts and power loss. */
int heart_port_brain_load(void *p, size_t n) {
    nvs_handle_t nv;
    size_t got = n;
    esp_err_t e;
    if (nvs_open("heart", NVS_READONLY, &nv) != ESP_OK) return 0;
    e = nvs_get_blob(nv, "brain", p, &got);
    nvs_close(nv);
    if (e == ESP_ERR_NVS_NOT_FOUND) return 0;
    if (e != ESP_OK || got != n) { memset(p, 0xff, n); return 1; }   /* there, but not readable: the core cuts itself */
    return 1;
}

void heart_port_brain_save(const void *p, size_t n) {
    nvs_handle_t nv;
    if (nvs_open("heart", NVS_READWRITE, &nv) != ESP_OK) { ESP_LOGE(TAG, "cannot save the brain's cut set"); return; }
    if (nvs_set_blob(nv, "brain", p, n) != ESP_OK || nvs_commit(nv) != ESP_OK) ESP_LOGE(TAG, "cannot save the brain's cut set");
    nvs_close(nv);
}

/* The generation mark: its own NVS key, written after the state (heart_core.h). */
int heart_port_brain_mark_load(void *p, size_t n) {
    nvs_handle_t nv;
    size_t got = n;
    esp_err_t e;
    if (nvs_open("heart", NVS_READONLY, &nv) != ESP_OK) return 0;
    e = nvs_get_blob(nv, "brain_gen", p, &got);
    nvs_close(nv);
    if (e == ESP_ERR_NVS_NOT_FOUND) return 0;
    return e == ESP_OK && got == n ? 1 : -1;            /* there, but not readable: a rollback */
}

void heart_port_brain_mark_save(const void *p, size_t n) {
    nvs_handle_t nv;
    if (nvs_open("heart", NVS_READWRITE, &nv) != ESP_OK) return;
    if (nvs_set_blob(nv, "brain_gen", p, n) != ESP_OK || nvs_commit(nv) != ESP_OK) ESP_LOGE(TAG, "cannot save the brain's generation mark");
    nvs_close(nv);
}

void heart_port_log(const char *message) { ESP_LOGW(TAG, "brain: %s", message); }

/* ------------------------------------------------------------------ HTTPS server */

static esp_err_t on_request(httpd_req_t *req) {
    static char body[3072], out[8192];                 /* one request at a time: the server has one task */
    char auth[160] = "", idem[260] = "", status[40], client[48] = "", retry[12];
    struct sockaddr_storage peer;
    socklen_t peer_len = sizeof peer;
    heart_request_t r = {0};
    heart_response_t res = {0, 0, out, sizeof out, 0, 0};
    int got = 0, n;
    if (req->content_len >= sizeof body) return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Request too large");
    while (got < (int)req->content_len) {
        if ((n = httpd_req_recv(req, body + got, req->content_len - got)) <= 0) return ESP_FAIL;
        got += n;
    }
    body[got] = 0;
    httpd_req_get_hdr_value_str(req, "Authorization", auth, sizeof auth);
    httpd_req_get_hdr_value_str(req, "Idempotency-Key", idem, sizeof idem);
    r.method = http_method_str(req->method);
    r.path = req->uri;
    r.authorization = auth[0] ? auth : 0;
    r.idempotency_key = idem[0] ? idem : 0;
    r.body = body;
    r.body_len = (size_t)got;
    r.secure = 1;                                      /* this server speaks only TLS */
    if (getpeername(httpd_req_to_sockfd(req), (struct sockaddr *)&peer, &peer_len) == 0) {   /* for per-client rate limits */
        if (peer.ss_family == AF_INET) inet_ntop(AF_INET, &((struct sockaddr_in *)&peer)->sin_addr, client, sizeof client);
        else if (peer.ss_family == AF_INET6) inet_ntop(AF_INET6, &((struct sockaddr_in6 *)&peer)->sin6_addr, client, sizeof client);
    }
    r.client = client[0] ? client : 0;
    heart_handle(&r, &res);
    snprintf(status, sizeof status, "%d %s", res.status, res.status < 300 ? "OK" : "Error");
    httpd_resp_set_status(req, status);
    httpd_resp_set_type(req, res.content_type);
    httpd_resp_set_hdr(req, "Heart-Version", "1.0");
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    if (res.retry_after > 0) { snprintf(retry, sizeof retry, "%d", res.retry_after); httpd_resp_set_hdr(req, "Retry-After", retry); }
    return httpd_resp_send(req, out, (ssize_t)res.len);
}

/* Each device needs its own key and certificate. Production: write them to NVS (namespace "heart",
 * blobs "cert" and "key") on the production line. Development: main/certs/, made by you (README). */
extern const char dev_cert_start[] __asm__("_binary_servercert_pem_start");
extern const char dev_cert_end[] __asm__("_binary_servercert_pem_end");
extern const char dev_key_start[] __asm__("_binary_prvtkey_pem_start");
extern const char dev_key_end[] __asm__("_binary_prvtkey_pem_end");

static void start_server(void) {
    static uint8_t cert[2048], key[2048];
    size_t cert_len = sizeof cert, key_len = sizeof key;
    nvs_handle_t nv = 0;
    int have_nvs;
    httpd_handle_t server = 0;
    httpd_ssl_config_t conf = HTTPD_SSL_CONFIG_DEFAULT();
    static const httpd_method_t methods[] = {HTTP_GET, HTTP_PUT, HTTP_POST};
    int i;
    have_nvs = nvs_open("heart", NVS_READONLY, &nv) == ESP_OK;
    if (have_nvs && nvs_get_blob(nv, "cert", cert, &cert_len) == ESP_OK &&
        nvs_get_blob(nv, "key", key, &key_len) == ESP_OK) {
        conf.servercert = cert; conf.servercert_len = cert_len;
        conf.prvtkey_pem = key; conf.prvtkey_len = key_len;
    } else {
        ESP_LOGW(TAG, "Using the development certificate from main/certs. Every product needs its own key.");
        conf.servercert = (const uint8_t *)dev_cert_start; conf.servercert_len = dev_cert_end - dev_cert_start;
        conf.prvtkey_pem = (const uint8_t *)dev_key_start; conf.prvtkey_len = dev_key_end - dev_key_start;
    }
    if (have_nvs) nvs_close(nv);
    conf.port_secure = PORT;
    conf.httpd.uri_match_fn = httpd_uri_match_wildcard;
    conf.httpd.max_uri_handlers = 4;
    conf.httpd.task_priority = tskIDLE_PRIORITY + 3;
    if (httpd_ssl_start(&server, &conf) != ESP_OK) { ESP_LOGE(TAG, "HTTPS server did not start"); return; }
    for (i = 0; i < 3; i++) {
        httpd_uri_t u = {.uri = "/*", .method = methods[i], .handler = on_request};
        httpd_register_uri_handler(server, &u);
    }
}

/* ------------------------------------------------------------------ owner key, Wi-Fi, mDNS */

/* The owner key is made on the device at first start and shown once on the serial console, like a
 * claim code that never crosses the network. Only its SHA-256 is kept (API Standard 8.2). Hold the button while
 * powering on, for 10 s, to make a new one: the old key stops at once. */
static void load_owner_key(void) {
    static const char a[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    nvs_handle_t nv;
    size_t len = sizeof owner;
    int reset = 0, i;
    char key[44];
    uint8_t d[32];
    ESP_ERROR_CHECK(nvs_open("heart", NVS_READWRITE, &nv));
    for (i = 0; i < 100 && gpio_get_level(CONFIG_HEART_BUTTON_GPIO) == 0; i++) vTaskDelay(pdMS_TO_TICKS(100));
    reset = i == 100;
    if (nvs_get_str(nv, "owner", key, &(size_t){sizeof key}) == ESP_OK) {
        nvs_erase_key(nv, "owner");                      /* a key kept in clear by an older version */
        heart_sha256((const uint8_t *)key, strlen(key), d);
        for (i = 0; i < 32; i++) sprintf(owner + 2 * i, "%02x", d[i]);
        ESP_ERROR_CHECK(nvs_set_str(nv, "ownerh", owner));
        ESP_ERROR_CHECK(nvs_commit(nv));
    }
    if (reset || nvs_get_str(nv, "ownerh", owner, &len) != ESP_OK || strlen(owner) != 64) {
        uint8_t b[43];
        esp_fill_random(b, sizeof b);
        for (i = 0; i < 43; i++) key[i] = a[b[i] & 63];
        key[43] = 0;
        heart_sha256((const uint8_t *)key, strlen(key), d);
        for (i = 0; i < 32; i++) sprintf(owner + 2 * i, "%02x", d[i]);
        ESP_ERROR_CHECK(nvs_set_str(nv, "ownerh", owner));
        ESP_ERROR_CHECK(nvs_commit(nv));
        printf("\n==== HEART owner key (write it down; it is shown only now) ====\n%s\n===============================================================\n\n", key);
        memset(key, 0, sizeof key);
    }
    nvs_close(nv);
}

static void on_wifi(void *arg, esp_event_base_t base, int32_t id, void *data) {
    (void)arg; (void)data;
    if (base == WIFI_EVENT && (id == WIFI_EVENT_STA_START || id == WIFI_EVENT_STA_DISCONNECTED)) esp_wifi_connect();
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) ESP_LOGI(TAG, "online: https://%s.local:%d/.well-known/heart-card.json", host, PORT);
}

static void start_network(void) {
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    wifi_config_t wc = {0};
    esp_sntp_config_t sntp = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi, 0));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi, 0));
    strlcpy((char *)wc.sta.ssid, CONFIG_HEART_WIFI_SSID, sizeof wc.sta.ssid);
    strlcpy((char *)wc.sta.password, CONFIG_HEART_WIFI_PASSWORD, sizeof wc.sta.password);
    wc.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());
    sntp.sync_cb = on_time_sync;
    esp_netif_sntp_init(&sntp);
}

/* Announces only what the public Card shows (Part 4, Section 3.4). */
static void start_mdns(void) {
    mdns_txt_item_t txt[] = {{"txtvers", "1"}, {"id", SYSTEM_ID}, {"path", "/.well-known/heart-card.json"},
                             {"fs", "basic"}, {"tls", "1"}, {"tpl", HEART_TEMPLATE}};
    if (mdns_init() != ESP_OK) return;
    mdns_hostname_set(host);
    mdns_instance_name_set(NAME);
    mdns_service_add(NAME, "_heart", "_tcp", PORT, txt, sizeof txt / sizeof txt[0]);
}

/* ------------------------------------------------------------------ the tending task */

static void configure_io(void) {
    adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    adc_oneshot_chan_cfg_t chan = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    size_t i;
    if (adc_oneshot_new_unit(&unit, &adc) != ESP_OK) adc = 0;
    for (i = 0; i < HEART_SIGNAL_COUNT; i++) {
        const char *src = HEART_SIGNALS[i].source;
        if (!strncmp(src, "adc:", 4) && adc) adc_oneshot_config_channel(adc, (adc_channel_t)atoi(src + 4), &chan);
        if (!strncmp(src, "gpio:", 5)) {
            gpio_num_t pin = (gpio_num_t)atoi(src + 5);
            gpio_reset_pin(pin);
            gpio_set_direction(pin, HEART_SIGNALS[i].writable ? GPIO_MODE_INPUT_OUTPUT : GPIO_MODE_INPUT);
        }
    }
    gpio_reset_pin(CONFIG_HEART_BUTTON_GPIO);
    gpio_set_direction(CONFIG_HEART_BUTTON_GPIO, GPIO_MODE_INPUT);
    gpio_set_pull_mode(CONFIG_HEART_BUTTON_GPIO, GPIO_PULLUP_ONLY);
    gpio_reset_pin(CONFIG_HEART_LED_GPIO);
    gpio_set_direction(CONFIG_HEART_LED_GPIO, GPIO_MODE_OUTPUT);
}

/* Low priority, so watching never disturbs the product's own control (Signal Tables, rule 5). */
static void tend_task(void *arg) {
    (void)arg;
    int64_t down_since = 0, last_tend = 0;
    int led = 0, stopped_this_press = 0;
    for (;;) {
        int64_t t = heart_port_ms();
        if (gpio_get_level(CONFIG_HEART_BUTTON_GPIO) == 0) {           /* pressed (active low) */
            if (!down_since) down_since = t;
            if (t - down_since >= LONG_PRESS_MS && !stopped_this_press) { heart_stop_local(); stopped_this_press = 1; ESP_LOGW(TAG, "Stopped by the button"); }
        } else if (down_since) {
            if (!stopped_this_press && t - down_since >= 50) last_press_ms = t;  /* a short press, debounced */
            down_since = 0; stopped_this_press = 0;
        }
        if (blinking) gpio_set_level(CONFIG_HEART_LED_GPIO, led = (t / 250) % 2);
        else if (led) gpio_set_level(CONFIG_HEART_LED_GPIO, led = 0);
        if (t - last_tend >= 250) { heart_tend(); last_tend = t; }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

void app_main(void) {
    uint8_t mac[6];
    int rc;
    heart_config_t cfg = {.system_id = SYSTEM_ID, .name = NAME, .version = VERSION, .api_url = api_url, .binding = "http-server",
                          .pulse_sec = 30, .owner_key = owner, .gateway = CONFIG_HEART_GATEWAY_URL[0] != 0,
                          .analyses_per_day = CONFIG_HEART_ANALYSES_PER_DAY, .approve_window_sec = 60};
#ifdef CONFIG_HEART_MONITOR
    cfg.monitor = 1;
#endif
#ifdef CONFIG_HEART_MONITOR_APPROVALS
    cfg.monitor_approvals = 1; cfg.monitor_approve_sec = CONFIG_HEART_MONITOR_APPROVE_SEC;
#endif
#ifdef CONFIG_HEART_MONITOR_APPROVALS_PHYSICAL
    cfg.monitor_approvals_physical = 1;
#endif
#ifdef CONFIG_HEART_BRAIN
    cfg.brain = 1;                                       /* the lease in RAM (after deep sleep it renews); the cut set in NVS */
    if (CONFIG_HEART_BRAIN_OWNER_KEY[0]) cfg.brain_owner_key = CONFIG_HEART_BRAIN_OWNER_KEY;
    cfg.brain_max_lease_sec = CONFIG_HEART_BRAIN_MAX_LEASE_SEC;
    cfg.brain_owner = CONFIG_HEART_BRAIN_OWNER;          /* the system's facts: what a scoped cut or a lease may name */
    cfg.brain_models = CONFIG_HEART_BRAIN_MODELS;
    cfg.brain_uses = CONFIG_HEART_BRAIN_USES;
    cfg.labels = CONFIG_HEART_LABELS;
    cfg.profiles = CONFIG_HEART_PROFILES;
    cfg.maker = CONFIG_HEART_MAKER;
#endif
    cfg.cc_url = CONFIG_HEART_MONITOR_URL;               /* the Command Center is the monitor site */
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) { ESP_ERROR_CHECK(nvs_flash_erase()); e = nvs_flash_init(); }
    ESP_ERROR_CHECK(e);
    lock = xSemaphoreCreateMutex();
    configure_io();
    load_owner_key();
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    snprintf(host, sizeof host, "heart-%02x%02x%02x", mac[3], mac[4], mac[5]);  /* the instance must not identify a person */
    snprintf(api_url, sizeof api_url, "https://%s.local:%d/heart/v1", host, PORT);
    cfg.instance = host;
    if ((rc = heart_init(&cfg, HEART_SIGNALS, HEART_SIGNAL_COUNT, HEART_SIGNALS_REVIEWED_BY))) {
        ESP_LOGE(TAG, "HEART refused to start (%d): check the signal table and owner key%s", rc,
                 rc == -8 ? "; a model at Autonomy Level A3 or above needs the brain switch (CONFIG_HEART_BRAIN)" : "");
        return;
    }
    xTaskCreate(tend_task, "heart_tend", 16384, 0, tskIDLE_PRIORITY + 1, 0);  /* notices problems even offline; room for the
                                                                              * brain's JSON and signature checks */
    start_network();
    start_mdns();
    start_server();
    ESP_LOGI(TAG, "%s started as %s", HEART_TEMPLATE, host);
}
