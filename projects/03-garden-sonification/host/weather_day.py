"""Weather-day simulator: sensor days for a chosen place, date and weather.

Extends ``synthetic_day`` (same channels, same CSV) with physics instead of a
fixed curve, so presets can be tuned on many kinds of day before hardware:

- **Light** follows the real sun path for the latitude, longitude and date
  (sunrise, day length and noon height change with season), with twilight.
- **Day types**: ``clear``, ``passing`` (cumulus crossing the sun),
  ``overcast``, ``rain`` (showers), or ``typical`` (drawn from the climate's
  monthly odds). Any day can also get a watering at a set time.
- **Temperature** rises from sunrise to mid-afternoon, cools after, dips when a
  cloud covers the sun or rain falls, and has small gusty wobbles.
- **Humidity** comes from a dew point, so it falls as the air warms and rises to
  near 100% at night and in rain, as real air does.
- **Soil moisture** dries with sunshine, rises after rain or watering, and drains
  back towards field capacity.
- Optional lost-sample gaps (``--gaps``) exercise stale-channel handling.

Monthly temperatures, humidity and cloud/rain odds come from a climate file
(TOML, see ``presets/climate/``). ``fetch_normals.py`` builds one for any
latitude and longitude. Constants marked ``assumption`` are plausible
textbook-scale values, not measurements: replace them with fitted values once
M1 delivers a real log.

Output is the logged-sample CSV (``node_ts,seq,channel,value``, GSN-NFR-003)
with Unix-time ``node_ts`` from local midnight and a ``seq`` that skips over lost
samples. It replays through the mapper like any log::

    python weather_day.py --lat 51.5 --lon -0.12 --date 2027-06-21 --day passing --out ../data/sim/june.csv
    python -m mapper ../presets/example-garden-day.toml ../data/sim/june.csv
    python weather_day.py --lat 51.5 --lon -0.12 --date 2027-04-10 --suite ../data/sim/april

Run ``python weather_day.py --help`` for every option.
"""

from __future__ import annotations

import argparse
import calendar
import math
import os
import random
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from synthetic_day import CHANNELS, write_rows

DAY_TYPES = ("clear", "passing", "overcast", "rain")
SUITE = ("clear", "passing", "overcast", "rain", "watering")
CLIMATE_DIR = Path(__file__).resolve().parent.parent / "presets" / "climate"
DEFAULT_CLIMATE = CLIMATE_DIR / "camarillo-ca.toml"  # Morgan's garden
DAY_S = 86_400

# Light. Haurwitz clear-sky irradiance (W/m²) times a luminous efficacy.
EFFICACY_LM_PER_W = 110.0     # assumption: daylight is about 100 to 120 lm/W
LUX_SENSOR_MAX = 120_000.0    # VEML7700 top of range, docs/wiring/parts-list.md
TWILIGHT_LUX_AT_HORIZON = 400.0  # assumption: order of magnitude at sunset
TWILIGHT_DECADES_PER_DEG = 0.43  # assumption: about 1 lux 6° below the horizon

# Temperature.
RANGE_FACTOR = {"clear": 1.15, "passing": 1.0, "overcast": 0.5, "rain": 0.3}   # assumption
MEAN_SHIFT_C = {"clear": 0.5, "passing": 0.0, "overcast": -0.5, "rain": -1.5}  # assumption
DEW_SHIFT_C = {"clear": -1.5, "passing": 0.0, "overcast": 1.0, "rain": 0.0}    # assumption
PEAK_AFTER_NOON_S = 2.5 * 3600   # assumption: warmest about 2.5 h after solar noon
CLOUD_COOLING_C = 3.0            # assumption: full cover vs clear sun at noon
CLOUD_COOLING_TAU_S = 600.0
RAIN_COOLING_C, RAIN_TAU_S = (0.5, 2.0), 900.0  # night, extra with full sun; assumption
GUST_SIGMA_C = (0.2, 0.05)       # day, night; assumption
GUST_TAU_S = 90.0

# Soil, in calibrated sensor percent (GSN-FR-005: 0 = dry in air, 100 = saturated).
FIELD_CAPACITY, WILTING = 45.0, 12.0   # assumption, matches synthetic_day's 45
PCT_PER_MM = 1.5                 # assumption: probe senses the top few cm
PET_MM_PER_J = 5.0 / 28e6        # assumption: about 5 mm on a 28 MJ/m² clear summer day
DRAIN_TAU_S = 3 * 3600.0
INFILTRATION_TAU_S = 300.0
WATERING_DEFAULT = ("19:00", 15.0)

# Sensor noise (1 sigma) and output rounding.
NOISE = {"soil_moisture": 0.15, "illuminance": 0.01, "air_temperature": 0.02,
         "relative_humidity": 0.1}


# ---------------------------------------------------------------- climate

@dataclass(frozen=True)
class Climate:
    """Monthly normals, index 0 = January."""
    name: str
    source: str
    tmax: tuple[float, ...]          # mean daily maximum, °C
    tmin: tuple[float, ...]          # mean daily minimum, °C
    rh: tuple[float, ...]            # mean relative humidity, %
    rain_days: tuple[float, ...]     # days per month with 1 mm or more
    clear_frac: tuple[float, ...]    # share of days mostly clear
    cloudy_frac: tuple[float, ...]   # share of days mostly overcast
    lat: float | None = None         # optional, to warn about a hemisphere mix-up


MONTHLY_KEYS = ("tmax", "tmin", "rh", "rain_days", "clear_frac", "cloudy_frac")


def load_climate(path: str | os.PathLike) -> Climate:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    for key in ("name", "source", *MONTHLY_KEYS):
        if key not in data:
            raise ValueError(f"{path}: missing {key!r}")
    for key in MONTHLY_KEYS:
        v = data[key]
        if not (isinstance(v, list) and len(v) == 12 and all(isinstance(x, (int, float)) for x in v)):
            raise ValueError(f"{path}: {key} must be a list of 12 numbers")
    for m in range(12):
        if data["tmin"][m] > data["tmax"][m]:
            raise ValueError(f"{path}: tmin above tmax in month {m + 1}")
        if data["clear_frac"][m] + data["cloudy_frac"][m] > 1:
            raise ValueError(f"{path}: clear_frac + cloudy_frac above 1 in month {m + 1}")
    return Climate(data["name"], data["source"],
                   *(tuple(float(x) for x in data[k]) for k in MONTHLY_KEYS),
                   float(data["lat"]) if "lat" in data else None)


def pick_typical(climate: Climate, month: int, rng: random.Random) -> str:
    """Draw a day type with the climate's odds for that month (1..12)."""
    m = month - 1
    p_rain = min(1.0, climate.rain_days[m] / 30.4)
    r = rng.random()
    if r < p_rain:
        return "rain"
    r = (r - p_rain) / (1 - p_rain) if p_rain < 1 else 0.0
    if r < climate.clear_frac[m]:
        return "clear"
    if r < climate.clear_frac[m] + climate.cloudy_frac[m]:
        return "overcast"
    return "passing"


# ---------------------------------------------------------------- sun

def solar_elevation(ts_utc: float, lat: float, lon: float) -> float:
    """Sun elevation in degrees, low-precision almanac formula (about 0.01°)."""
    n = ts_utc / DAY_S + 2440587.5 - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    gmst_h = (18.697374558 + 24.06570982441908 * n) % 24
    ha = math.radians(gmst_h * 15 + lon) - ra
    phi = math.radians(lat)
    s = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def clear_sky_lux(elev_deg: float) -> float:
    """Horizontal illuminance under a clear sky, including civil twilight."""
    if elev_deg <= -18:
        return 0.0
    twilight = TWILIGHT_LUX_AT_HORIZON * 10 ** (TWILIGHT_DECADES_PER_DEG * min(elev_deg, 0.0))
    if elev_deg <= 0:
        return twilight
    cz = math.sin(math.radians(elev_deg))
    ghi = 1098.0 * cz * math.exp(-0.059 / cz)
    return max(twilight, ghi * EFFICACY_LM_PER_W)


def _sun_times(midnight_utc: float, lat: float, lon: float) -> tuple[float, float, float, str]:
    """(sunrise, solar noon, sunset) in seconds after local midnight, and a polar note.

    Polar night or day falls back to noon ± 6 h so the temperature curve still works;
    the note is then "polar night" or "midnight sun", else "".
    """
    els = [solar_elevation(midnight_utc + 60 * i, lat, lon) for i in range(1441)]
    noon = 60 * max(range(1441), key=els.__getitem__)
    up = [i for i in range(1, 1441) if els[i - 1] < -0.833 <= els[i]]
    down = [i for i in range(1, 1441) if els[i - 1] >= -0.833 > els[i]]
    rise = 60 * up[0] if up and 60 * up[0] < noon else noon - 6 * 3600
    sset = 60 * down[-1] if down and 60 * down[-1] > noon else noon + 6 * 3600
    polar = "" if up and down else ("midnight sun" if els[noon // 60] > 0 else "polar night")
    return rise, noon, sset, polar


# ---------------------------------------------------------------- humidity

def _es(t_c: float) -> float:
    """Saturation vapour pressure, hPa (Magnus, WMO constants)."""
    return 6.112 * math.exp(17.62 * t_c / (243.12 + t_c))


def dew_point(t_c: float, rh: float) -> float:
    g = math.log(rh / 100.0) + 17.62 * t_c / (243.12 + t_c)
    return 243.12 * g / (17.62 - g)


def rel_humidity(t_c: float, td_c: float) -> float:
    return 100.0 * _es(td_c) / _es(t_c)


# ---------------------------------------------------------------- one day's plan

@dataclass
class Site:
    lat: float
    lon: float
    utc_offset_h: float


@dataclass
class DayPlan:
    day: date
    kind: str
    midnight_utc: float
    sunrise: float
    noon: float
    sunset: float
    t_min: float
    t_max: float
    t_peak: float           # seconds after midnight
    dew: float
    trans: list[float]      # light kept by cloud, 0..1, per second
    rain_mm_s: list[float]  # rain rate per second
    water_mm_s: list[float]  # watering rate per second
    rain_mm: float = 0.0
    water_mm: float = 0.0
    lost: set[int] = field(default_factory=set)
    polar: str = ""


def _ar1(rng: random.Random, n: int, mean: float, sd: float, tau_s: float,
         lo: float, hi: float) -> list[float]:
    a = math.exp(-1.0 / tau_s)
    k = sd * math.sqrt(1 - a * a)
    x, out = 0.0, []
    for _ in range(n):
        x = a * x + k * rng.gauss(0, 1)
        out.append(min(hi, max(lo, mean + x)))
    return out


def _add_clouds(trans: list[float], rng: random.Random, start: int, end: int,
                gap_mean_s: float, length: tuple[int, int], keep: tuple[float, float],
                edge_s: int) -> None:
    t = start
    while True:
        t += int(rng.expovariate(1 / gap_mean_s)) + 1
        if t >= end:
            return
        n = rng.randint(*length)
        k = rng.uniform(*keep)
        for s in range(t, min(t + n, DAY_S)):
            e = min(s - t, t + n - s, edge_s) / edge_s
            trans[s] = min(trans[s], 1 - (1 - k) * e)
        t += n


def plan_day(site: Site, climate: Climate, day: date, kind: str, seed: int,
             watering: list[tuple[str, float]], gaps: int) -> DayPlan:
    rng = random.Random(f"weather:{seed}:{day.isoformat()}:{kind}")
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() \
        - site.utc_offset_h * 3600
    rise, noon, sset, polar = _sun_times(midnight, site.lat, site.lon)
    m = day.month - 1
    mean = (climate.tmax[m] + climate.tmin[m]) / 2 + MEAN_SHIFT_C[kind] + rng.gauss(0, 1.0)
    half = (climate.tmax[m] - climate.tmin[m]) / 2 * RANGE_FACTOR[kind]
    dew = dew_point((climate.tmax[m] + climate.tmin[m]) / 2, climate.rh[m]) \
        + DEW_SHIFT_C[kind] + rng.gauss(0, 0.5)
    t_min, t_max = mean - half, mean + half
    if kind == "rain":
        dew = max(dew, t_max - 2.0)
    dew = min(dew, t_min + 1.0)  # night air may reach saturation, not exceed it much

    trans = [1.0] * DAY_S
    rain = [0.0] * DAY_S
    rain_mm = 0.0
    if kind == "clear":  # a few thin high clouds
        _add_clouds(trans, rng, int(rise), int(sset), 4 * 3600, (300, 1800), (0.8, 0.95), 120)
    elif kind == "passing":  # cumulus, mostly from late morning to late afternoon
        _add_clouds(trans, rng, int(rise + 2 * 3600), int(sset - 3600), 360, (30, 480), (0.25, 0.5), 20)
    elif kind == "overcast":
        trans = _ar1(rng, DAY_S, 0.28, 0.06, 1200, 0.12, 0.42)
    else:  # rain: dull grey, darker in showers
        trans = _ar1(rng, DAY_S, 0.15, 0.04, 1200, 0.05, 0.3)
        for _ in range(rng.randint(1, 3)):
            start = rng.randrange(DAY_S - 3600)
            dur = rng.randint(15, 120) * 60
            rate = rng.uniform(0.5, 6.0) / 3600  # mm/s from 0.5 to 6 mm/h
            for s in range(start, min(start + dur, DAY_S)):
                rain[s] += rate
                trans[s] *= 0.6
            rain_mm += rate * min(dur, DAY_S - start)

    water = [0.0] * DAY_S
    water_mm = 0.0
    for hhmm, mm in watering:
        h, mi = (int(x) for x in hhmm.split(":"))
        start, dur = (h * 60 + mi) * 60, 180
        for s in range(start, min(start + dur, DAY_S)):
            water[s] += mm / dur
        water_mm += mm

    lost: set[int] = set()
    grng = random.Random(f"gaps:{seed}:{day.isoformat()}")
    for _ in range(gaps):
        start = grng.randrange(DAY_S)
        lost.update(range(start, min(start + grng.randint(10, 180), DAY_S)))

    return DayPlan(day, kind, midnight, rise, noon, sset, t_min, t_max,
                   min(noon + PEAK_AFTER_NOON_S, sset - 1800), dew, trans, rain, water,
                   rain_mm, water_mm, lost, polar)


def _rise(t, t0, a, t1, b):
    f = (t - t0) / (t1 - t0)
    return a + (b - a) * (1 - math.cos(math.pi * f)) / 2


def _fall(t, t0, a, t1, b):
    f = (t - t0) / (t1 - t0)
    return a - (a - b) * (1 - math.exp(-3 * f)) / (1 - math.exp(-3))


def _base_temp(plans: list[DayPlan], i: int, t: float) -> float:
    """Smooth diurnal curve; nights join neighbouring days without a jump."""
    p = plans[i]
    if t < p.sunrise:
        q = plans[i - 1] if i > 0 else p
        return _fall(t, q.t_peak - DAY_S, q.t_max, p.sunrise, p.t_min)
    if t < p.t_peak:
        return _rise(t, p.sunrise, p.t_min, p.t_peak, p.t_max)
    q = plans[i + 1] if i + 1 < len(plans) else p
    return _fall(t, p.t_peak, p.t_max, q.sunrise + DAY_S, q.t_min)


# ---------------------------------------------------------------- simulation

@dataclass
class DaySummary:
    day: date
    kind: str
    sunrise: str
    sunset: str
    t_low: float
    t_high: float
    lux_max: float
    rh_low: float
    soil_start: float
    soil_end: float
    rain_mm: float
    water_mm: float
    lost_s: int


def _hhmm(s: float) -> str:
    return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}"


def simulate(site: Site, climate: Climate, start: date, kinds: list[str], seed: int = 1,
             soil_start: float = 35.0, watering: dict[int, list[tuple[str, float]]] | None = None,
             gaps: int = 0, summaries: list[DaySummary] | None = None
             ) -> Iterator[tuple[float, int, str, float]]:
    """Yield ``(node_ts, seq, channel, value)`` rows, one per channel per second.

    ``kinds`` gives one day type per day (``typical`` is resolved from the
    climate). ``watering`` maps a day index to ``(HH:MM, mm)`` events. Filled-in
    ``summaries`` (if a list is passed) describe each day once it is generated.
    """
    watering = watering or {}
    pick = random.Random(f"typical:{seed}")
    plans = []
    for i, k in enumerate(kinds):
        d = start + timedelta(days=i)
        k = pick_typical(climate, d.month, pick) if k == "typical" else k
        if k not in DAY_TYPES:
            raise ValueError(f"unknown day type {k!r}; use {', '.join(DAY_TYPES)} or typical")
        plans.append(plan_day(site, climate, d, k, seed, watering.get(i, []), gaps))

    soil, surface = soil_start, 0.0
    cool = rain_cool = gust = 0.0
    a_cool = math.exp(-1 / CLOUD_COOLING_TAU_S)
    a_rain = math.exp(-1 / RAIN_TAU_S)
    a_gust = math.exp(-1 / GUST_TAU_S)
    seq = 0
    for i, p in enumerate(plans):
        noise = random.Random(f"noise:{seed}:{p.day.isoformat()}")
        mean_trans = sum(p.trans[int(p.sunrise):int(p.sunset)]) / max(1, int(p.sunset - p.sunrise))
        lo_t = lo_rh = math.inf
        hi_t = lux_max = -math.inf
        soil0 = soil
        for s in range(DAY_S):
            ts = p.midnight_utc + s
            el = solar_elevation(ts, site.lat, site.lon)
            sin_el = max(0.0, math.sin(math.radians(el)))
            lux_true = clear_sky_lux(el) * p.trans[s]

            cool = a_cool * cool + (1 - a_cool) * CLOUD_COOLING_C * (mean_trans - p.trans[s]) * sin_el
            raining = p.rain_mm_s[s] > 0
            rain_cool = a_rain * rain_cool + (1 - a_rain) * (
                RAIN_COOLING_C[0] + RAIN_COOLING_C[1] * sin_el if raining else 0.0)
            sigma = GUST_SIGMA_C[0] if el > 0 else GUST_SIGMA_C[1]
            gust = a_gust * gust + sigma * math.sqrt(1 - a_gust ** 2) * noise.gauss(0, 1)
            temp = _base_temp(plans, i, s) - cool - rain_cool + gust
            td = min(p.dew, temp)
            if raining or rain_cool > 0.3:
                td = max(td, temp - 0.4)
            rh = rel_humidity(temp, td)

            ghi = lux_true / EFFICACY_LM_PER_W if el > 0 else 0.0
            avail = min(1.0, max(0.0, (soil - WILTING) / (FIELD_CAPACITY - WILTING)))
            soil -= PCT_PER_MM * PET_MM_PER_J * ghi * avail
            surface += p.rain_mm_s[s] + p.water_mm_s[s]
            infil = surface / INFILTRATION_TAU_S
            surface -= infil
            soil += PCT_PER_MM * infil
            if soil > FIELD_CAPACITY:
                soil -= (soil - FIELD_CAPACITY) / DRAIN_TAU_S
            soil = min(100.0, max(0.0, soil))

            values = (
                round(min(100.0, max(0.0, soil + noise.gauss(0, NOISE["soil_moisture"]))), 2),
                round(min(LUX_SENSOR_MAX, max(0.0, lux_true * (1 + noise.gauss(0, NOISE["illuminance"])))), 2),
                round(temp + noise.gauss(0, NOISE["air_temperature"]), 2),
                round(min(100.0, max(0.0, rh + noise.gauss(0, NOISE["relative_humidity"]))), 2),
            )
            lo_t, hi_t = min(lo_t, temp), max(hi_t, temp)
            lo_rh, lux_max = min(lo_rh, rh), max(lux_max, lux_true)
            if s in p.lost:
                seq += len(CHANNELS)
                continue
            for ch, v in zip(CHANNELS, values):
                seq += 1
                yield ts, seq, ch, v
        if summaries is not None:
            sun = (p.polar, "") if p.polar else (_hhmm(p.sunrise), _hhmm(p.sunset))
            summaries.append(DaySummary(p.day, p.kind, *sun,
                                        round(lo_t, 1), round(hi_t, 1), round(lux_max),
                                        round(lo_rh), round(soil0, 1), round(soil, 1),
                                        round(p.rain_mm, 1), round(p.water_mm, 1), len(p.lost)))


def samples(rows) -> Iterator[tuple[float, str, float]]:
    """Drop ``seq`` so rows feed ``Mapper.run`` directly."""
    for t, _, ch, v in rows:
        yield t, ch, v


# ---------------------------------------------------------------- command line

def _watering_arg(text: str) -> tuple[str, float]:
    """``HH:MM`` or ``HH:MM=mm``."""
    hhmm, _, mm = text.partition("=")
    h, _, mi = hhmm.partition(":")
    if not (h.isdigit() and mi.isdigit() and int(h) < 24 and int(mi) < 60):
        raise argparse.ArgumentTypeError(f"watering time must be HH:MM, got {hhmm!r}")
    return f"{int(h):02d}:{int(mi):02d}", float(mm) if mm else WATERING_DEFAULT[1]


def _print_summaries(path: str, n: int, summaries: list[DaySummary]) -> None:
    print(f"wrote {n} rows to {path}")
    for d in summaries:
        extra = "".join([f", rain {d.rain_mm} mm" if d.rain_mm else "",
                         f", watered {d.water_mm} mm" if d.water_mm else "",
                         f", {d.lost_s} s lost" if d.lost_s else ""])
        sun = f"{d.sunrise}-{d.sunset}" if d.sunset else d.sunrise
        print(f"  {d.day} {d.kind:8} sun {sun}  {d.t_low}..{d.t_high} °C"
              f"  max {d.lux_max} lux  RH min {d.rh_low}%  soil {d.soil_start}->{d.soil_end}%{extra}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Day types: " + ", ".join(DAY_TYPES) + ", typical.")
    p.add_argument("--lat", type=float, required=True, help="latitude, degrees north")
    p.add_argument("--lon", type=float, required=True, help="longitude, degrees east (west is negative)")
    p.add_argument("--utc-offset", type=float, help="local clock offset from UTC in hours "
                   "(default: nearest whole hour to lon/15; give it for daylight saving)")
    p.add_argument("--date", type=date.fromisoformat, required=True, help="first day, YYYY-MM-DD")
    p.add_argument("--day", default="typical",
                   help="day type, or a comma list for consecutive days (default typical)")
    p.add_argument("--days", type=int, help="number of days (default: one per --day entry)")
    p.add_argument("--climate", default=str(DEFAULT_CLIMATE), help="climate TOML (default: %(default)s)")
    p.add_argument("--soil-start", type=float, default=35.0, help="soil reading at midnight, %% (default 35)")
    p.add_argument("--watering", type=_watering_arg, action="append", default=[],
                   metavar="HH:MM[=mm]", help="water every day at this time "
                   f"(default {WATERING_DEFAULT[1]:g} mm over 3 min); repeatable")
    p.add_argument("--gaps", type=int, default=0, help="lost-sample gaps per day, 10 to 180 s each")
    p.add_argument("--seed", type=int, default=1)
    out = p.add_mutually_exclusive_group(required=True)
    out.add_argument("--out", help="CSV file to write")
    out.add_argument("--suite", metavar="DIR",
                     help="write one day of each type (and a watered clear day) to DIR")
    a = p.parse_args(argv)

    climate = load_climate(a.climate)
    if climate.lat is not None and (climate.lat >= 0) != (a.lat >= 0):
        print(f"warning: climate {climate.name!r} is for the other hemisphere; "
              "its months will be the wrong season here")
    site = Site(a.lat, a.lon, a.utc_offset if a.utc_offset is not None else round(a.lon / 15))
    if a.suite:
        os.makedirs(a.suite, exist_ok=True)
        for kind in SUITE:
            path = os.path.join(a.suite, f"{a.date.isoformat()}-{kind}.csv")
            sums: list[DaySummary] = []
            water = {0: [WATERING_DEFAULT]} if kind == "watering" else \
                ({0: a.watering} if a.watering else {})
            rows = simulate(site, climate, a.date, ["clear" if kind == "watering" else kind],
                            a.seed, a.soil_start, water, a.gaps, sums)
            _print_summaries(path, write_rows(path, rows), sums)
        return 0
    kinds = [k.strip() for k in a.day.split(",") if k.strip()]
    n_days = a.days or len(kinds)
    kinds = (kinds * n_days)[:n_days]
    sums = []
    rows = simulate(site, climate, a.date, kinds, a.seed, a.soil_start,
                    {i: a.watering for i in range(n_days)}, a.gaps, sums)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    _print_summaries(a.out, write_rows(a.out, rows), sums)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
