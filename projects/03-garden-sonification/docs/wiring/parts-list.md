# Parts list: M0 and M1

Generic descriptions only. D-01 is native firmware. Morgan approved this list on 2026-11-30; specific parts and buy links come next. Morgan does the buying. Price ranges are the charter's own (section 9), not quotes.

## What each milestone needs

- **M0 Bench proof:** 2 sensors on a bench microcontroller, wired (USB) link to the host, 2 synthesizer voices. Morgan chose light and temperature/humidity (decisions form, 2026-11-30). Breathe on the humidity sensor or cover the light sensor to hear the mapping react.
- **M1 Wireless node and logging:** all 4 channels at 1 Hz over wireless, 48 h indoor log. Uses the same board as M0, so M0 parts carry over.

## List

| # | Part (generic) | Qty | Milestone | Requirement it serves | Must have | Charter budget line |
|---|---|---|---|---|---|---|
| 1 | Microcontroller development board with built-in Wi-Fi and USB | 1 | M0 | FR-001, FR-002, FR-003 | 3.3 V logic; at least 1 analog input (ADC); I2C; enough RAM to buffer 600 s of samples (FR-003, about 2,400 readings); USB for power and serial | US$8 to 20 |
| 2 | USB data cable for the board | 1 | M0 | M0 wired link | Data lines, not charge-only | (not listed) |
| 3 | Capacitive soil-moisture probe, analog output | 2 | M1 | FR-001, FR-005 | Capacitive, not resistive (resistive probes corrode); runs at 3.3 V; analog output that stays within the board's ADC input range. Second unit is a spare for the drift risk in charter section 10 | US$15 to 35 for all three sensor types |
| 4 | Digital ambient-light sensor with lux output, I2C | 1 | M0 | FR-001 | Reports lux; covers full sun (about 100,000 lux). Some common sensors top out near 65,000 lux; check the datasheet or plan a diffuser | (in line 3) |
| 5 | Digital temperature and relative-humidity sensor, I2C | 1 | M0 | FR-001, NFR-002 | Rated at least −5 to +50 °C; I2C address different from part 4 | (in line 3) |
| 6 | Solderless breadboard | 1 | M0 | bench wiring | Full or half size | (not listed) |
| 7 | Jumper wires, male-female and male-male | 1 set | M0 | bench wiring | About 20 of each | (not listed) |
| 8 | USB power adapter, 5 V | 1 | M1 | 48 h indoor log | From a listed maker; any phone charger of 1 A or more | (not listed) |
| 9 | Small pot of potting soil and a cup of water | 1 | M1 | FR-005 calibration | Two-point calibration: probe in air (dry), probe in saturated soil (wet) | none |

Not needed until M3 (outdoor): the IP65 enclosure, cable glands, outdoor cable and connectors, the low-voltage supply or solar kit (D-04), and the radiation shield for the temperature sensor. They stay off this list on purpose.

## Before buying

1. ~~Decide D-01~~ Done: native firmware.
2. Check parts 4 and 5 have different I2C addresses, or that one can change its address.
3. Check part 3's output range against part 1's ADC input range at 3.3 V supply.
4. ~~Owner review of this list.~~ Approved 2026-11-30.

## Specific parts (picked 2026-11-30)

Picked by Claude against the "Must have" column above. Specs are from the linked maker pages; prices were not checked, so compare against the charter budget when you buy. Any seller of the same part number works.

| # | Part | Why this one | Link |
|---|---|---|---|
| 1 | Espressif ESP32-DevKitC-32E (ESP32-WROOM-32E module) | Espressif's own board for the ESP32: Wi-Fi, 3.3 V logic, ADC, I2C, 520 KB RAM (ample for the 600 s buffer), USB. Best-documented pinout for native firmware with the Arduino framework | [Espressif product page](https://www.espressif.com/en/products/devkits/esp32-devkitc) · [Grid Connect](https://gridconnect.com/products/esp32-devkitc-32e-wroom-module-development-kit) |
| 3 | DFRobot Gravity SEN0193 capacitive soil moisture sensor (×2) | Runs at 3.3 to 5.5 V and outputs 0 to 3.0 V per its wiki, so it is safe on a 3.3 V ADC | [DFRobot](https://www.dfrobot.com/product-1385.html) · [wiki](https://wiki.dfrobot.com/Capacitive_Soil_Moisture_Sensor_SKU_SEN0193) |
| 4 | Adafruit VEML7700 lux sensor breakout (product 4162) | Measures 0 to about 120,000 lux, so it covers full sun; I2C address 0x10 | [Adafruit guide](https://learn.adafruit.com/adafruit-veml7700) · [Adafruit shop](https://www.adafruit.com/product/4162) |
| 5 | Adafruit SHT41 temperature and humidity breakout (product 5776) | Rated −40 to +125 °C, beyond NFR-002; I2C address 0x44, so no clash with part 4 | [Adafruit guide](https://learn.adafruit.com/adafruit-sht40-temperature-humidity-sensor/overview) · [DigiKey](https://www.digikey.ca/en/products/detail/adafruit-industries-llc/5776/21283805) |
| 2, 6, 7, 8 | USB cable (check the board's connector when it arrives), breadboard, jumper wires, 5 V USB adapter | Any brand | Any electronics shop |

The Adafruit breakouts come with header pins to solder for breadboard use, and also have STEMMA QT connectors if you prefer plug-in cables.

**Buy now for M0:** parts 1, 2, 4, 5, 6, 7. **Buy for M1** (can be the same order): parts 3 (×2) and 8.
