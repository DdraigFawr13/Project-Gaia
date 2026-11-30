"""Declarative mapping configuration (GSN-FR-011).

A preset is a TOML file with one ``[[voice]]`` table per voice::

    [[voice]]
    name = "soil_drone"
    source = "soil_moisture"            # channel name, see synthetic_day.CHANNELS
    transforms = [                      # applied in order
      { type = "smooth", tau_s = 30 },
      { type = "linear", in_min = 0, in_max = 100 },
    ]
    target = "pitch"                    # "pitch" is quantized; anything else is passed through
    range = [43, 67]                    # the chain's 0..1 output is scaled onto this range
    scale = { key = "D", scale = "dorian" }   # pitch targets only, optional

The chain's last stage should produce 0..1 (``linear`` and ``log`` do by
default). The voice then scales it onto ``range`` and clamps it there. MIDI and
OSC addressing of targets (GSN-FR-014) is not built yet.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import transforms as tf
from .scale import Quantizer

PITCH = "pitch"
_VOICE_KEYS = {"name", "source", "transforms", "target", "range", "scale"}


@dataclass
class Voice:
    name: str
    source: str
    chain: tf.Chain
    target: str
    lo: float
    hi: float
    quantizer: Quantizer | None
    is_event: bool  # contains a threshold: every output is an event, never deduplicated

    def reset(self) -> None:
        self.chain.reset()

    def step(self, t: float, x: float) -> float | int | None:
        u = self.chain.step(t, x)
        if u is None:
            return None
        v = self.lo + u * (self.hi - self.lo)
        v = min(max(v, min(self.lo, self.hi)), max(self.lo, self.hi))
        return self.quantizer(v) if self.quantizer else v


def parse(data: dict) -> list[Voice]:
    voices_in = data.get("voice")
    if not isinstance(voices_in, list) or not voices_in:
        raise ValueError("config needs at least one [[voice]] table")
    voices, names = [], set()
    for i, v in enumerate(voices_in):
        where = f"voice {i + 1}"
        unknown = set(v) - _VOICE_KEYS
        if unknown:
            raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
        for key in ("name", "source", "transforms", "target", "range"):
            if key not in v:
                raise ValueError(f"{where}: missing {key!r}")
        name = v["name"]
        where = f"voice {name!r}"
        if name in names:
            raise ValueError(f"{where}: duplicate name")
        names.add(name)
        if not isinstance(v["transforms"], list) or not v["transforms"]:
            raise ValueError(f"{where}: transforms must be a non-empty list")
        try:
            stages = [tf.build(s) for s in v["transforms"]]
        except ValueError as e:
            raise ValueError(f"{where}: {e}") from None
        rng = v["range"]
        if not (isinstance(rng, list) and len(rng) == 2
                and all(isinstance(r, (int, float)) for r in rng)):
            raise ValueError(f"{where}: range must be [low, high]")
        quantizer = None
        if "scale" in v:
            if v["target"] != PITCH:
                raise ValueError(f"{where}: scale only applies to target 'pitch'")
            s = v["scale"]
            try:
                quantizer = Quantizer(s.get("key", "C"), s.get("scale", "major"),
                                      int(min(rng)), int(max(rng)))
            except ValueError as e:
                raise ValueError(f"{where}: {e}") from None
        voices.append(Voice(name, v["source"], tf.Chain(stages), v["target"],
                            float(rng[0]), float(rng[1]), quantizer,
                            any(isinstance(s, tf.Threshold) for s in stages)))
    return voices


def load(path: str | Path) -> list[Voice]:
    with open(path, "rb") as f:
        return parse(tomllib.load(f))
