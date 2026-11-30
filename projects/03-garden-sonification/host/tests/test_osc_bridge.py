"""OSC encoding (part of GSN-FR-014) and the M0 bridge path."""

import io
import json
import socket
import unittest
from pathlib import Path

import bridge
from mapper.config import load
from mapper.engine import Mapper, Message
from mapper.osc import OscSender, encode

PRESETS = Path(__file__).resolve().parents[2] / "presets"


class OscEncodeTest(unittest.TestCase):
    def test_float_message_bytes(self):
        # Address "/a" + pad, ",f" + pad, 1.0 as big-endian float32.
        self.assertEqual(encode("/a", 1.0), b"/a\0\0,f\0\0\x3f\x80\x00\x00")

    def test_int_message_and_padding_of_4_byte_address(self):
        # A 4-character address still needs 4 NULs of padding.
        self.assertEqual(encode("/abc", 60), b"/abc\0\0\0\0,i\0\0\x00\x00\x00\x3c")

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            encode("abc", 1.0)
        with self.assertRaises(TypeError):
            encode("/a", "x")
        with self.assertRaises(TypeError):
            encode("/a", True)

    def test_sends_over_udp(self):
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(2)
        tx = OscSender("127.0.0.1", rx.getsockname()[1])
        tx.send(Message(0.0, "light_pitch", "pitch", 62))
        data, _ = rx.recvfrom(1024)
        tx.close()
        rx.close()
        self.assertEqual(data, encode("/garden/light_pitch/pitch", 62))


class ParseLineTest(unittest.TestCase):
    def test_good_line(self):
        self.assertEqual(bridge.parse_line('{"t":12000,"seq":36,"ch":"illuminance","v":312.5}\n'),
                         (12.0, 36, "illuminance", 312.5))

    def test_ignores_status_blank_and_garbage(self):
        for line in ["# garden-node-m0 started", "", "\n", '{"t":1,"seq":2', "ÿÿ", '{"t":1}', '[1,2]']:
            self.assertIsNone(bridge.parse_line(line), line)


class BridgeRunTest(unittest.TestCase):
    def test_lines_to_log_and_messages(self):
        lines = ["# booted\n", "garbage\n"] + [
            json.dumps({"t": i * 1000, "seq": i, "ch": "illuminance", "v": lux}) for i, lux in
            enumerate([5, 5, 5, 1500, 1500, 1500])]
        sent, log = [], io.StringIO()
        stats = bridge.run(lines, Mapper(load(PRESETS / "m0-bench.toml")), sent.append, log, clock=lambda: 99.0)
        self.assertEqual(stats, {"samples": 6, "skipped": 1, "messages": len(sent)})
        pitches = [m.value for m in sent if m.voice == "light_pitch"]
        self.assertGreater(pitches[-1], pitches[0])  # more light, higher pitch
        rows = log.getvalue().splitlines()
        self.assertEqual(rows[0], ",".join(bridge.LOG_HEADER))
        self.assertEqual(rows[1], "0.0,99.0,0,illuminance,5.0")
        self.assertEqual(len(rows), 7)

    def test_breath_rings_the_bell(self):
        # Humidity jumps 45% -> 60% over a few seconds, as when you breathe on the sensor.
        rh = [45, 45, 45, 45, 50, 55, 60, 60, 60, 60]
        lines = [json.dumps({"t": i * 1000, "seq": i, "ch": "relative_humidity", "v": v}) for i, v in enumerate(rh)]
        sent = []
        bridge.run(lines, Mapper(load(PRESETS / "m0-bench.toml")), sent.append)
        self.assertEqual([m.t for m in sent if m.voice == "breath_bell"], [4.0])

    def test_synthetic_lines_are_parseable_and_paced(self):
        sleeps = []
        gen = bridge.synthetic_lines(speed=10, sleep=sleeps.append)
        first = [next(gen) for _ in range(8)]  # 2 seconds of 4 channels
        self.assertTrue(all(bridge.parse_line(x) for x in first))
        self.assertEqual(sleeps, [0.1])


if __name__ == "__main__":
    unittest.main()
