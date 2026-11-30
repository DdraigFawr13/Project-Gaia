"""The weather-day simulator (stands in for hardware until M1)."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timezone

import bridge
import fetch_normals
import synthetic_day
import weather_day as wd
from mapper.config import load
from mapper.engine import Mapper
from tests.test_config_engine import PRESETS

LONDON = wd.Site(51.5074, -0.1278, 1.0)  # BST in June
JUNE = date(2027, 6, 21)
CLIMATE = wd.load_climate(wd.CLIMATE_DIR / "temperate-example.toml")


def by_channel(rows):
    out = {ch: {} for ch in wd.CHANNELS}
    for t, _, ch, v in rows:
        out[ch][t] = v
    return out


class SunTest(unittest.TestCase):
    def test_london_midsummer_sun_times(self):
        # Published times for London on 21 June: sunrise 04:43, sunset 21:21 BST.
        midnight = datetime(2027, 6, 21, tzinfo=timezone.utc).timestamp() - 3600
        rise, noon, sset, polar = wd._sun_times(midnight, LONDON.lat, LONDON.lon)
        self.assertLess(abs(rise - (4 * 3600 + 43 * 60)), 180)
        self.assertLess(abs(sset - (21 * 3600 + 21 * 60)), 180)
        self.assertEqual(polar, "")
        # Noon height = 90 - lat + declination (23.44° at the solstice).
        self.assertAlmostEqual(wd.solar_elevation(midnight + noon, LONDON.lat, LONDON.lon),
                               90 - LONDON.lat + 23.44, delta=0.1)

    def test_new_york_sun_times_need_longitude(self):
        # Published times for New York on 21 June: sunrise 05:25, sunset 20:31 EDT (UTC-4).
        midnight = datetime(2027, 6, 21, tzinfo=timezone.utc).timestamp() + 4 * 3600
        rise, _, sset, _ = wd._sun_times(midnight, 40.7128, -74.0060)
        self.assertLess(abs(rise - (5 * 3600 + 25 * 60)), 240)
        self.assertLess(abs(sset - (20 * 3600 + 31 * 60)), 240)

    def test_polar_day_and_night(self):
        for d, note in ((date(2027, 6, 21), "midnight sun"), (date(2027, 12, 21), "polar night")):
            midnight = datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() - 3600
            self.assertEqual(wd._sun_times(midnight, 69.6, 18.9)[3], note)

    def test_clear_sky_light_levels(self):
        self.assertEqual(wd.clear_sky_lux(-20), 0)
        self.assertLess(wd.clear_sky_lux(-6), 3)               # end of civil twilight
        self.assertGreater(wd.clear_sky_lux(60), 90_000)        # high summer sun
        self.assertLess(wd.clear_sky_lux(15), wd.clear_sky_lux(30))


class HumidityTest(unittest.TestCase):
    def test_dew_point_round_trip(self):
        for t, rh in ((20, 50), (5, 90), (-3, 70), (30, 30)):
            self.assertAlmostEqual(wd.rel_humidity(t, wd.dew_point(t, rh)), rh, places=6)
        self.assertAlmostEqual(wd.dew_point(20, 50), 9.3, delta=0.1)  # standard table value


class DayTypesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days, cls.sums = {}, {}
        for kind in wd.DAY_TYPES:
            s = []
            cls.days[kind] = by_channel(wd.simulate(LONDON, CLIMATE, JUNE, [kind], seed=1, summaries=s))
            cls.sums[kind] = s[0]
        s = []
        cls.days["watering"] = by_channel(wd.simulate(LONDON, CLIMATE, JUNE, ["clear"], seed=1,
                                                      watering={0: [("19:00", 15.0)]}, summaries=s))
        cls.sums["watering"] = s[0]

    def test_values_in_physical_and_sensor_ranges(self):
        bounds = {"soil_moisture": (0, 100), "illuminance": (0, wd.LUX_SENSOR_MAX),
                  "air_temperature": (-5, 50), "relative_humidity": (0, 100)}
        for kind, day in self.days.items():
            for ch, (lo, hi) in bounds.items():
                vals = day[ch].values()
                self.assertGreaterEqual(min(vals), lo, (kind, ch))
                self.assertLessEqual(max(vals), hi, (kind, ch))

    def test_light_by_day_type(self):
        peak = {k: max(d["illuminance"].values()) for k, d in self.days.items()}
        self.assertGreater(peak["clear"], 90_000)
        self.assertLess(peak["overcast"], 50_000)
        self.assertLess(peak["rain"], peak["overcast"])
        midnight = min(self.days["clear"]["illuminance"])
        self.assertLess(self.days["clear"]["illuminance"][midnight + 2 * 3600], 1)  # 02:00 is dark

    def test_passing_clouds_make_light_dips(self):
        def dips(lux):
            ts = sorted(lux)
            return sum(1 for a, b in zip(ts, ts[60:])
                       if lux[a] > 20_000 and lux[b] < 0.6 * lux[a])
        self.assertGreater(dips(self.days["passing"]["illuminance"]), 50 * dips(self.days["clear"]["illuminance"]) + 100)

    def test_temperature_and_humidity_by_day_type(self):
        s = self.sums
        self.assertGreater(s["clear"].t_high - s["clear"].t_low, 2 * (s["rain"].t_high - s["rain"].t_low))
        self.assertGreater(s["rain"].rh_low, s["clear"].rh_low + 20)
        clear_t, clear_rh = self.days["clear"]["air_temperature"], self.days["clear"]["relative_humidity"]
        hottest = max(clear_t, key=clear_t.get)
        coolest = min(clear_t, key=clear_t.get)
        self.assertLess(clear_rh[hottest], clear_rh[coolest])   # humidity falls as air warms
        # Warmest in the afternoon, coolest around dawn (BST).
        midnight = min(clear_t)
        self.assertTrue(13 <= (hottest - midnight) / 3600 <= 18)
        self.assertTrue(2 <= (coolest - midnight) / 3600 <= 7)

    def test_soil_dries_in_sun_and_rises_with_water(self):
        s = self.sums
        self.assertLess(s["clear"].soil_end, s["clear"].soil_start - 2)
        self.assertGreater(s["rain"].soil_end, s["clear"].soil_end + 3)
        soil = self.days["watering"]["soil_moisture"]
        w = min(soil) + 19 * 3600
        self.assertGreater(soil[w + 900] - soil[w - 60], 10)
        # Above field capacity it drains back down overnight.
        self.assertGreater(soil[w + 900], wd.FIELD_CAPACITY)
        self.assertLess(soil[w + 4 * 3600], soil[w + 900] - 2)

    def test_one_row_per_channel_per_second_with_sequence(self):
        rows = list(wd.simulate(LONDON, CLIMATE, JUNE, ["clear"], seed=1))
        self.assertEqual(len(rows), wd.DAY_S * len(wd.CHANNELS))
        self.assertEqual([r[1] for r in rows], list(range(1, len(rows) + 1)))
        midnight = datetime(2027, 6, 21, tzinfo=timezone.utc).timestamp() - 3600
        self.assertEqual(rows[0][0], midnight)
        self.assertEqual(rows[-1][0], midnight + wd.DAY_S - 1)
        self.assertEqual([r[2] for r in rows[:4]], list(wd.CHANNELS))


class OptionsTest(unittest.TestCase):
    def test_seed_reproducible_and_seeds_differ(self):
        a = list(wd.simulate(LONDON, CLIMATE, JUNE, ["passing"], seed=3))
        self.assertEqual(a, list(wd.simulate(LONDON, CLIMATE, JUNE, ["passing"], seed=3)))
        self.assertNotEqual(a, list(wd.simulate(LONDON, CLIMATE, JUNE, ["passing"], seed=4)))

    def test_gaps_drop_samples_and_skip_sequence(self):
        s = []
        rows = list(wd.simulate(LONDON, CLIMATE, JUNE, ["clear"], seed=1, gaps=3, summaries=s))
        self.assertEqual(len(rows), (wd.DAY_S - s[0].lost_s) * len(wd.CHANNELS))
        self.assertGreater(s[0].lost_s, 0)
        seqs = [r[1] for r in rows]
        self.assertEqual(seqs, sorted(seqs))
        self.assertGreater(seqs[-1], len(rows))

    def test_multi_day_has_no_jump_at_midnight(self):
        s = []
        day = by_channel(wd.simulate(LONDON, CLIMATE, JUNE, ["clear", "rain", "typical"],
                                     seed=2, summaries=s))
        self.assertEqual(len(day["air_temperature"]), 3 * wd.DAY_S)
        self.assertIn(s[2].kind, wd.DAY_TYPES)
        temp, soil = day["air_temperature"], day["soil_moisture"]
        midnight = min(temp)
        for k in (1, 2):
            m = midnight + k * wd.DAY_S
            self.assertLess(abs(temp[m] - temp[m - 1]), 0.5)
            self.assertLess(abs(soil[m] - soil[m - 1]), 1.0)

    def test_typical_follows_climate_odds(self):
        import random
        rng = random.Random(0)
        n = 4000
        picks = [wd.pick_typical(CLIMATE, 7, rng) for _ in range(n)]
        p_rain = CLIMATE.rain_days[6] / 30.4
        self.assertAlmostEqual(picks.count("rain") / n, p_rain, delta=0.03)
        self.assertAlmostEqual(picks.count("clear") / n, (1 - p_rain) * CLIMATE.clear_frac[6], delta=0.03)


class ClimateFileTest(unittest.TestCase):
    def test_shipped_climate_files_load(self):
        files = sorted(wd.CLIMATE_DIR.glob("*.toml"))
        self.assertIn(wd.DEFAULT_CLIMATE, files)
        for path in files:
            self.assertEqual(len(wd.load_climate(path).tmax), 12, path)

    def write(self, text):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "c.toml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_rejects_bad_files(self):
        good = {k: [1.0] * 12 for k in wd.MONTHLY_KEYS} | {"clear_frac": [0.3] * 12, "cloudy_frac": [0.3] * 12}

        def toml(d):
            return 'name = "x"\nsource = "y"\n' + "".join(f"{k} = {v}\n" for k, v in d.items())
        wd.load_climate(self.write(toml(good)))
        with self.assertRaisesRegex(ValueError, "12 numbers"):
            wd.load_climate(self.write(toml(good | {"rh": [70] * 11})))
        with self.assertRaisesRegex(ValueError, "tmin above tmax"):
            wd.load_climate(self.write(toml(good | {"tmin": [5.0] * 12})))
        with self.assertRaisesRegex(ValueError, "above 1"):
            wd.load_climate(self.write(toml(good | {"clear_frac": [0.8] * 12})))
        with self.assertRaisesRegex(ValueError, "missing 'source'"):
            wd.load_climate(self.write('name = "x"\n'))

    def test_fetch_normals_averages_by_month(self):
        # Four days per month over two years: one wet, one clear, one overcast, one in between.
        daily = {"time": ["2020-01-01", "2021-01-01", "2020-02-01", "2021-02-01"],
                 "temperature_2m_max": [4, 6, 8, None], "temperature_2m_min": [-2, 0, 1, 3],
                 "relative_humidity_2m_mean": [80, 90, 70, 60],
                 "precipitation_sum": [5.0, 0.0, 0.2, None], "cloud_cover_mean": [100, 10, 90, 50]}
        with self.assertRaisesRegex(ValueError, "no data"):
            fetch_normals.monthly_normals(daily)  # March to December are empty
        full = {k: [] for k in daily}
        for m in range(1, 13):
            for i in range(4):
                full["time"].append(f"202{i % 2}-{m:02d}-0{1 + i // 2}")
                for k in fetch_normals.DAILY:
                    full[k].append(daily[k][i])
        n = fetch_normals.monthly_normals(full)
        self.assertEqual(n["tmax"][0], 6.0)        # mean of 4, 6, 8 (None skipped)
        self.assertEqual(n["tmin"][0], 0.5)
        self.assertEqual(n["rh"][0], 75)
        self.assertEqual(n["rain_days"][0], 0.5)   # 1 wet day over 2 years
        self.assertEqual(n["clear_frac"][0], 0.25)
        self.assertEqual(n["cloudy_frac"][0], 0.25)
        path = self.write(fetch_normals.to_toml("Test", "fixture", 51.5, n))
        self.assertEqual(wd.load_climate(path).lat, 51.5)


class ReplayTest(unittest.TestCase):
    def test_csv_replays_through_mapper_and_bridge(self):
        rows = list(wd.simulate(LONDON, CLIMATE, JUNE, ["passing"], seed=1, gaps=2))[:4 * 7200]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "day.csv")
            synthetic_day.write_rows(path, rows)
            preset = load(PRESETS / "example-garden-day.toml")
            direct = Mapper(preset).run(wd.samples(rows))
            replay = Mapper(load(PRESETS / "example-garden-day.toml")).run(synthetic_day.read_csv(path))
            self.assertEqual(direct, replay)
            self.assertTrue(direct)
            lines = list(bridge.csv_lines(path, speed=0))
        self.assertEqual(len(lines), len(rows))
        first = json.loads(lines[0])
        self.assertEqual((first["seq"], first["ch"]), (rows[0][1], rows[0][2]))
        self.assertEqual(first["t"], int(rows[0][0] * 1000))

    def test_command_line_suite(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()) as out:
            # A short check of the CLI wiring only; full days are tested above.
            wd.main(["--lat", "51.5", "--lon", "-0.13", "--date", "2027-06-21",
                     "--day", "clear", "--out", os.path.join(d, "a.csv")])
            with open(os.path.join(d, "a.csv"), encoding="utf-8") as f:
                self.assertEqual(f.readline().strip(), "node_ts,seq,channel,value")
        self.assertIn("2027-06-21 clear", out.getvalue())


if __name__ == "__main__":
    unittest.main()
