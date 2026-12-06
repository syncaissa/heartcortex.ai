// HEART for IoT: a sensor that reports its health to HEART Hub with the light report.
// ESP32 with the Arduino core (2.x or 3.x): WiFiClientSecure and HTTPClient. SPDX-License-Identifier: Apache-2.0
// The rules: spec/HEART-Monitor-1.0.md, Sections 2 and 3 (hello), 5.4 (the light report) and 7 (sleeping).
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <esp_random.h>
#include <mbedtls/sha256.h>

const char *WIFI = "my-network", *PASSWORD = "my-password";
const char *HUB = "https://heartcortex.ai";
const uint32_t EVERY = 300;        // seconds between reports
const bool DEEP_SLEEP = true;      // sleep between reports, and say so (sleepSec), so the Hub does not count the silence
// The root certificate of your Hub's HTTPS, in PEM (see README.md: how to get it). Never use setInsecure():
// the device key travels in every report.
const char *HUB_ROOT_CA = R"(-----BEGIN CERTIFICATE-----
paste the root certificate here
-----END CERTIFICATE-----
)";

Preferences store;
String id, claim, key;

String hexOf(const uint8_t *b, size_t n) {
  String s;
  for (size_t i = 0; i < n; i++) { char h[3]; snprintf(h, sizeof h, "%02x", b[i]); s += h; }
  return s;
}

String sha(const String &text) {
  uint8_t out[32];
  mbedtls_sha256((const unsigned char *)text.c_str(), text.length(), out, 0);
  return hexOf(out, 32);
}

String randomHex(size_t n) {        // esp_random() is a true random source while Wi-Fi is on
  uint8_t b[32];
  esp_fill_random(b, n);
  return hexOf(b, n);
}

int post(const String &path, const String &body, const String &auth, String &answer) {
  WiFiClientSecure tls;
  tls.setCACert(HUB_ROOT_CA);
  HTTPClient http;
  if (!http.begin(tls, String(HUB) + path)) return 0;
  http.addHeader("Content-Type", "application/json");
  if (auth.length()) http.addHeader("Authorization", "Bearer " + auth);
  int status = http.POST(body);
  answer = status > 0 ? http.getString() : "";
  http.end();
  return status;
}

// The device ID, claim code and key: made once, kept in flash, and never sent; hello sends only their hashes.
void identity() {
  static const char *ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";   // claim codes use Crockford Base32
  store.begin("heart", false);
  id = store.getString("id"), claim = store.getString("claim"), key = store.getString("key");
  while (!store.getBool("known", false)) {
    if (id.isEmpty()) {
      uint8_t b[20];
      esp_fill_random(b, sizeof b);
      claim = "";
      for (int i = 0; i < 20; i++) claim += ALPHABET[b[i] & 31];
      id = randomHex(8), key = randomHex(32);
      store.putString("id", id), store.putString("claim", claim), store.putString("key", key);
    }
    String answer;
    int status = post("/v1/devices/" + id + "/hello", "{\"claimHash\":\"" + sha("heart-claim:" + claim) + "\",\"keyHash\":\"" +
                      sha(key) + "\",\"template\":\"heart/iot-examples/arduino-esp32/v1.2611\"}", "", answer);
    if (status == 409) id = "";                                   // the ID is taken: make new ones
    else if (status == 200 || status == 201) store.putBool("known", true);
    else delay(60000);
  }
  Serial.printf("HEART: register this device at %s/register?id=%s with claim code %s-%s-%s-%s\n", HUB, id.c_str(),
                claim.substring(0, 5).c_str(), claim.substring(5, 10).c_str(), claim.substring(10, 15).c_str(), claim.substring(15).c_str());
}

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI, PASSWORD);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  configTime(0, 0, "pool.ntp.org");                               // HTTPS needs the time to check certificates
  while (time(nullptr) < 1700000000) delay(200);
  identity();
}

void loop() {
  float celsius = temperatureRead();                              // your sensor here: this is the chip's own
  bool ok = celsius > -20 && celsius < 85;                        // the HEART's own check: a sensible reading?
  String report = String("{\"status\":\"") + (ok ? "healthy" : "degraded") + "\",\"figures\":{\"chip.celsius\":" + String(celsius, 1) + "}" +
                  (ok ? "" : ",\"alerts\":[{\"code\":\"sensors.out-of-range\",\"severity\":\"warning\"}]") +
                  (DEEP_SLEEP ? String(",\"sleepSec\":") + EVERY : String("")) + "}";
  String answer;
  int status = post("/v1/devices/" + id + "/report", report, key, answer);
  if (status == 404) { store.putBool("known", false); identity(); }   // the Hub forgot this ID: say hello again
  if (DEEP_SLEEP) { esp_sleep_enable_timer_wakeup(EVERY * 1000000ULL); esp_deep_sleep_start(); }
  int at = answer.indexOf("\"nextSec\":");
  uint32_t next = (status == 200 || status == 202 || status == 429) && at >= 0 ? answer.substring(at + 10).toInt() : EVERY;
  delay((next ? next : EVERY) * 1000UL);
}
