"""Signal transforms for the mapping engine (GSN-FR-012).

Each transform is a small stateful object with one method, ``step(t, x)``:

- ``t`` is the sample time in seconds (node timestamp; must not go backwards).
- ``x`` is the input value, or ``None`` when an earlier stage produced nothing.
- The return value is the output value, or ``None`` for "no output this step".

``None`` propagates down a chain, so a threshold that did not fire, or a
rate-of-change window that is not yet full, silences the voice for that step.
Transforms use only their inputs and their own state, so the same input
sequence always gives the same output sequence (needed for GSN-FR-016).
"""

from __future__ import annotations

import math
from collections import deque


class Transform:
    """Base class. Subclasses implement ``step``."""

    def step(self, t: float, x: float | None) -> float | None:  # pragma: no cover
        raise NotImplementedError

    def reset(self) -> None:
        """Forget all state. Stateless transforms need not override."""


def _check_range(lo: float, hi: float, name: str) -> None:
    if not (math.isfinite(lo) and math.isfinite(hi)) or lo == hi:
        raise ValueError(f"{name}: range must be two different finite numbers, got {lo}, {hi}")


class Linear(Transform):
    """Map [in_min, in_max] linearly onto [out_min, out_max], clamped by default."""

    def __init__(self, in_min: float, in_max: float, out_min: float = 0.0,
                 out_max: float = 1.0, clamp: bool = True):
        _check_range(in_min, in_max, "linear input")
        self.in_min, self.in_max = float(in_min), float(in_max)
        self.out_min, self.out_max = float(out_min), float(out_max)
        self.clamp = clamp

    def step(self, t, x):
        if x is None:
            return None
        u = (x - self.in_min) / (self.in_max - self.in_min)
        if self.clamp:
            u = min(1.0, max(0.0, u))
        return self.out_min + u * (self.out_max - self.out_min)


class Log(Transform):
    """Map [in_min, in_max] onto [out_min, out_max] on a log10 scale.

    Suited to illuminance, which spans about 1 lux at dusk to 100,000 lux in
    sun. Inputs at or below ``in_min`` map to ``out_min`` (clamped), so
    ``in_min`` must be greater than 0.
    """

    def __init__(self, in_min: float, in_max: float, out_min: float = 0.0,
                 out_max: float = 1.0, clamp: bool = True):
        _check_range(in_min, in_max, "log input")
        if in_min <= 0 or in_max <= 0:
            raise ValueError("log input range must be above 0")
        self.lo, self.hi = math.log10(in_min), math.log10(in_max)
        self.in_min = float(in_min)
        self.out_min, self.out_max = float(out_min), float(out_max)
        self.clamp = clamp

    def step(self, t, x):
        if x is None:
            return None
        u = (math.log10(max(x, self.in_min)) - self.lo) / (self.hi - self.lo)
        if self.clamp:
            u = min(1.0, max(0.0, u))
        return self.out_min + u * (self.out_max - self.out_min)


class RateOfChange(Transform):
    """Rate of change in input units per second over a window of ``window_s``.

    Output is ``(x_now - x_then) / (t_now - t_then)``, where ``x_then`` is the
    newest stored sample at least ``window_s`` old. Returns ``None`` until the
    history spans the window, so a voice stays silent at start-up rather than
    reacting to a half-filled window.
    """

    def __init__(self, window_s: float):
        if not window_s > 0:
            raise ValueError("rate_of_change window_s must be above 0")
        self.window_s = float(window_s)
        self.history: deque[tuple[float, float]] = deque()

    def reset(self):
        self.history.clear()

    def step(self, t, x):
        if x is None:
            return None
        self.history.append((t, x))
        # Drop samples older than needed, keeping the newest one that is
        # at least window_s old as the reference point.
        while len(self.history) >= 2 and t - self.history[1][0] >= self.window_s:
            self.history.popleft()
        t0, x0 = self.history[0]
        if t - t0 < self.window_s:
            return None
        return (x - x0) / (t - t0)


class Threshold(Transform):
    """Emit an event when the input crosses ``level``.

    - ``direction``: "rising", "falling" or "both".
    - ``hysteresis``: after an event, the input must come back past
      ``level -/+ hysteresis`` before the same direction can fire again. This
      stops a noisy signal sitting on the level from firing every sample.

    Output is 1.0 for a rising crossing, -1.0 for a falling one, else ``None``.
    The first sample only sets the state; it never fires.
    """

    def __init__(self, level: float, direction: str = "rising", hysteresis: float = 0.0):
        if direction not in ("rising", "falling", "both"):
            raise ValueError("threshold direction must be rising, falling or both")
        if hysteresis < 0:
            raise ValueError("threshold hysteresis must be 0 or more")
        self.level = float(level)
        self.direction = direction
        self.hysteresis = float(hysteresis)
        self.state: str | None = None  # "above" or "below"

    def reset(self):
        self.state = None

    def step(self, t, x):
        if x is None:
            return None
        if self.state is None:
            self.state = "above" if x >= self.level else "below"
            return None
        if self.state == "below" and x >= self.level + self.hysteresis:
            self.state = "above"
            return 1.0 if self.direction in ("rising", "both") else None
        if self.state == "above" and x <= self.level - self.hysteresis:
            self.state = "below"
            return -1.0 if self.direction in ("falling", "both") else None
        return None


class Smooth(Transform):
    """First-order low-pass filter with time constant ``tau_s`` seconds.

    ``y += (1 - exp(-dt / tau)) * (x - y)``. Using the real gap ``dt`` keeps
    the response the same when samples are late or missing, and makes a step
    input reach 63.2% of its final value after ``tau_s`` seconds. The first
    sample passes through unchanged.
    """

    def __init__(self, tau_s: float):
        if not tau_s > 0:
            raise ValueError("smooth tau_s must be above 0")
        self.tau_s = float(tau_s)
        self.y: float | None = None
        self.t: float | None = None

    def reset(self):
        self.y = self.t = None

    def step(self, t, x):
        if x is None:
            return None
        if self.y is None:
            self.y, self.t = float(x), t
            return self.y
        dt = t - self.t
        if dt < 0:
            raise ValueError(f"smooth: time went backwards ({self.t} -> {t})")
        self.y += (1.0 - math.exp(-dt / self.tau_s)) * (x - self.y)
        self.t = t
        return self.y


REGISTRY = {
    "linear": Linear,
    "log": Log,
    "rate_of_change": RateOfChange,
    "threshold": Threshold,
    "smooth": Smooth,
}


def build(spec: dict) -> Transform:
    """Build a transform from a config table such as ``{type = "smooth", tau_s = 30}``."""
    spec = dict(spec)
    kind = spec.pop("type", None)
    if kind not in REGISTRY:
        raise ValueError(f"unknown transform type {kind!r}; expected one of {sorted(REGISTRY)}")
    try:
        return REGISTRY[kind](**spec)
    except TypeError as e:
        raise ValueError(f"{kind}: {e}") from None


class Chain(Transform):
    """Apply transforms in order; ``None`` from any stage ends the step."""

    def __init__(self, stages: list[Transform]):
        self.stages = list(stages)

    def reset(self):
        for s in self.stages:
            s.reset()

    def step(self, t, x):
        for s in self.stages:
            x = s.step(t, x)
        return x
