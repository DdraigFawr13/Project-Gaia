# 03 Garden sonification (`garden-voice`)

Garden sensors drive a software synthesizer, live or as a time-compressed replay of a logged day. Scope, requirements and milestones: [CHARTER.md](CHARTER.md).

## State (2026-11-30)

- Mapping core for M2 built and tested against synthetic data: transforms, scale quantizer, preset loader ([traceability](docs/traceability.md)).
- Decisions: [docs/decisions/](docs/decisions/). Accepted: D-01 native firmware, D-03 code-based synthesis, D-04 solar with battery. Open: D-02 host (due M1), D-05 v1.1 channels (after M4).
- M0/M1 [parts list](docs/wiring/parts-list.md) approved 2026-11-30, specific parts picked; Morgan buys. [Wiring table](docs/wiring/wiring-table.md) pin numbers follow the board choice.

## Run

Needs Python 3.11 or later; no packages to install. From `host/`:

```
python -m unittest discover -s tests -t .                       # tests (about 14 s)
python synthetic_day.py --out ../data/synthetic-24h.csv          # 345,600-row synthetic day
python -m mapper ../presets/example-garden-day.toml              # run a preset over the synthetic day
```

## Simulate weather days for tuning

`host/weather_day.py` makes realistic sensor days for a place and date, in the same CSV format the node log uses, so presets can be tuned before hardware. The sun path comes from the latitude, longitude and date; day types are `clear`, `passing` (clouds crossing the sun), `overcast`, `rain`, or `typical` (drawn from the climate's monthly odds), with optional watering times and lost-sample gaps. From `host/`:

```
python weather_day.py --lat 34.22 --lon -119.04 --utc-offset -7 --date 2027-06-21 --suite ../data/sim/june
python -m mapper ../presets/example-garden-day.toml ../data/sim/june/2027-06-21-passing.csv
python bridge.py --replay ../data/sim/june/2027-06-21-clear.csv --speed 480 --preset ../presets/m0-bench.toml   # hear 24 h in 3 min
python weather_day.py --lat 34.22 --lon -119.04 --date 2027-01-10 --day typical --days 7 --watering 07:00=10 --gaps 2 --out ../data/sim/week.csv
python fetch_normals.py --lat 34.22 --lon -119.04 --out ../presets/climate/home.toml   # optional, needs internet
```

`--suite` writes one day of each type plus a watered clear day. Without `--climate` it uses `presets/climate/camarillo-ca.toml`, built from published normals for Camarillo (sources in the file). `temperate-example.toml` is illustrative, not a real place. Use `--utc-offset -7` for summer dates (daylight saving); the default is −8. Constants marked `assumption` in `weather_day.py` (soil drying rate, cloud cooling, light efficacy) are plausible values, not measurements: fit them to the first real log after M1.

## Condition clips

`host/render_audio.py` renders short clips of what the garden would sound like under set conditions in Camarillo: a dry hot afternoon, a just-watered morning, a foggy dawn, a windy day, a stormy day and a clear night. Each scene simulates the day with `weather_day.py`, maps it with `presets/listening-demo.toml` and plays one to two hours of garden time in 30 seconds as ambient sound with no sustained drone: soft chord swells that come and go, sparse tones, the SuperCollider patch's bells, water plucks, wind chimes and reverb. It needs numpy (`python -m pip install numpy`). From `host/`:

```
python render_audio.py --out ../data/audio --mp3          # every scene; --scene NAME for one
```

The wind voices run on a simulated `wind_speed` channel: no node has a wind sensor yet (D-05). The clips are a sketch of the mapping, not the final sound.

## M0 bench proof

1. Install the [SuperCollider](https://supercollider.github.io/) IDE, open `synth/supercollider/garden-m0.scd` and run it (Ctrl+Enter inside the outer brackets).
2. Hear it before the hardware arrives, from `host/`: `python bridge.py --synthetic --speed 60 --preset ../presets/m0-bench.toml`
3. When the parts arrive: wire per [the wiring table](docs/wiring/wiring-table.md), open `firmware/garden-node-m0/` in the Arduino IDE with the ESP32 board package and the two Adafruit libraries named at the top of the sketch, upload, then run `python -m pip install pyserial` and `python bridge.py --port <serial port> --preset ../presets/m0-bench.toml --log ../data/m0.csv`.
4. Cover the light sensor (the drone's pitch falls) and breathe on the SHT41 (a bell rings and the drone brightens).

## Layout

| Folder | Holds |
|---|---|
| `docs/decisions/` | One file per open or settled decision |
| `docs/log/` | Dated work log |
| `docs/wiring/` | Parts list and wiring table |
| `firmware/` | Node firmware: `garden-node-m0/` is the bench sketch |
| `host/mapper/` | Transforms, scale quantizer, preset loader, engine, OSC output |
| `host/bridge.py` | Node serial, synthetic day or a replayed CSV into the mapper, out as OSC, with a CSV log |
| `host/weather_day.py`, `host/fetch_normals.py` | Weather-day simulator and the climate-file builder |
| `host/render_audio.py` | Condition clips (WAV/MP3) from simulated days, for listening before hardware |
| `presets/climate/` | Climate files (monthly normals) for the simulator |
| `synth/` | Synthesizer patches (SuperCollider) |
| `host/logger/` | Logger (M1) |
| `host/tests/` | Unit tests |
| `presets/` | Mapping configuration files (TOML) |
| `data/` | Small sample logs; generated CSVs are git-ignored |
| `pieces/` | Rendered audio and video notes |
