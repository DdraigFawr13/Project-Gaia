# Wiring table: M0 and M1

Pin *functions*, not pin numbers: numbers depend on the board chosen in [D-01](../decisions/D-01-microcontroller-and-firmware.md). Fill the "Board pin" column once it is chosen. Part numbers refer to the [parts list](parts-list.md).

All signals are 3.3 V logic. Power every sensor from the board's 3.3 V output so no sensor can drive a pin above 3.3 V.

| Signal | From | To (pin function) | Board pin | Voltage | Connector (bench) | Milestone |
|---|---|---|---|---|---|---|
| USB power and serial | Host USB port | Board USB | USB | 5 V in, regulated to 3.3 V on the board | USB cable (part 2) | M0 |
| Soil probe supply | Board 3.3 V out | Probe VCC | TBD | 3.3 V | Jumper wire, probe's 3-pin header | M0 |
| Soil probe ground | Board GND | Probe GND | TBD | 0 V | Jumper wire | M0 |
| Soil moisture (analog) | Probe AOUT | Analog input (ADC) | TBD | 0 to 3.3 V max; check the probe's real output range | Jumper wire | M0 |
| I2C clock (SCL) | Board | Light sensor SCL, temp/RH sensor SCL | TBD | 3.3 V | Breadboard bus row | M0 (light), M1 (temp/RH) |
| I2C data (SDA) | Board | Light sensor SDA, temp/RH sensor SDA | TBD | 3.3 V | Breadboard bus row | M0, M1 |
| Sensor supply | Board 3.3 V out | Light sensor VCC, temp/RH sensor VCC | TBD | 3.3 V | Breadboard power rail | M0, M1 |
| Sensor ground | Board GND | Light sensor GND, temp/RH sensor GND | TBD | 0 V | Breadboard ground rail | M0, M1 |
| Supply voltage report (FR-004) | Board supply rail via divider, or the board's internal measurement | Analog input (ADC) | TBD | Divided to below 3.3 V | On-board or 2 resistors | M1 |
| Link strength report (FR-004) | Radio | Firmware reads it | n/a | n/a | n/a | M1 |

## Notes

- I2C needs pull-up resistors on SCL and SDA. Most sensor breakout boards include them; if both boards do, the combined pull-up is still fine for a short bench bus.
- Keep the I2C wires short on the bench (under about 30 cm). Long outdoor I2C runs are an M3 question.
- The probe's analog output depends on its supply voltage, so FR-005 calibration must be done at the same supply voltage as use.
