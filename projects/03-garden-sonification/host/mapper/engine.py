"""Mapping engine core: samples in, control messages out.

This is the transport-free core. MIDI and OSC output (GSN-FR-014), live and
replay modes (GSN-FR-015) and stale-channel handling (GSN-FR-017) wrap it
later. It is deterministic: the same samples in the same order give the same
messages, which is what GSN-FR-016 replay needs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .config import Voice


@dataclass(frozen=True)
class Message:
    t: float
    voice: str
    target: str
    value: float | int


class Mapper:
    def __init__(self, voices: list[Voice]):
        self.voices = voices
        self._by_source: dict[str, list[Voice]] = {}
        for v in voices:
            self._by_source.setdefault(v.source, []).append(v)
        self._last: dict[str, float | int] = {}

    def reset(self) -> None:
        for v in self.voices:
            v.reset()
        self._last.clear()

    def process(self, t: float, channel: str, value: float) -> list[Message]:
        """Feed one sample. Continuous voices emit only when their value changes."""
        out = []
        for v in self._by_source.get(channel, ()):
            y = v.step(t, value)
            if y is None:
                continue
            if not v.is_event and self._last.get(v.name) == y:
                continue
            self._last[v.name] = y
            out.append(Message(t, v.name, v.target, y))
        return out

    def run(self, samples: Iterable[tuple[float, str, float]]) -> list[Message]:
        """Process ``(t, channel, value)`` samples in order and return every message."""
        out = []
        for t, channel, value in samples:
            out.extend(self.process(t, channel, value))
        return out
