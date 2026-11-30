"""GSN-FR-011 (declarative config) and the engine core that applies it."""

import tomllib
import unittest
from pathlib import Path

import synthetic_day
from mapper.config import load, parse
from mapper.engine import Mapper

PRESETS = Path(__file__).resolve().parents[2] / "presets"


def voice(**over):
    v = {"name": "v", "source": "soil_moisture",
         "transforms": [{"type": "linear", "in_min": 0, "in_max": 100}],
         "target": "pitch", "range": [48, 72]}
    v.update(over)
    return {"voice": [v]}


class ConfigTest(unittest.TestCase):
    def test_every_shipped_preset_loads(self):
        files = sorted(PRESETS.glob("*.toml"))
        self.assertTrue(files)
        for f in files:
            self.assertTrue(load(f), f.name)

    def test_voice_fields(self):
        (v,) = parse(voice(scale={"key": "D", "scale": "dorian"}))
        self.assertEqual((v.name, v.source, v.target, v.lo, v.hi), ("v", "soil_moisture", "pitch", 48, 72))
        self.assertEqual(v.step(0, 50), 60)  # 0.5 of 48..72 = 60 = C, in D dorian

    def test_range_scales_and_clamps(self):
        (v,) = parse(voice(target="cutoff", range=[100, 0],
                           transforms=[{"type": "linear", "in_min": 0, "in_max": 1, "clamp": False}]))
        self.assertEqual(v.step(0, 0.25), 75)
        self.assertEqual(v.step(0, 3), 0)     # clamp into the range
        self.assertEqual(v.step(0, -3), 100)

    def test_errors_name_the_voice_and_problem(self):
        cases = [
            ({}, "at least one"),
            (voice(transforms=[]), "non-empty"),
            (voice(transforms=[{"type": "fft"}]), "unknown transform"),
            (voice(range=[1]), "range"),
            (voice(colour="red"), "unknown keys"),
            (voice(target="cutoff", scale={"key": "C"}), "only applies"),
            (voice(scale={"key": "H"}), "unknown key"),
        ]
        for data, msg in cases:
            with self.assertRaisesRegex(ValueError, msg):
                parse(data)
        missing = voice()
        del missing["voice"][0]["source"]
        with self.assertRaisesRegex(ValueError, "missing 'source'"):
            parse(missing)
        dup = {"voice": voice()["voice"] * 2}
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse(dup)


class EngineTest(unittest.TestCase):
    def test_routes_by_channel_and_dedupes_continuous_values(self):
        m = Mapper(parse(voice(scale={"key": "C", "scale": "major"})))
        msgs = m.run([(0, "soil_moisture", 50), (1, "illuminance", 9), (2, "soil_moisture", 50.1),
                      (3, "soil_moisture", 60)])
        self.assertEqual([(x.t, x.value) for x in msgs], [(0, 60), (3, 62)])

    def test_threshold_voices_emit_every_event(self):
        data = voice(target="trigger", range=[0, 1], transforms=[
            {"type": "threshold", "level": 10},
            {"type": "linear", "in_min": -1, "in_max": 1}])
        msgs = Mapper(parse(data)).run(
            [(i, "soil_moisture", x) for i, x in enumerate([0, 20, 0, 20, 0, 20])])
        self.assertEqual([(x.t, x.value) for x in msgs], [(1, 1.0), (3, 1.0), (5, 1.0)])

    def test_synthetic_day_runs_are_identical(self):
        """Determinism behind GSN-FR-016: same log, same preset, same messages."""
        preset = PRESETS / "example-garden-day.toml"
        hours = 2.0
        a = Mapper(load(preset)).run(synthetic_day.iter_samples(seed=3, hours=hours))
        m = Mapper(load(preset))
        m.run(synthetic_day.iter_samples(seed=9, hours=0.5))  # dirty state, then reset
        m.reset()
        b = m.run(synthetic_day.iter_samples(seed=3, hours=hours))
        self.assertGreater(len(a), 1000)
        self.assertEqual(a, b)

    def test_example_preset_reacts_to_watering_and_clouds(self):
        msgs = Mapper(load(PRESETS / "example-garden-day.toml")).run(synthetic_day.iter_samples(seed=1))
        bells = [x.t for x in msgs if x.voice == "cloud_bell"]
        swell = [x for x in msgs if x.voice == "watering_swell"]
        water_s = synthetic_day.WATERING_H * 3600
        self.assertTrue(bells)
        self.assertTrue(all(synthetic_day.SUNRISE_H * 3600 < t < synthetic_day.SUNSET_H * 3600 for t in bells))
        self.assertEqual(max(swell, key=lambda x: x.value).t // 600, water_s // 600)


if __name__ == "__main__":
    unittest.main()
