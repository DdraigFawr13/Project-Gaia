"""The synthetic data generator that stands in for hardware until M1."""

import os
import tempfile
import unittest

import synthetic_day as sd


class SyntheticDayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.day = list(sd.iter_samples(seed=1))

    def channel(self, name):
        return [(t, v) for t, c, v in self.day if c == name]

    def test_one_sample_per_channel_per_second_for_24h(self):
        self.assertEqual(len(self.day), 24 * 3600 * len(sd.CHANNELS))
        for ch in sd.CHANNELS:
            ts = [t for t, _ in self.channel(ch)]
            self.assertEqual(ts, list(range(24 * 3600)))

    def test_values_in_physical_ranges(self):
        bounds = {"soil_moisture": (0, 100), "illuminance": (0, 130_000),
                  "air_temperature": (-5, 50), "relative_humidity": (0, 100)}
        for ch, (lo, hi) in bounds.items():
            vals = [v for _, v in self.channel(ch)]
            self.assertGreaterEqual(min(vals), lo, ch)
            self.assertLessEqual(max(vals), hi, ch)

    def test_day_shape(self):
        lux = dict(self.channel("illuminance"))
        self.assertLess(lux[2 * 3600], 1)            # night
        self.assertGreater(max(lux.values()), 50_000)  # midday sun
        soil = dict(self.channel("soil_moisture"))
        w = int(sd.WATERING_H * 3600)
        self.assertGreater(soil[w + 300] - soil[w - 60], 15)  # watering is visible

    def test_seed_reproducible_and_seeds_differ(self):
        self.assertEqual(list(sd.iter_samples(seed=1, hours=0.1)), self.day[:4 * 360])
        self.assertNotEqual(list(sd.iter_samples(seed=2, hours=0.1)), self.day[:4 * 360])

    def test_csv_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "day.csv")
            n = sd.write_csv(path, seed=1, hours=0.05)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.readline().strip(), "node_ts,seq,channel,value")
            back = list(sd.read_csv(path))
        self.assertEqual(n, len(back))
        self.assertEqual(back, list(sd.iter_samples(seed=1, hours=0.05)))


if __name__ == "__main__":
    unittest.main()
