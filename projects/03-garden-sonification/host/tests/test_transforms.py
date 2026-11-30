"""GSN-FR-012 and GSN-NFR-004: one test class per transform."""

import math
import unittest

from mapper import transforms as tf


class LinearTest(unittest.TestCase):
    def test_maps_ends_and_middle(self):
        t = tf.Linear(0, 100, 48, 72)
        self.assertEqual(t.step(0, 0), 48)
        self.assertEqual(t.step(0, 50), 60)
        self.assertEqual(t.step(0, 100), 72)

    def test_clamps_by_default_and_extrapolates_when_asked(self):
        self.assertEqual(tf.Linear(0, 10).step(0, 20), 1.0)
        self.assertEqual(tf.Linear(0, 10).step(0, -5), 0.0)
        self.assertEqual(tf.Linear(0, 10, clamp=False).step(0, 20), 2.0)

    def test_inverted_output(self):
        self.assertEqual(tf.Linear(0, 10, 1, 0).step(0, 2.5), 0.75)

    def test_none_passes_through(self):
        self.assertIsNone(tf.Linear(0, 1).step(0, None))

    def test_rejects_empty_range(self):
        with self.assertRaises(ValueError):
            tf.Linear(5, 5)


class LogTest(unittest.TestCase):
    def test_equal_steps_per_decade(self):
        t = tf.Log(1, 100_000)
        for lux, want in [(1, 0.0), (10, 0.2), (1000, 0.6), (100_000, 1.0)]:
            self.assertAlmostEqual(t.step(0, lux), want)

    def test_zero_and_negative_input_clamp_to_bottom(self):
        t = tf.Log(1, 1000)
        self.assertEqual(t.step(0, 0), 0.0)
        self.assertEqual(t.step(0, -3), 0.0)

    def test_rejects_non_positive_range(self):
        with self.assertRaises(ValueError):
            tf.Log(0, 100)


class RateOfChangeTest(unittest.TestCase):
    def test_silent_until_window_full_then_slope(self):
        t = tf.RateOfChange(window_s=10)
        outs = [t.step(s, 2.0 * s) for s in range(15)]
        self.assertTrue(all(o is None for o in outs[:10]))
        self.assertTrue(all(o == 2.0 for o in outs[10:]))

    def test_uses_window_not_whole_history(self):
        t = tf.RateOfChange(window_s=5)
        for s in range(20):
            out = t.step(s, 0.0 if s < 10 else 5.0)  # step at s=10
        self.assertEqual(out, 0.0)  # step left the 5 s window long ago
        self.assertLessEqual(len(t.history), 7)  # history stays bounded

    def test_step_change_shows_for_one_window(self):
        t = tf.RateOfChange(window_s=4)
        outs = [t.step(s, 0.0 if s < 10 else 8.0) for s in range(20)]
        self.assertEqual(outs[9], 0.0)
        self.assertEqual(outs[10:14], [2.0] * 4)
        self.assertEqual(outs[14], 0.0)

    def test_gap_in_samples_uses_real_elapsed_time(self):
        t = tf.RateOfChange(window_s=5)
        t.step(0, 0.0)
        self.assertEqual(t.step(10, 20.0), 2.0)

    def test_reset_clears_history(self):
        t = tf.RateOfChange(window_s=2)
        for s in range(5):
            t.step(s, s)
        t.reset()
        self.assertIsNone(t.step(5, 5))


class ThresholdTest(unittest.TestCase):
    def test_rising_fires_once_per_crossing(self):
        t = tf.Threshold(level=10)
        outs = [t.step(i, x) for i, x in enumerate([5, 9, 11, 12, 8, 11])]
        self.assertEqual(outs, [None, None, 1.0, None, None, 1.0])

    def test_falling_and_both(self):
        f = tf.Threshold(level=10, direction="falling")
        self.assertEqual([f.step(i, x) for i, x in enumerate([12, 8, 12, 8])],
                         [None, -1.0, None, -1.0])
        b = tf.Threshold(level=10, direction="both")
        self.assertEqual([b.step(i, x) for i, x in enumerate([12, 8, 12])],
                         [None, -1.0, 1.0])

    def test_first_sample_never_fires(self):
        self.assertIsNone(tf.Threshold(level=0).step(0, 100))

    def test_hysteresis_suppresses_chatter(self):
        noisy = [9.9, 10.1, 9.9, 10.1, 9.9, 10.1, 12.5, 7.0, 12.5]
        plain = tf.Threshold(level=10)
        self.assertEqual(sum(plain.step(i, x) is not None for i, x in enumerate(noisy)), 4)
        hyst = tf.Threshold(level=10, hysteresis=2)
        outs = [hyst.step(i, x) for i, x in enumerate(noisy)]
        self.assertEqual(outs, [None] * 6 + [1.0, None, 1.0])

    def test_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            tf.Threshold(0, direction="up")
        with self.assertRaises(ValueError):
            tf.Threshold(0, hysteresis=-1)


class SmoothTest(unittest.TestCase):
    def test_step_reaches_63_percent_after_one_time_constant(self):
        t = tf.Smooth(tau_s=10)
        t.step(0, 0.0)
        for s in range(1, 11):
            y = t.step(s, 1.0)
        self.assertAlmostEqual(y, 1 - math.exp(-1), places=12)

    def test_result_independent_of_sample_spacing(self):
        fine, coarse = tf.Smooth(tau_s=5), tf.Smooth(tau_s=5)
        fine.step(0, 0.0)
        coarse.step(0, 0.0)
        for s in range(1, 21):
            y_fine = fine.step(s * 0.5, 1.0)
        y_coarse = coarse.step(10, 1.0)
        self.assertAlmostEqual(y_fine, y_coarse, places=12)

    def test_first_sample_passes_and_constant_stays(self):
        t = tf.Smooth(tau_s=3)
        self.assertEqual(t.step(0, 7.0), 7.0)
        self.assertEqual(t.step(1, 7.0), 7.0)

    def test_time_going_backwards_is_an_error(self):
        t = tf.Smooth(tau_s=3)
        t.step(5, 1.0)
        with self.assertRaises(ValueError):
            t.step(4, 1.0)


class BuildAndChainTest(unittest.TestCase):
    def test_build_from_config_table(self):
        self.assertIsInstance(tf.build({"type": "smooth", "tau_s": 2}), tf.Smooth)

    def test_build_rejects_unknown_type_and_bad_argument(self):
        with self.assertRaisesRegex(ValueError, "unknown transform"):
            tf.build({"type": "fft"})
        with self.assertRaisesRegex(ValueError, "smooth"):
            tf.build({"type": "smooth", "tau": 2})

    def test_chain_stops_at_none(self):
        c = tf.Chain([tf.RateOfChange(2), tf.Linear(0, 1)])
        self.assertIsNone(c.step(0, 0.0))
        self.assertIsNone(c.step(1, 1.0))
        self.assertEqual(c.step(2, 1.0), 0.5)


if __name__ == "__main__":
    unittest.main()
