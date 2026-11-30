"""M0 bridge: node serial lines -> log -> mapper -> OSC to the synthesizer.

Live, from the bench node on USB (needs the ``pyserial`` package)::

    python bridge.py --port /dev/ttyUSB0 --preset ../presets/m0-bench.toml --log ../data/m0.csv

Before hardware, play the synthetic day through the same path, 60x faster::

    python bridge.py --synthetic --speed 60 --preset ../presets/m0-bench.toml

Or play a simulated weather day (weather_day.py) or any logged CSV, 480x (24 h in 180 s)::

    python bridge.py --replay ../data/sim/june.csv --speed 480 --preset ../presets/m0-bench.toml

Messages go to OSC ``/garden/<voice>/<target>`` on 127.0.0.1:57120, the port
SuperCollider's language listens on by default (synth/supercollider/).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from typing import Iterable, Iterator, TextIO

import synthetic_day
from mapper.config import load
from mapper.engine import Mapper
from mapper.osc import OscSender

LOG_HEADER = ["node_ts", "recv_ts", "seq", "channel", "value"]


def parse_line(line: str) -> tuple[float, int, str, float] | None:
    """Parse one node line into ``(node_ts_s, seq, channel, value)``.

    Returns ``None`` for status lines (starting with '#'), blank lines and
    anything malformed, so a half-written line after a reset never stops the run.
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    try:
        d = json.loads(line)
        return float(d["t"]) / 1000.0, int(d["seq"]), str(d["ch"]), float(d["v"])
    except (ValueError, KeyError, TypeError):
        return None


def run(lines: Iterable[str], mapper: Mapper, send, log: TextIO | None = None,
        clock=time.time) -> dict:
    """Feed node lines through the mapper; call ``send(message)`` for each output.

    Logs every parsed sample with node and receive timestamps (GSN-FR-010).
    Returns counts for a summary.
    """
    writer = csv.writer(log) if log else None
    if writer:
        writer.writerow(LOG_HEADER)
    stats = {"samples": 0, "skipped": 0, "messages": 0}
    for line in lines:
        s = parse_line(line)
        if s is None:
            stats["skipped"] += bool(line.strip()) and not line.lstrip().startswith("#")
            continue
        t, seq, ch, v = s
        stats["samples"] += 1
        if writer:
            writer.writerow([t, round(clock(), 3), seq, ch, v])
        for m in mapper.process(t, ch, v):
            send(m)
            stats["messages"] += 1
    return stats


def paced_lines(rows: Iterable[tuple[float, int, str, float]], speed: float,
                sleep=time.sleep) -> Iterator[str]:
    """``(node_ts, seq, channel, value)`` rows as node lines, paced at ``speed`` times real time."""
    last_t = None
    for t, seq, ch, v in rows:
        if last_t is not None and t > last_t and speed > 0:
            sleep((t - last_t) / speed)
        last_t = t
        yield json.dumps({"t": int(t * 1000), "seq": seq, "ch": ch, "v": v})


def synthetic_lines(speed: float, seed: int = 1, sleep=time.sleep) -> Iterator[str]:
    """The synthetic day as node lines, paced at ``speed`` times real time."""
    rows = ((t, seq, ch, v) for seq, (t, ch, v) in enumerate(synthetic_day.iter_samples(seed=seed)))
    return paced_lines(rows, speed, sleep)


def csv_lines(path: str, speed: float, sleep=time.sleep) -> Iterator[str]:
    """A ``node_ts,seq,channel,value`` CSV (a log or a weather_day.py day) as node lines."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = ((float(r["node_ts"]), int(r["seq"]), r["channel"], float(r["value"]))
                for r in csv.DictReader(f))
        yield from paced_lines(rows, speed, sleep)


def serial_lines(port: str, baud: int) -> Iterator[str]:
    try:
        import serial  # pyserial
    except ImportError:
        sys.exit("Live mode needs pyserial: python -m pip install pyserial")
    with serial.Serial(port, baud, timeout=5) as ser:
        while True:
            yield ser.readline().decode("utf-8", errors="replace")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Node serial -> mapper -> OSC")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="serial port of the node, e.g. /dev/ttyUSB0 or COM3; '-' reads stdin")
    src.add_argument("--synthetic", action="store_true", help="play the synthetic day instead")
    src.add_argument("--replay", metavar="CSV", help="play a sample CSV, e.g. from weather_day.py")
    p.add_argument("--speed", type=float, default=60.0, help="synthetic or replay playback speed (default 60x)")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--preset", required=True)
    p.add_argument("--osc", default="127.0.0.1:57120", help="host:port of the synthesizer")
    p.add_argument("--log", help="CSV file to log samples to")
    a = p.parse_args(argv)

    host, port = a.osc.rsplit(":", 1)
    sender = OscSender(host, int(port))
    if a.synthetic:
        lines = synthetic_lines(a.speed)
    elif a.replay:
        lines = csv_lines(a.replay, a.speed)
    elif a.port == "-":
        lines = sys.stdin
    else:
        lines = serial_lines(a.port, a.baud)
    log = open(a.log, "w", newline="", encoding="utf-8") if a.log else None
    try:
        stats = run(lines, Mapper(load(a.preset)), sender.send, log)
    except KeyboardInterrupt:
        stats = None
    finally:
        if log:
            log.close()
        sender.close()
    if stats:
        print(f"{stats['samples']} samples, {stats['messages']} OSC messages, {stats['skipped']} bad lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
