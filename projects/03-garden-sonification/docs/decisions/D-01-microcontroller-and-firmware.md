# D-01 Microcontroller and firmware framework

- **Status:** Accepted (2026-11-30). Option (a).
- **Charter:** section 7. Affects GSN-FR-001 to FR-005, NFR-002.

## Options

| Option | What it means | For | Against |
|---|---|---|---|
| (a) Native firmware | Write the node firmware directly (C/C++ or similar) against the board's SDK. | Full control of timing, buffering (FR-003) and power. Learning value. | Slower to first data. You write reconnect, buffering and MQTT handling yourself. |
| (b) Declarative firmware framework with built-in MQTT | Describe sensors and MQTT topics in a config file; the framework builds the firmware. | Fastest route to M0/M1 data. Reconnect and MQTT come built in. | Less control. The 600 s buffer (FR-003) and the sequence numbers (FR-002) may need custom code anyway; check before choosing. |

## Questions to answer before deciding

- Does the option meet FR-003 (buffer at least 600 s and deliver it on reconnect) without custom work?
- Does it give per-sample timestamps and sequence numbers (FR-002)?
- The board chosen here fixes the pin numbers in [the wiring table](../wiring/wiring-table.md).

## Decision

**(a) Native firmware.** Morgan chose it in the project thread on 2026-11-30, following Claude's recommendation.

- **Why:** FR-002 (timestamps and sequence numbers) and FR-003 (600 s buffer, delivered on reconnect) are core to O-1's 99% target. In native firmware they are plain code that can be unit-tested, like the mapper. A declarative framework would need custom code for both.
- **Still open:** the exact board and toolchain (for example the Arduino framework), picked when the parts list is approved. That choice fills the pin numbers in [the wiring table](../wiring/wiring-table.md).
