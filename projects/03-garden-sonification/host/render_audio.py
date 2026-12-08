"""Render listenable audio clips of the garden under different conditions.

Each scene simulates a Camarillo day with ``weather_day``, runs it through the
mapper with a preset (default ``presets/listening-demo.toml``), and plays a
window of garden time, sped up, through a Python port of the SuperCollider
voices in ``synth/supercollider/garden-m0.scd`` (its sine bells), with no
sustained drone: soft chord swells that come and go, sparse tones, water
plucks, wind and reverb (Morgan asked for ambient, calm, no constant drone).

It is for hearing what the mapping does before hardware and before the
SuperCollider patch has been run; it is not the performance synth.

Needs numpy (the rest of ``host/`` is stdlib only). From ``host/``::

    python render_audio.py --out ../data/audio               # every scene, WAV
    python render_audio.py --scene night --seconds 20 --out /tmp/clips --mp3

Scenes adjust the simulator where it has no knob for the condition (see
``SCENES``): a dry offshore-wind day lowers the dew point, fog raises it and
dims the light, and the windy and stormy scenes add a simulated ``wind_speed`` channel,
which no M0/M1 node has (wind is a D-05 candidate).
"""

from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import wave
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

import weather_day as wd
from mapper.config import load
from mapper.engine import Mapper

SR = 44_100
CR = 1_000  # control rate, Hz
PRESET = Path(__file__).resolve().parent.parent / "presets" / "listening-demo.toml"
CAMARILLO = (34.2167, -119.04)


@dataclass(frozen=True)
class Scene:
    name: str
    title: str
    day: date
    kind: str
    start: str               # garden clock, HH:MM, window start
    hours: float             # garden time squeezed into the clip
    utc_offset: float = -7.0  # PDT; -8 for PST months
    soil_start: float = 35.0
    watering: tuple[tuple[str, float], ...] = ()
    mean_shift: float = 0.0  # extra °C on the day's mean temperature
    dew_shift: float = 0.0   # extra °C on the day's dew point
    lux_factor: float = 1.0  # extra dimming (fog)
    gust_sigma: tuple[float, float] | None = None
    wind: tuple[float, float] | None = None  # simulated wind: mean, gust sd (m/s)
    seed: int = 3


SCENES = {s.name: s for s in [
    Scene("dry-hot-afternoon", "Dry hot afternoon (Santa Ana-like, September)",
          date(2027, 9, 20), "clear", "13:00", 1.5, soil_start=22.0,
          mean_shift=6.0, dew_shift=-14.0),
    Scene("just-watered-morning", "Just-watered morning (May, 15 mm at 07:30)",
          date(2027, 5, 12), "clear", "07:20", 1.0, soil_start=24.0,
          watering=(("07:30", 15.0),)),
    Scene("foggy-cool-dawn", "Foggy cool dawn (June marine layer)",
          date(2027, 6, 18), "overcast", "05:00", 1.5, dew_shift=8.0,
          lux_factor=0.35),
    Scene("windy-day", "Windy day with passing clouds (March)",
          date(2027, 3, 16), "passing", "11:30", 1.0, gust_sigma=(0.6, 0.2),
          wind=(8.0, 3.0), seed=5),
    Scene("stormy-day", "Stormy day: rain showers and strong wind (January)",
          date(2027, 1, 14), "rain", "10:00", 2.0, utc_offset=-8.0,
          gust_sigma=(0.6, 0.3), wind=(11.0, 4.0), seed=7),
    Scene("night", "Clear night, 1 to 3 AM (August)",
          date(2027, 8, 10), "clear", "01:00", 2.0, soil_start=30.0),
]}


@contextmanager
def _tweaks(scene: Scene):
    """Temporarily shift the simulator's day-type constants for one scene."""
    saved = (dict(wd.MEAN_SHIFT_C), dict(wd.DEW_SHIFT_C), wd.GUST_SIGMA_C)
    wd.MEAN_SHIFT_C[scene.kind] += scene.mean_shift
    wd.DEW_SHIFT_C[scene.kind] += scene.dew_shift
    if scene.gust_sigma:
        wd.GUST_SIGMA_C = scene.gust_sigma
    try:
        yield
    finally:
        wd.MEAN_SHIFT_C.clear(); wd.MEAN_SHIFT_C.update(saved[0])
        wd.DEW_SHIFT_C.clear(); wd.DEW_SHIFT_C.update(saved[1])
        wd.GUST_SIGMA_C = saved[2]


def scene_samples(scene: Scene) -> tuple[list[tuple[float, str, float]], float, float]:
    """Samples from local midnight to the window's end, and the window (t0, t1)."""
    site = wd.Site(*CAMARILLO, scene.utc_offset)
    climate = wd.load_climate(wd.DEFAULT_CLIMATE)
    h, m = (int(x) for x in scene.start.split(":"))
    out: list[tuple[float, str, float]] = []
    wind_rng = random.Random(f"wind:{scene.seed}")
    wind = scene.wind[0] if scene.wind else 0.0
    a = math.exp(-1 / 20.0)
    with _tweaks(scene):
        rows = wd.simulate(site, climate, scene.day, [scene.kind], scene.seed,
                           scene.soil_start, {0: list(scene.watering)})
        t0 = t1 = None
        for ts, _, ch, v in rows:
            if t0 is None:
                t0 = ts + (h * 60 + m) * 60
                t1 = t0 + scene.hours * 3600
            if ts >= t1:
                break
            if ch == "illuminance":
                v *= scene.lux_factor
            out.append((ts, ch, v))
            if scene.wind and ch == wd.CHANNELS[-1]:  # once per second
                mean, sd = scene.wind
                wind = mean + a * (wind - mean) + sd * math.sqrt(1 - a * a) * wind_rng.gauss(0, 1)
                out.append((ts, "wind_speed", round(max(0.0, wind), 2)))
    return out, t0, t1


# ---------------------------------------------------------------- control

@dataclass
class Controls:
    """Per-voice mapper output inside the window, in clip seconds."""
    initial: dict[str, float] = field(default_factory=dict)
    changes: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    events: dict[str, list[float]] = field(default_factory=dict)


def controls(samples, t0: float, t1: float, seconds: float, preset=PRESET) -> Controls:
    voices = load(preset)
    events = {v.name for v in voices if v.is_event}
    c = Controls()
    speed = (t1 - t0) / seconds
    for msg in Mapper(voices).run(samples):
        if msg.t < t0:
            if msg.voice not in events:
                c.initial[msg.voice] = float(msg.value)
            continue
        at = (msg.t - t0) / speed
        if msg.voice in events:
            c.events.setdefault(msg.voice, []).append(at)
        else:
            c.changes.setdefault(msg.voice, []).append((at, float(msg.value)))
    return c


def _curve(c: Controls, voice: str, default: float, n: int, lag_s: float) -> np.ndarray:
    """Step function of a voice's value at the control rate, then a one-pole lag."""
    steps = [(0.0, c.initial.get(voice, default))] + c.changes.get(voice, [])
    x = np.empty(n)
    for (ta, va), (tb, _) in zip(steps, steps[1:] + [(n / CR, None)]):
        x[int(ta * CR):int(tb * CR)] = va
    if lag_s > 0:
        k = 1 - math.exp(-1 / (lag_s * CR))
        y, out = x[0], np.empty(n)
        for i, v in enumerate(x):
            y += k * (v - y)
            out[i] = y
        x = out
    return x


def _audio(ctrl: np.ndarray, n: int) -> np.ndarray:
    return np.interp(np.arange(n) / SR, np.arange(len(ctrl)) / CR, ctrl)


# ---------------------------------------------------------------- synthesis

def midicps(m):
    return 440.0 * 2 ** ((np.asarray(m) - 69) / 12)


def swell(out: np.ndarray, at: float, dur: float, tones, amp: float, det: float,
          pan: float, rng: np.random.Generator) -> None:
    """A soft chord that fades in and out again (sin² envelope), detuned L/R."""
    i0 = int(at * SR)
    n = min(int(dur * SR), len(out) - i0)
    if n <= 0:
        return
    t = np.arange(n) / SR
    env = np.sin(np.pi * t / (n / SR)) ** 2 * amp
    for ch, sign in enumerate((-1, 1)):
        g = math.cos((pan + 1) * math.pi / 4) if ch == 0 else math.sin((pan + 1) * math.pi / 4)
        sig = sum(w * np.sin(2 * np.pi * f * (1 + sign * det / 2) * t + rng.uniform(0, 6.3))
                  for f, w in tones)
        out[i0:i0 + n, ch] += sig * env * g * 1.4


def bell(out: np.ndarray, at: float, freq: float, amp: float, pan: float,
         decay: float = 4.0, partials=((1, 1), (2.01, 0.4), (3.03, 0.2))) -> None:
    """The patch's gardenBell: three sine partials, percussive envelope."""
    i0 = int(at * SR)
    n = min(int(decay * 1.5 * SR), len(out) - i0)
    if n <= 0:
        return
    t = np.arange(n) / SR
    env = np.minimum(t / 0.005, 1) * np.exp(-t * 6.9 / decay)
    sig = sum(a * np.sin(2 * np.pi * freq * r * t) for r, a in partials) * env * amp
    out[i0:i0 + n, 0] += sig * math.cos((pan + 1) * math.pi / 4)
    out[i0:i0 + n, 1] += sig * math.sin((pan + 1) * math.pi / 4)


def _band_noise(rng: np.random.Generator, n: int, lo: float, hi: float) -> np.ndarray:
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    spec[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(spec, n)
    return y / (np.std(y) + 1e-12)


def _reverb(x: np.ndarray, rng: np.random.Generator, rt60: float = 3.0) -> np.ndarray:
    """Convolution with decaying, darkening noise: a soft garden-air hall."""
    n_ir = int(rt60 * SR)
    t = np.arange(n_ir) / SR
    out = np.empty_like(x)
    for ch in range(2):
        ir = rng.standard_normal(n_ir) * np.exp(-t * 6.9 / rt60)
        ir = np.convolve(ir, np.ones(4) / 4, mode="same")
        ir[: int(0.012 * SR)] = 0  # pre-delay
        n = len(x) + n_ir
        nfft = 1 << (n - 1).bit_length()
        y = np.fft.irfft(np.fft.rfft(x[:, ch], nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
        out[:, ch] = y
    return out / (np.max(np.abs(out)) + 1e-12) * np.max(np.abs(x))


DORIAN_HIGH = [74, 76, 77, 79, 81, 83, 86]
DORIAN_STEPS = [0, 2, 3, 5, 7, 9, 10, 12, 14]
CHORDS = [(12, 19), (12, 15, 19), (14, 19, 24), (10, 17), (12, 17, 24), (7, 12, 15)]
MASTER_GAIN = 3.0
CHIME = [86, 88, 90, 93, 95, 98]  # D major pentatonic, high


def render(c: Controls, seconds: float, seed: int = 1) -> np.ndarray:
    n, nc = int(seconds * SR), int(seconds * CR)
    rng = np.random.default_rng(seed)
    prng = random.Random(seed)

    # No sustained bed: soft chord swells that come and go with silence
    # between them, and sparse single tones. Soil sets the harmonic centre,
    # light sets how bright and how frequent they are, heat detunes the
    # swells, and humidity adds high mist partials to them.
    root = _curve(c, "soil_drone", 45, nc, 4.0)
    bright = _curve(c, "light_brightness", 0.5, nc, 2.0)
    det = _curve(c, "heat_shimmer", 0.002, nc, 2.0)
    mist = _curve(c, "mist", 0.5, nc, 2.0)
    pads = np.zeros((n, 2))
    at = prng.uniform(0.5, 2.5)
    while at < seconds - 4:
        i = int(at * CR)
        b, m = float(bright[i]), float(mist[i])
        dur = prng.uniform(6, 11)
        chord = prng.choice(CHORDS)
        tones = [(float(midicps(root[i] + iv)), 1.0) for iv in chord]
        tones += [(f * 2, 0.15 * b) for f, _ in tones]
        if m > 0.3:
            tones += [(float(midicps(root[i] + 12)) * r, 0.2 * m * m) for r in (4, 6.01)]
        swell(pads, at, min(dur, seconds - at), tones, 0.03 * (0.6 + 0.4 * b),
              float(det[i]), prng.uniform(-0.4, 0.4), rng)
        at += dur * prng.uniform(0.55, 0.9) + prng.uniform(2, 5) * (1.6 - b)

    ev = np.zeros((n, 2))
    at = prng.uniform(1, 4)
    while at < seconds - 2:
        i = int(at * CR)
        b = float(bright[i])
        bell(ev, at, float(midicps(root[i] + 24 + prng.choice(DORIAN_STEPS))),
             0.045 * prng.uniform(0.5, 1), prng.uniform(-0.8, 0.8), decay=3.5,
             partials=((1, 1), (2, 0.15), (3, 0.04)))
        at += prng.expovariate(0.12 + 0.3 * b)
    for at in c.events.get("cloud_bell", []):
        bell(ev, at, float(midicps(prng.choice(DORIAN_HIGH))), 0.12, prng.uniform(-0.7, 0.7))
    for at in c.events.get("humidity_bell", []):
        bell(ev, at, float(midicps(prng.choice([74, 76, 81]))), 0.1, prng.uniform(-0.5, 0.5))
    for at, p in c.changes.get("watering_swell", []):
        if p > 62:  # soil is rising: a pluck on each new pitch
            bell(ev, at, float(midicps(p)), 0.09, prng.uniform(-0.8, 0.8), decay=1.6,
                 partials=((1, 1), (2, 0.3), (3, 0.08)))
    for at in c.events.get("wind_chime", []):
        for k in range(prng.randint(3, 6)):
            bell(ev, at + k * prng.uniform(0.08, 0.3), float(midicps(prng.choice(CHIME))),
                 0.05, prng.uniform(-0.9, 0.9), decay=2.5,
                 partials=((1, 1), (2.76, 0.35), (5.4, 0.1)))

    wind = np.zeros((n, 2))
    if "wind_wash" in c.changes or "wind_wash" in c.initial:
        w = _audio(_curve(c, "wind_wash", 0.0, nc, 0.4), n)
        bands = [_band_noise(rng, n, a, b) for a, b in ((150, 500), (500, 1400), (1400, 4000))]
        for ch in range(2):
            bands = [np.roll(b, 977 * (ch + 1)) for b in bands]
            mix = bands[0] * (1 - w) + bands[1] * w + bands[2] * np.clip(w - 0.5, 0, 1)
            wind[:, ch] = mix * w ** 1.5 * 0.04

    dry = pads + ev + wind
    mix = _audio(_curve(c, "air_reverb", 0.3, nc, 2.0), n)[:, None]
    out = dry * (1 - mix * 0.5) + _reverb(dry, rng) * mix

    fade = int(2.5 * SR)
    env = np.ones(n)
    env[:fade] = np.linspace(0, 1, fade) ** 2
    env[-fade:] = np.linspace(1, 0, fade) ** 2
    out *= env[:, None]
    # Fixed gain, not normalised: a sparse night stays quieter than a storm.
    out *= MASTER_GAIN
    out = np.tanh(out / 0.89) * 0.89
    return out


def write_wav(path: str, audio: np.ndarray) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def describe(samples, t0, t1, c: Controls) -> str:
    by = {}
    for t, ch, v in samples:
        if t0 <= t < t1:
            by.setdefault(ch, []).append(v)
    parts = [f"{ch} {min(v):.1f}..{max(v):.1f}" for ch, v in sorted(by.items())]
    ev = ", ".join(f"{k} x{len(v)}" for k, v in sorted(c.events.items())) or "no events"
    plucks = sum(1 for _, p in c.changes.get("watering_swell", []) if p > 62)
    return "; ".join(parts) + f"; {ev}; {plucks} water plucks"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Scenes: " + ", ".join(SCENES))
    p.add_argument("--scene", action="append", choices=list(SCENES),
                   help="scene to render (repeatable; default all)")
    p.add_argument("--seconds", type=float, default=30.0, help="clip length (default 30)")
    p.add_argument("--preset", default=str(PRESET))
    p.add_argument("--out", required=True, help="directory for the clips")
    p.add_argument("--mp3", action="store_true", help="also write MP3 (needs ffmpeg)")
    a = p.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    for name in a.scene or list(SCENES):
        s = SCENES[name]
        samples, t0, t1 = scene_samples(s)
        c = controls(samples, t0, t1, a.seconds, a.preset)
        path = os.path.join(a.out, f"{name}.wav")
        write_wav(path, render(c, a.seconds, s.seed))
        print(f"{path}: {s.title}\n  {describe(samples, t0, t1, c)}")
        if a.mp3:
            if not shutil.which("ffmpeg"):
                print("  ffmpeg not found; skipped MP3")
                continue
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", path,
                            "-codec:a", "libmp3lame", "-q:a", "2", path[:-4] + ".mp3"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
