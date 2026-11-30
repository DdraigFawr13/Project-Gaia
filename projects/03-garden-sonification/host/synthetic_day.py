"""Synthetic garden-day generator, so mapping work can start before hardware.

Produces one sample per channel per second (the GSN-FR-002 rate) for a
plausible clear-ish day with passing clouds and one evening watering. The
numbers are made up to exercise the transforms, not measured: replace them with
a real log once M1 delivers one.

Output CSV (GSN-NFR-003, one row per sample)::

    node_ts,seq,channel,value

Usage (from ``host/``)::

    python synthetic_day.py --out ../data/synthetic-24h.csv --seed 1
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from typing import Iterable, Iterator

CHANNELS = ("soil_moisture", "illuminance", "air_temperature", "relative_humidity")
UNITS = {"soil_moisture": "%", "illuminance": "lux",
         "air_temperature": "°C", "relative_humidity": "%"}

SUNRISE_H, SUNSET_H = 6.5, 18.5
PEAK_LUX = 100_000.0
NIGHT_LUX = 0.2
T_MIN, T_MAX = 10.0, 24.0  # °C at about 06:00 and 15:00
WATERING_H = 19.0


def _clouds(rng: random.Random, duration_s: int) -> list[tuple[int, int, float]]:
    """Random cloud passages as (start_s, length_s, light kept 0..1)."""
    out, t = [], 0
    while True:
        t += rng.randint(600, 3600)
        if t >= duration_s:
            return out
        out.append((t, rng.randint(60, 600), rng.uniform(0.2, 0.6)))


def _cloud_factor(clouds, t: int) -> float:
    f = 1.0
    for start, length, keep in clouds:
        if start <= t < start + length:
            # Smooth edge over 30 s at each side.
            edge = min(t - start, start + length - t, 30) / 30
            f = min(f, 1.0 - (1.0 - keep) * edge)
    return f


def iter_samples(seed: int = 1, hours: float = 24.0, start_ts: float = 0.0
                 ) -> Iterator[tuple[float, str, float]]:
    """Yield ``(node_ts, channel, value)`` in time order, 1 Hz per channel."""
    # Separate generators, so a shorter run is an exact prefix of a longer one.
    rng = random.Random(seed)
    duration = int(hours * 3600)
    clouds = _clouds(random.Random(f"clouds-{seed}"), duration)
    soil = 38.0
    for s in range(duration):
        h = (s / 3600.0) % 24
        # Light: half-sine between sunrise and sunset, clouds cut it.
        if SUNRISE_H < h < SUNSET_H:
            sun = math.sin(math.pi * (h - SUNRISE_H) / (SUNSET_H - SUNRISE_H))
            lux = max(NIGHT_LUX, PEAK_LUX * sun * _cloud_factor(clouds, s))
        else:
            sun, lux = 0.0, NIGHT_LUX
        lux *= 1 + rng.gauss(0, 0.01)
        # Temperature: cosine with minimum at 06:00 and maximum at 15:00, plus noise.
        phase = (h - 6.0) / 9.0 if 6.0 <= h <= 15.0 else (
            1.0 + (h - 15.0) / 15.0 if h > 15.0 else 1.0 + (h + 9.0) / 15.0)
        temp = T_MIN + (T_MAX - T_MIN) * (1 - math.cos(math.pi * phase)) / 2
        temp += rng.gauss(0, 0.05)
        rh = min(98.0, max(20.0, 92.0 - 3.2 * (temp - T_MIN))) + rng.gauss(0, 0.3)
        # Soil: dries faster in sun; watering at 19:00 wets it over 3 min.
        soil -= (0.4 + 2.0 * sun) / 3600.0
        if WATERING_H * 3600 <= s < WATERING_H * 3600 + 180:
            soil += 25.0 / 180
        elif s >= WATERING_H * 3600 + 180:
            soil -= max(0.0, soil - 45.0) / 7200.0  # drains back towards field capacity
        t = start_ts + s
        yield t, "soil_moisture", round(min(100.0, max(0.0, soil + rng.gauss(0, 0.15))), 2)
        yield t, "illuminance", round(max(0.0, lux), 1)
        yield t, "air_temperature", round(temp, 2)
        yield t, "relative_humidity", round(min(100.0, max(0.0, rh)), 2)


def write_rows(path: str, rows: Iterable[tuple[float, int, str, float]]) -> int:
    """Write ``(node_ts, seq, channel, value)`` rows as the sample CSV; return the row count."""
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["node_ts", "seq", "channel", "value"])
        for n, row in enumerate(rows, start=1):
            w.writerow(row)
    return n


def write_csv(path: str, seed: int = 1, hours: float = 24.0, start_ts: float = 0.0) -> int:
    return write_rows(path, ((t, n, ch, v) for n, (t, ch, v)
                             in enumerate(iter_samples(seed, hours, start_ts), start=1)))


def read_csv(path: str) -> Iterator[tuple[float, str, float]]:
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yield float(row["node_ts"]), row["channel"], float(row["value"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--hours", type=float, default=24.0)
    a = p.parse_args()
    n = write_csv(a.out, a.seed, a.hours)
    print(f"wrote {n} samples to {a.out}")


if __name__ == "__main__":
    main()
