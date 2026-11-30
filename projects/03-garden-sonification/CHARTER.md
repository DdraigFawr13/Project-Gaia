# Project Charter 03: Garden Sonification

| Field | Value |
|---|---|
| Document | 03-CHARTER-garden-sonification |
| Version | 0.1 (draft for review) |
| Date | 2026-11-28 |
| Owner | Morgan |
| Working title | `garden-voice` |
| Requirement prefix | `GSN` |
| Shortlist reference | E7 (rank 4 of 26) |

## 1. Summary

A sensor node in the garden measures soil moisture, light, temperature, and humidity. A mapping engine converts those signals into musical control data that drives a software synthesizer, live or as a time-compressed replay of a logged day. The outputs are a continuous generative soundtrack, a reusable dataset, and short audio-visual pieces.

## 2. Objectives and success criteria

| ID | Objective | Measure |
|---|---|---|
| O-1 | Reliable sensing | 7 consecutive days of outdoor data with at least 99% of expected samples present |
| O-2 | Responsive live sound | Sensor change to audible change in 500 ms or less |
| O-3 | Musical output | 3 mapping presets that the owner judges listenable for 10 minutes |
| O-4 | Day-in-minutes replay | A 24 h log rendered to a 180 s piece (480× time compression) |
| O-5 | Content | One published piece of 60 to 90 s with synchronized garden footage |

## 3. Scope

**In scope**
- One outdoor sensor node with 4 channels at v1.0.
- Wireless transport to an always-on host.
- Logging, a declarative mapping engine, MIDI and OSC output, replay.

**Out of scope for v1.0**
- Irrigation or any actuation in the garden.
- Multiple nodes (candidate for v1.1).
- Custom synthesizer development. An existing software synthesizer is used.
- Loudspeakers installed outdoors.

## 4. Requirements

### 4.1 Functional: sensing node

- **GSN-FR-001:** The node **shall** measure volumetric soil moisture (capacitive probe), illuminance in lux, air temperature in °C, and relative humidity in %.
- **GSN-FR-002:** The node **shall** publish each channel once per second with a timestamp and a sequence number.
- **GSN-FR-003:** The node **shall** reconnect automatically after loss of wireless link and **shall** buffer at least 600 s of samples for delivery on reconnection.
- **GSN-FR-004:** The node **shall** report its supply voltage and link signal strength once per minute.
- **GSN-FR-005:** Soil-moisture readings **shall** be calibrated at two points (dry probe in air, probe in saturated soil) and reported as 0 to 100%.

### 4.2 Functional: host

- **GSN-FR-010:** The host **shall** log every received sample to persistent storage with its node timestamp and its receive timestamp.
- **GSN-FR-011:** The mapping engine **shall** read its configuration from a declarative file that defines, per voice: source channel, transform, target parameter, range, and scale.
- **GSN-FR-012:** The mapping engine **shall** provide these transforms: linear scaling, logarithmic scaling, rate of change over a configurable window, threshold event, and smoothing with a configurable time constant.
- **GSN-FR-013:** The mapping engine **shall** quantize pitch outputs to a configurable musical scale and key.
- **GSN-FR-014:** The mapping engine **shall** emit MIDI and OSC messages.
- **GSN-FR-015:** The mapping engine **shall** run in two modes: live, from the incoming stream, and replay, from a log at a configurable time-compression factor from 1× to 1,000×.
- **GSN-FR-016:** Replay of the same log with the same configuration **shall** produce an identical message sequence.
- **GSN-FR-017:** The system **shall** flag a channel as stale if no sample arrives for 10 s and **shall** hold or fade the affected voices per configuration.

### 4.3 Non-functional

- **GSN-NFR-001:** End-to-end latency from a sensor step change to the emitted control message **shall** be 500 ms or less in live mode, excluding the 1 s sample period.
- **GSN-NFR-002:** The node **shall** operate from −5 °C to +50 °C ambient.
- **GSN-NFR-003:** Logged data **shall** be exportable as CSV with one row per sample.
- **GSN-NFR-004:** Mapping logic **shall** have unit tests for every transform in FR-012 and for scale quantization.

### 4.4 Safety and compliance

- **GSN-SR-001:** All outdoor electronics **shall** operate at 24 VDC or below from a listed, isolated supply.
- **GSN-SR-002:** The node enclosure **shall** be rated IP65 or better per IEC 60529, with cable glands on the underside and a drip loop on every cable.
- **GSN-SR-003:** Any outdoor mains receptacle feeding the supply **shall** be GFCI-protected per NEC 210.8 and fitted with an in-use weatherproof cover.
- **GSN-SR-004:** If a lithium battery is used, it **shall** have a protection circuit or battery management system, a fused output, and shading from direct sun.
- **GSN-SR-005:** No cable **shall** be buried without conduit rated for the purpose, and no mains conductor **shall** be buried under this project.
- **GSN-SR-006:** The system **shall not** record audio or video of neighboring properties.
- **GSN-SR-007:** Published pieces **shall** use only self-generated sound or properly licensed synthesizer presets and samples.

## 5. Technical approach

```
sensor node ──wireless──> message broker ──> logger ──> log store
(microcontroller)              │                           │
                               ▼ live                      ▼ replay
                          mapping engine <──────────────────┘
                               │ MIDI / OSC
                               ▼
                      software synthesizer ──> audio recording
```

- **Why rate of change matters:** soil moisture and temperature move slowly, so a direct value-to-pitch mapping sounds static. Mapping the derivative produces events at watering, sunrise, and cloud passage. This is the same reason a trend display is more informative than a single process value.
- **Why replay is deterministic (FR-016):** a logged day becomes a composition that can be re-rendered with different presets, which separates data collection from sound design.
- **Proposed stack:** a wireless microcontroller, MQTT transport, a Python mapping engine, SQLite or CSV logging, and any synthesizer that accepts MIDI or OSC. See section 7.

## 6. Repository structure

```
projects/03-garden-sonification/
├── CHARTER.md
├── docs/{decisions,log,traceability.md,wiring/}
├── firmware/            # node firmware
├── host/
│   ├── logger/
│   ├── mapper/          # transforms, scale quantizer, MIDI and OSC output
│   └── tests/
├── presets/             # mapping configuration files
├── data/                # sample logs (small), pointers to full logs
└── pieces/              # rendered audio, video project notes
```

## 7. Open decisions

| ID | Decision | Options | Due |
|---|---|---|---|
| D-01 | Microcontroller and firmware framework | (a) Native firmware. (b) A declarative firmware framework with built-in MQTT. Tradeoff: control and learning versus speed to first data | M0 |
| D-02 | Host | (a) Existing always-on computer. (b) Dedicated single-board computer. Tradeoff: zero cost versus isolation and portability | M1 |
| D-03 | Synthesizer | (a) A code-based synthesis environment. (b) A plug-in host with commercial or free instruments. Tradeoff: full control and reproducibility versus sound quality per hour invested | M0 |
| D-04 | Power | (a) Low-voltage cable from a GFCI-protected receptacle. (b) Solar panel with battery. Tradeoff: reliability versus placement freedom and SR-004 obligations | M3 |
| D-05 | Channels for v1.1 | Wind speed, rain, leaf wetness, plant touch (capacitive) | After M4 |

## 8. Milestones

| ID | Name | Acceptance criteria | Estimate |
|---|---|---|---|
| M0 | Bench proof | 2 sensors on a bench microcontroller drive 2 synthesizer voices over a wired link. D-01 and D-03 recorded | 1 weekend |
| M1 | Wireless node and logging | 4 channels published at 1 Hz. 48 h indoor log with at least 99% of samples. FR-001 to FR-005, FR-010 closed | 1 weekend |
| M2 | Mapping engine | All transforms with tests. 3 presets. Replay mode with FR-016 verified by comparing two runs | 1 to 2 weekends |
| M3 | Outdoor installation | Enclosure, power per D-04, safety requirements inspected and photographed. 7-day outdoor log meeting O-1 | 1 weekend plus 7 days |
| M4 | First piece | 24 h replay rendered to 180 s. One 60 to 90 s piece published with footage | 1 weekend |

## 9. Budget

| Item | Estimate |
|---|---|
| Microcontroller with wireless | US$8 to 20 |
| Capacitive soil probe, lux sensor, temperature and humidity sensor | US$15 to 35 |
| IP65 enclosure, glands, cable, connectors | US$15 to 35 |
| Low-voltage supply | US$8 to 15 |
| Optional solar panel, battery, charge controller | US$25 to 50 |
| **Total** | **US$46 to 155** |

## 10. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Output sounds static or random | O-3 not met | Rate-of-change and threshold-event transforms, scale quantization, replay for fast iteration |
| Capacitive probe corrosion or drift | Data quality degrades over weeks | Conformal coating on probe electronics, two-point recalibration at each milestone |
| Condensation in the enclosure | Sensor faults | Vent plug, desiccant, humidity sensor mounted outside the sealed volume under a radiation shield |
| Wireless dropouts at garden distance | Gaps in data | Buffering (FR-003), link strength reporting (FR-004), external antenna if needed |
| Direct sun on the temperature sensor | Readings several °C high | Radiation shield, north-side mounting |

## 11. Definition of done

- Every requirement in section 4 has evidence in `docs/traceability.md`: a test for software requirements, a measurement or dated inspection photo for hardware and safety requirements.
- The 7-day dataset and the first piece are archived with their preset files.

## 12. First-session tasks for Claude Code

1. Create the project folder structure in section 6.
2. Create decision stubs D-01 through D-05 with the options and tradeoffs listed.
3. Implement the mapping engine transforms and scale quantizer for M2 with unit tests (FR-011 to FR-013, NFR-004), driven by a synthetic 24 h dataset generator so that work can start before hardware arrives.
4. Produce a parts list with generic part descriptions and quantities for M0 and M1, and a wiring table (signal, pin function, voltage, connector).
5. Stop for owner review before any hardware purchase.
