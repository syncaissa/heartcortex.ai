/* Minimal ESP-IDF declarations, ONLY so that main/port_esp32.c can be syntax-checked on a computer:
 *   gcc -fsyntax-only -std=c99 -Wall -Wextra -Ihost/esp_stubs -Imain main/port_esp32.c
 * Template: heart/embeddedstandard/esp32-full/v1.2611.6
 * SPDX-License-Identifier: Apache-2.0
 * This is not ESP-IDF and builds nothing: the names and types below are written to match ESP-IDF 5.2 as the port uses
 * them, so a typo, a wrong argument count or a missing declaration shows up. Whether they match the real ESP-IDF is
 * checked only by an ESP-IDF build, which has not been done (README). */
#ifndef HEART_ESP_STUBS_H
#define HEART_ESP_STUBS_H
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <sys/types.h>

/* sdkconfig.h, with every HEART option on, so every branch is checked */
#define CONFIG_HEART_BUTTON_GPIO 0
#define CONFIG_HEART_LED_GPIO 2
#define CONFIG_HEART_GATEWAY_URL ""
#define CONFIG_HEART_GATEWAY_TOKEN ""
#define CONFIG_HEART_ANALYSES_PER_DAY 20
#define CONFIG_HEART_MONITOR 1
#define CONFIG_HEART_MONITOR_URL "https://heartcortex.ai"
#define CONFIG_HEART_MONITOR_APPROVALS 1
#define CONFIG_HEART_MONITOR_APPROVE_SEC 3600
#define CONFIG_HEART_MONITOR_APPROVALS_PHYSICAL 1
#define CONFIG_HEART_BRAIN 1
#define CONFIG_HEART_BRAIN_OWNER_KEY ""
#define CONFIG_HEART_BRAIN_MAX_LEASE_SEC 300
#define CONFIG_HEART_BRAIN_MODELS ""
#define CONFIG_HEART_BRAIN_USES "explain"
#define CONFIG_HEART_BRAIN_OWNER ""
#define CONFIG_HEART_LABELS ""
#define CONFIG_HEART_PROFILES ""
#define CONFIG_HEART_MAKER ""
#define CONFIG_HEART_BRAIN_SEEN_IDS 32
#define CONFIG_HEART_BRAIN_LIFT_IDS 32
#define CONFIG_HEART_WIFI_SSID "ssid"
#define CONFIG_HEART_WIFI_PASSWORD "password"
#define SOC_PM_SUPPORT_EXT0_WAKEUP 1
#define SOC_GPIO_SUPPORT_DEEPSLEEP_WAKEUP 1

typedef int esp_err_t;
#define ESP_OK 0
#define ESP_FAIL -1
#define ESP_ERR_NVS_NOT_FOUND 0x1102
#define ESP_ERR_NVS_NO_FREE_PAGES 0x110d
#define ESP_ERR_NVS_NEW_VERSION_FOUND 0x1110
#define ESP_ERROR_CHECK(x) do { esp_err_t err_ = (x); (void)err_; } while (0)
void esp_log_stub(const char *tag, const char *format, ...) __attribute__((format(printf, 2, 3)));   /* checks the format */
#define ESP_LOGE(tag, ...) esp_log_stub(tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) esp_log_stub(tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) esp_log_stub(tag, __VA_ARGS__)
#define RTC_NOINIT_ATTR

/* esp_system, esp_random, esp_mac, esp_timer, esp_sleep */
typedef enum { ESP_RST_UNKNOWN, ESP_RST_POWERON, ESP_RST_BROWNOUT } esp_reset_reason_t;
esp_reset_reason_t esp_reset_reason(void);
void esp_restart(void);
void esp_fill_random(void *buf, size_t len);
uint32_t esp_random(void);
typedef enum { ESP_MAC_WIFI_STA } esp_mac_type_t;
esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t type);
int64_t esp_timer_get_time(void);
typedef enum { ESP_GPIO_WAKEUP_GPIO_LOW, ESP_GPIO_WAKEUP_GPIO_HIGH } esp_deepsleep_gpio_wake_up_mode_t;
esp_err_t esp_sleep_enable_timer_wakeup(uint64_t time_in_us);
esp_err_t esp_sleep_enable_ext0_wakeup(int gpio_num, int level);
esp_err_t esp_deep_sleep_enable_gpio_wakeup(uint64_t gpio_pin_mask, esp_deepsleep_gpio_wake_up_mode_t mode);
void esp_deep_sleep_start(void);

/* driver/gpio.h, driver/rtc_io.h */
typedef int gpio_num_t;
typedef enum { GPIO_MODE_INPUT, GPIO_MODE_OUTPUT, GPIO_MODE_INPUT_OUTPUT } gpio_mode_t;
typedef enum { GPIO_PULLUP_ONLY, GPIO_PULLDOWN_ONLY, GPIO_FLOATING } gpio_pull_mode_t;
int gpio_get_level(gpio_num_t gpio_num);
esp_err_t gpio_set_level(gpio_num_t gpio_num, uint32_t level);
esp_err_t gpio_reset_pin(gpio_num_t gpio_num);
esp_err_t gpio_set_direction(gpio_num_t gpio_num, gpio_mode_t mode);
esp_err_t gpio_set_pull_mode(gpio_num_t gpio_num, gpio_pull_mode_t pull);
esp_err_t rtc_gpio_pullup_en(gpio_num_t gpio_num);

/* esp_adc/adc_oneshot.h */
typedef int adc_channel_t;
typedef enum { ADC_UNIT_1, ADC_UNIT_2 } adc_unit_t;
typedef enum { ADC_ATTEN_DB_0, ADC_ATTEN_DB_12 = 3 } adc_atten_t;
typedef enum { ADC_BITWIDTH_DEFAULT } adc_bitwidth_t;
typedef struct adc_oneshot_unit_ctx_t *adc_oneshot_unit_handle_t;
typedef struct { adc_unit_t unit_id; } adc_oneshot_unit_init_cfg_t;
typedef struct { adc_atten_t atten; adc_bitwidth_t bitwidth; } adc_oneshot_chan_cfg_t;
esp_err_t adc_oneshot_new_unit(const adc_oneshot_unit_init_cfg_t *init_config, adc_oneshot_unit_handle_t *ret_unit);
esp_err_t adc_oneshot_config_channel(adc_oneshot_unit_handle_t handle, adc_channel_t channel, const adc_oneshot_chan_cfg_t *config);
esp_err_t adc_oneshot_read(adc_oneshot_unit_handle_t handle, adc_channel_t chan, int *out_raw);

/* nvs.h, nvs_flash.h */
typedef uint32_t nvs_handle_t;
typedef enum { NVS_READONLY, NVS_READWRITE } nvs_open_mode_t;
esp_err_t nvs_flash_init(void);
esp_err_t nvs_flash_erase(void);
esp_err_t nvs_open(const char *name, nvs_open_mode_t open_mode, nvs_handle_t *out_handle);
void nvs_close(nvs_handle_t handle);
esp_err_t nvs_commit(nvs_handle_t handle);
esp_err_t nvs_get_str(nvs_handle_t handle, const char *key, char *out_value, size_t *length);
esp_err_t nvs_set_str(nvs_handle_t handle, const char *key, const char *value);
esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key, void *out_value, size_t *length);
esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key, const void *value, size_t length);
esp_err_t nvs_erase_key(nvs_handle_t handle, const char *key);

/* freertos */
typedef void *SemaphoreHandle_t;
typedef void *TaskHandle_t;
typedef uint32_t TickType_t;
typedef void (*TaskFunction_t)(void *);
#define portMAX_DELAY ((TickType_t)0xffffffffu)
#define tskIDLE_PRIORITY 0u
#define pdMS_TO_TICKS(ms) ((TickType_t)(ms))
SemaphoreHandle_t xSemaphoreCreateMutex(void);
int xSemaphoreTake(SemaphoreHandle_t s, TickType_t wait);
int xSemaphoreGive(SemaphoreHandle_t s);
void vTaskDelay(TickType_t ticks);
int xTaskCreate(TaskFunction_t fn, const char *name, uint32_t stack, void *arg, unsigned priority, TaskHandle_t *handle);

/* esp_event, esp_netif, esp_netif_sntp, esp_wifi */
typedef const char *esp_event_base_t;
typedef void (*esp_event_handler_t)(void *arg, esp_event_base_t base, int32_t id, void *data);
extern esp_event_base_t WIFI_EVENT, IP_EVENT;
#define ESP_EVENT_ANY_ID -1
enum { WIFI_EVENT_STA_START = 2, WIFI_EVENT_STA_DISCONNECTED = 5 };
enum { IP_EVENT_STA_GOT_IP = 0 };
esp_err_t esp_event_loop_create_default(void);
esp_err_t esp_event_handler_register(esp_event_base_t base, int32_t id, esp_event_handler_t handler, void *arg);
esp_err_t esp_netif_init(void);
void *esp_netif_create_default_wifi_sta(void);
struct timeval;
typedef void (*esp_sntp_time_cb_t)(struct timeval *tv);
typedef struct { const char *server; esp_sntp_time_cb_t sync_cb; } esp_sntp_config_t;
#define ESP_NETIF_SNTP_DEFAULT_CONFIG(s) {.server = (s), .sync_cb = 0}
esp_err_t esp_netif_sntp_init(const esp_sntp_config_t *config);
typedef struct { int unused; } wifi_init_config_t;
#define WIFI_INIT_CONFIG_DEFAULT() {0}
typedef enum { WIFI_AUTH_OPEN, WIFI_AUTH_WPA2_PSK = 3 } wifi_auth_mode_t;
typedef struct { uint8_t ssid[32], password[64]; struct { wifi_auth_mode_t authmode; } threshold; } wifi_sta_config_t;
typedef union { wifi_sta_config_t sta; } wifi_config_t;
typedef enum { WIFI_MODE_STA = 1 } wifi_mode_t;
typedef enum { WIFI_IF_STA } wifi_interface_t;
esp_err_t esp_wifi_init(const wifi_init_config_t *config);
esp_err_t esp_wifi_set_mode(wifi_mode_t mode);
esp_err_t esp_wifi_set_config(wifi_interface_t interface, wifi_config_t *conf);
esp_err_t esp_wifi_start(void);
esp_err_t esp_wifi_stop(void);
esp_err_t esp_wifi_connect(void);
size_t strlcpy(char *dst, const char *src, size_t size);     /* newlib has it */

/* esp_http_client.h, esp_crt_bundle.h */
typedef struct esp_http_client *esp_http_client_handle_t;
typedef enum { HTTP_METHOD_GET, HTTP_METHOD_POST } esp_http_client_method_t;
typedef struct { const char *url; esp_http_client_method_t method; int timeout_ms; esp_err_t (*crt_bundle_attach)(void *conf); } esp_http_client_config_t;
esp_err_t esp_crt_bundle_attach(void *conf);
esp_http_client_handle_t esp_http_client_init(const esp_http_client_config_t *config);
esp_err_t esp_http_client_set_header(esp_http_client_handle_t client, const char *key, const char *value);
esp_err_t esp_http_client_open(esp_http_client_handle_t client, int write_len);
int esp_http_client_write(esp_http_client_handle_t client, const char *buffer, int len);
int64_t esp_http_client_fetch_headers(esp_http_client_handle_t client);
int esp_http_client_get_status_code(esp_http_client_handle_t client);
int esp_http_client_read_response(esp_http_client_handle_t client, char *buffer, int len);
esp_err_t esp_http_client_cleanup(esp_http_client_handle_t client);

/* esp_https_server.h */
typedef void *httpd_handle_t;
typedef enum { HTTP_GET = 1, HTTP_POST = 3, HTTP_PUT = 4 } httpd_method_t;
typedef struct httpd_req { int method; const char *uri; size_t content_len; } httpd_req_t;
typedef struct { const char *uri; httpd_method_t method; esp_err_t (*handler)(httpd_req_t *r); } httpd_uri_t;
typedef bool (*httpd_uri_match_func_t)(const char *reference_uri, const char *uri_to_match, size_t match_upto);
bool httpd_uri_match_wildcard(const char *reference_uri, const char *uri_to_match, size_t match_upto);
typedef struct { httpd_uri_match_func_t uri_match_fn; uint16_t max_uri_handlers; unsigned task_priority; } httpd_config_t;
typedef struct { httpd_config_t httpd; const uint8_t *servercert; size_t servercert_len; const uint8_t *prvtkey_pem; size_t prvtkey_len; uint16_t port_secure; } httpd_ssl_config_t;
#define HTTPD_SSL_CONFIG_DEFAULT() {{0, 8, 5}, 0, 0, 0, 0, 443}
typedef enum { HTTPD_400_BAD_REQUEST = 400 } httpd_err_code_t;
esp_err_t httpd_ssl_start(httpd_handle_t *handle, httpd_ssl_config_t *config);
esp_err_t httpd_register_uri_handler(httpd_handle_t handle, const httpd_uri_t *uri_handler);
int httpd_req_recv(httpd_req_t *r, char *buf, size_t buf_len);
esp_err_t httpd_req_get_hdr_value_str(httpd_req_t *r, const char *field, char *val, size_t val_size);
esp_err_t httpd_resp_set_status(httpd_req_t *r, const char *status);
esp_err_t httpd_resp_set_type(httpd_req_t *r, const char *type);
esp_err_t httpd_resp_set_hdr(httpd_req_t *r, const char *field, const char *value);
esp_err_t httpd_resp_send(httpd_req_t *r, const char *buf, ssize_t buf_len);
esp_err_t httpd_resp_send_err(httpd_req_t *req, httpd_err_code_t error, const char *msg);
int httpd_req_to_sockfd(httpd_req_t *r);
const char *http_method_str(int m);

/* mdns.h */
typedef struct { const char *key; const char *value; } mdns_txt_item_t;
esp_err_t mdns_init(void);
esp_err_t mdns_hostname_set(const char *hostname);
esp_err_t mdns_instance_name_set(const char *instance_name);
esp_err_t mdns_service_add(const char *instance_name, const char *service_type, const char *proto, uint16_t port, mdns_txt_item_t txt[], size_t num_items);
#endif
