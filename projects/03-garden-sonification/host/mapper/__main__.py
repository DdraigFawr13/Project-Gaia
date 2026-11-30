"""Run a preset over a sample log and print a message summary.

From ``host/``::

    python -m mapper ../presets/example-garden-day.toml            # synthetic day
    python -m mapper ../presets/example-garden-day.toml log.csv    # a CSV log
"""

import sys
from collections import Counter

import synthetic_day
from mapper.config import load
from mapper.engine import Mapper


def main(argv: list[str]) -> int:
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    samples = synthetic_day.read_csv(argv[1]) if len(argv) == 2 else synthetic_day.iter_samples()
    msgs = Mapper(load(argv[0])).run(samples)
    counts = Counter(m.voice for m in msgs)
    for name, n in sorted(counts.items()):
        first = next(m for m in msgs if m.voice == name)
        print(f"{name:20} {n:7d} messages, first at t={first.t:.0f} s")
    print(f"{'total':20} {len(msgs):7d}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
