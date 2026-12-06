// HEART Line v1 starter for Arduino. Template: heart/embeddedstandard/arduino/v1.2611.6
// SPDX-License-Identifier: Apache-2.0
//
// Sends short JSON lines on the USB serial port. The HEART bridge, or a HEART
// Gateway, turns them into HEART Basic:
//   python3 heart_bridge.py --serial /dev/ttyACM0   (after: stty -F /dev/ttyACM0 115200 raw)
// Works on any Arduino-compatible board (Uno, Nano, Mega, ESP32, ESP8266, RP2040).
// Change the lines marked CHANGE, and write checkMainFunction().
// Keep HEART out of the safety chain: it only watches and reports (API Standard 15).

#define HEART_TEMPLATE "heart/embeddedstandard/arduino/v1.2611.6"
#define SYSTEM_ID "org.example.my-device"  // CHANGE: reverse-DNS name under a domain you own
#define NAME "My Device"                   // CHANGE
#define VERSION "0.1.0"                    // CHANGE
#define INSTANCE "unit-1"                  // CHANGE: must not identify a person
const unsigned long PULSE_MS = 30000UL;
const int SENSOR_PIN = A0;                 // CHANGE: what your main job depends on

// CHANGE: return true while the product does its main job.
// This demo says the job has stopped if the sensor reads exactly 0 or 1023 (open or shorted).
bool checkMainFunction() {
  int v = analogRead(SENSOR_PIN);
  return v > 0 && v < 1023;
}

unsigned long sequence = 0, nextPulse = 0;
bool wasWorking = true;

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}
  Serial.print(F("{\"t\":\"card\",\"id\":\"" SYSTEM_ID "\",\"name\":\"" NAME "\",\"version\":\"" VERSION
                 "\",\"instance\":\"" INSTANCE "\",\"template\":\"" HEART_TEMPLATE "\",\"interval\":"));
  Serial.print(PULSE_MS / 1000);
  Serial.println(F("}"));
}

void loop() {
  // Your product's own work goes here. HEART only needs a moment every PULSE_MS.
  if ((long)(millis() - nextPulse) < 0) return;
  nextPulse = millis() + PULSE_MS;
  bool working = checkMainFunction();
  sequence++;
  if (working != wasWorking) {
    Serial.println(working ? F("{\"t\":\"resolved\",\"code\":\"system.main-function-lost\"}")
                           : F("{\"t\":\"alert\",\"code\":\"system.main-function-lost\",\"severity\":\"critical\"}"));
    wasWorking = working;
  }
  Serial.print(F("{\"t\":\"pulse\",\"seq\":"));
  Serial.print(sequence);
  Serial.println(working ? F(",\"status\":\"healthy\"}") : F(",\"status\":\"failing\"}"));
}
