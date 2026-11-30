// garden-node-m0: M0 bench proof firmware (charter 03, D-01 native firmware).
//
// Board:   Espressif ESP32-DevKitC-32E, Arduino-ESP32 core.
// Sensors: Adafruit VEML7700 (light) and Adafruit SHT41 (temperature, humidity)
//          on I2C, SDA = GPIO21, SCL = GPIO22 (docs/wiring/wiring-table.md).
// Link:    USB serial at 115200 baud. M0 is wired; Wi-Fi, MQTT and the
//          600 s buffer (FR-003) come in M1.
//
// Output: one JSON line per channel per second (FR-002):
//   {"t":12000,"seq":36,"ch":"illuminance","v":312.500}
// t is milliseconds since boot, seq counts every line sent. Lines that start
// with '#' are status messages; host/bridge.py ignores them.
//
// Libraries (Arduino Library Manager): "Adafruit VEML7700 Library",
// "Adafruit SHT4x Library" (each pulls in Adafruit BusIO and Unified Sensor).
//
// Not compiled yet: the build tools could not be downloaded in the session
// that wrote this. First job when the board arrives: compile and upload.

#include <Wire.h>
#include <Adafruit_VEML7700.h>
#include <Adafruit_SHT4x.h>

static const int PIN_SDA = 21;
static const int PIN_SCL = 22;
static const uint32_t PERIOD_MS = 1000;

Adafruit_VEML7700 veml;
Adafruit_SHT4x sht4;
bool vemlOk = false;
bool shtOk = false;
uint32_t seq = 0;
uint32_t nextMs = 0;

void emit(uint32_t t, const char *ch, float v) {
  Serial.printf("{\"t\":%lu,\"seq\":%lu,\"ch\":\"%s\",\"v\":%.3f}\n",
                (unsigned long)t, (unsigned long)seq++, ch, v);
}

void setup() {
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL);
  vemlOk = veml.begin();
  shtOk = sht4.begin();
  if (shtOk) {
    sht4.setPrecision(SHT4X_HIGH_PRECISION);
    sht4.setHeater(SHT4X_NO_HEATER);
  }
  Serial.printf("# garden-node-m0 started: light %s, temp/humidity %s\n",
                vemlOk ? "ok" : "MISSING", shtOk ? "ok" : "MISSING");
  nextMs = millis();
}

void loop() {
  uint32_t now = millis();
  if ((int32_t)(now - nextMs) < 0) return;  // wrap-safe 1 s schedule
  nextMs += PERIOD_MS;

  if (vemlOk) emit(now, "illuminance", veml.readLux(VEML_LUX_AUTO));

  sensors_event_t humidity, temp;
  if (shtOk && sht4.getEvent(&humidity, &temp)) {
    emit(now, "air_temperature", temp.temperature);
    emit(now, "relative_humidity", humidity.relative_humidity);
  }
}
