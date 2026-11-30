"""Scale quantizer (GSN-FR-013).

Snaps a continuous pitch, in MIDI note numbers (60 = middle C), to the
nearest note of a scale in a key. Ties go to the lower note so the result
never depends on float noise in an unpredictable direction.
"""

from __future__ import annotations

import math

# Semitone offsets from the tonic.
SCALES: dict[str, tuple[int, ...]] = {
    "chromatic": tuple(range(12)),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "natural_minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "major_pentatonic": (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
    "whole_tone": (0, 2, 4, 6, 8, 10),
}

_NOTE_NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def key_to_pitch_class(key: str) -> int:
    """'C' -> 0, 'F#' -> 6, 'Bb' -> 10. Accepts one sharp (#) or flat (b)."""
    if not key or key[0].upper() not in _NOTE_NAMES or len(key) > 2:
        raise ValueError(f"unknown key {key!r}")
    pc = _NOTE_NAMES[key[0].upper()]
    if len(key) == 2:
        if key[1] == "#":
            pc += 1
        elif key[1] == "b":
            pc -= 1
        else:
            raise ValueError(f"unknown key {key!r}")
    return pc % 12


class Quantizer:
    """Quantize to ``scale`` in ``key``, clamped to MIDI notes ``low``..``high``."""

    def __init__(self, key: str = "C", scale: str = "major", low: int = 0, high: int = 127):
        if scale not in SCALES:
            raise ValueError(f"unknown scale {scale!r}; expected one of {sorted(SCALES)}")
        if not 0 <= low <= high <= 127:
            raise ValueError("note limits must satisfy 0 <= low <= high <= 127")
        tonic = key_to_pitch_class(key)
        self.key, self.scale = key, scale
        self.pitch_classes = frozenset((tonic + s) % 12 for s in SCALES[scale])
        self.notes = [n for n in range(low, high + 1) if n % 12 in self.pitch_classes]
        if not self.notes:
            raise ValueError(f"no {key} {scale} notes between {low} and {high}")

    def __call__(self, pitch: float) -> int:
        if not math.isfinite(pitch):
            raise ValueError(f"pitch must be finite, got {pitch}")
        best = self.notes[0]
        for n in self.notes:  # ascending, so the first of two equal distances wins
            if abs(n - pitch) < abs(best - pitch):
                best = n
        return best
