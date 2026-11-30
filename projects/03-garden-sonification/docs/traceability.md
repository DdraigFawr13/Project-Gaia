# Traceability

Every requirement in [CHARTER.md](../CHARTER.md) section 4 needs evidence here before v1.0 is done (charter section 11): a test for software, a measurement or dated inspection photo for hardware and safety. Tests run from `host/` with `python -m unittest discover -s tests -t .`.

| Requirement | Status | Evidence |
|---|---|---|
| GSN-FR-001 to FR-005 | Not started | Needs hardware (M1) |
| GSN-FR-010 | Partial | `host/bridge.py` logs node and receive timestamps per sample (`test_osc_bridge.py` `test_lines_to_log_and_messages`). Persistent M1 logger still to build |
| GSN-FR-011 | Done for the engine core | `host/mapper/config.py`; `host/tests/test_config_engine.py` `ConfigTest`. MIDI/OSC addressing of targets waits on FR-014 |
| GSN-FR-012 | Done | `host/mapper/transforms.py`; `host/tests/test_transforms.py`: `LinearTest`, `LogTest`, `RateOfChangeTest`, `ThresholdTest`, `SmoothTest` |
| GSN-FR-013 | Done | `host/mapper/scale.py`; `host/tests/test_scale.py` |
| GSN-FR-014 | Partial | OSC: `host/mapper/osc.py`, `test_osc_bridge.py` `OscEncodeTest`. MIDI not built |
| GSN-FR-015 | Not started | Live and replay modes |
| GSN-FR-016 | Partial | Engine determinism: `test_config_engine.py` `test_synthetic_day_runs_are_identical`. Replay from a log still to build |
| GSN-FR-017 | Not started | Stale-channel handling |
| GSN-NFR-001 | Not started | Needs live mode and hardware |
| GSN-NFR-002 | Not started | Part rating in parts list; measurement at M3 |
| GSN-NFR-003 | Partial | CSV format used by `host/synthetic_day.py` (`test_csv_round_trip`) and `host/weather_day.py` (`test_weather_day.py` `ReplayTest`); the logger's export is still to build |
| GSN-NFR-004 | Done | One test class per FR-012 transform plus `test_scale.py`. Each test file was checked by planting a bug (7 bugs, all caught; see [log](log/2026-11-30.md)) |
| GSN-SR-001 to SR-007 | Not started | Inspections and photos at M3/M4 |
