"""Condition clips: scenes drive the voices they are meant to."""

import unittest

try:
    import numpy as np
    import render_audio as ra
except ImportError:  # numpy is optional for the rest of host/
    ra = None


@unittest.skipIf(ra is None, "numpy not installed")
class RenderAudioTest(unittest.TestCase):
    def controls(self, name, seconds=10.0):
        samples, t0, t1 = ra.scene_samples(ra.SCENES[name])
        return ra.controls(samples, t0, t1, seconds)

    def test_watering_plays_plucks(self):
        c = self.controls("just-watered-morning")
        self.assertGreater(sum(1 for _, p in c.changes.get("watering_swell", []) if p > 62), 3)

    def test_wind_only_in_windy_scene(self):
        self.assertTrue(self.controls("windy-day").events.get("wind_chime"))
        self.assertNotIn("wind_wash", self.controls("night").changes)

    def test_scene_tweaks_are_restored(self):
        before = dict(ra.wd.DEW_SHIFT_C)
        self.controls("dry-hot-afternoon")
        self.assertEqual(ra.wd.DEW_SHIFT_C, before)

    def test_render_is_finite_and_limited(self):
        audio = ra.render(self.controls("foggy-cool-dawn", 6.0), 6.0)
        self.assertEqual(audio.shape, (6 * ra.SR, 2))
        self.assertTrue(np.isfinite(audio).all())
        self.assertLessEqual(np.abs(audio).max(), 0.89)


if __name__ == "__main__":
    unittest.main()
