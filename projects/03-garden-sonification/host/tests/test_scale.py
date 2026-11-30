"""GSN-FR-013 and GSN-NFR-004: scale quantization."""

import unittest

from mapper.scale import SCALES, Quantizer, key_to_pitch_class


class KeyTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(key_to_pitch_class("C"), 0)
        self.assertEqual(key_to_pitch_class("F#"), 6)
        self.assertEqual(key_to_pitch_class("Gb"), 6)
        self.assertEqual(key_to_pitch_class("Cb"), 11)
        self.assertEqual(key_to_pitch_class("d"), 2)

    def test_rejects_unknown(self):
        for bad in ("H", "", "C##", "Cx"):
            with self.assertRaises(ValueError):
                key_to_pitch_class(bad)


class QuantizerTest(unittest.TestCase):
    def test_every_output_is_in_scale_for_every_key(self):
        for scale, steps in SCALES.items():
            for key in ("C", "Eb", "F#", "A"):
                q = Quantizer(key, scale)
                allowed = {(key_to_pitch_class(key) + s) % 12 for s in steps}
                for tenth in range(0, 1280):
                    self.assertIn(q(tenth / 10) % 12, allowed, (scale, key, tenth))

    def test_in_scale_notes_are_unchanged(self):
        q = Quantizer("C", "major")
        for n in (60, 62, 64, 65, 67, 69, 71, 72):
            self.assertEqual(q(n), n)

    def test_nearest_note_and_tie_goes_down(self):
        q = Quantizer("C", "major")
        self.assertEqual(q(61), 60)        # C#: tie between C and D, lower wins
        self.assertEqual(q(61.2), 62)
        self.assertEqual(q(65.6), 65)      # F + 0.6, tie-free: nearer F (65) than G (67)
        self.assertEqual(q(66), 65)        # F#: tie between F and G, lower wins

    def test_key_shift(self):
        self.assertEqual(Quantizer("D", "major_pentatonic")(65), 64)  # F -> E (D E F# A B)
        self.assertEqual(Quantizer("A", "natural_minor")(61), 60)     # C# -> C

    def test_clamps_to_limits(self):
        q = Quantizer("C", "major", low=48, high=72)
        self.assertEqual(q(10), 48)
        self.assertEqual(q(120), 72)

    def test_rejects_bad_setup(self):
        with self.assertRaises(ValueError):
            Quantizer("C", "blues_scale_xyz")
        with self.assertRaises(ValueError):
            Quantizer("C", "major", low=61, high=61)  # C# only: no C major note
        with self.assertRaises(ValueError):
            Quantizer("C", "major", low=10, high=200)
        with self.assertRaises(ValueError):
            Quantizer()(float("nan"))


if __name__ == "__main__":
    unittest.main()
