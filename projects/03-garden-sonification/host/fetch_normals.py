"""Build a climate file for weather_day.py from 10 years of real daily weather.

Downloads daily records for a latitude and longitude from the free Open-Meteo
historical weather API (no key; non-commercial use) and averages them by month::

    python fetch_normals.py --lat 51.5 --lon -0.12 --name "Home garden" --out ../presets/climate/home.toml

Needs internet on the machine that runs it. Only the standard library is used.
Day classes: a "rain day" has 1 mm or more; "mostly clear" has mean cloud cover
under 30%, "mostly overcast" over 70% (on days without rain).
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request

API = "https://archive-api.open-meteo.com/v1/archive"
DAILY = ("temperature_2m_max", "temperature_2m_min", "relative_humidity_2m_mean",
         "precipitation_sum", "cloud_cover_mean")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def fetch(lat: float, lon: float, first_year: int, last_year: int) -> dict:
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto",
        "start_date": f"{first_year}-01-01", "end_date": f"{last_year}-12-31",
        "daily": ",".join(DAILY)})
    with urllib.request.urlopen(f"{API}?{q}", timeout=120) as r:
        return json.load(r)


def monthly_normals(daily: dict) -> dict[str, list[float]]:
    """Average Open-Meteo ``daily`` arrays by calendar month. Missing values are skipped."""
    n_years = len({d[:4] for d in daily["time"]})
    sums = {k: [[] for _ in range(12)] for k in DAILY}
    days = [0] * 12
    rain = [0] * 12
    clear = [0] * 12
    cloudy = [0] * 12
    for i, d in enumerate(daily["time"]):
        m = int(d[5:7]) - 1
        row = {k: daily[k][i] for k in DAILY}
        for k, v in row.items():
            if v is not None:
                sums[k][m].append(v)
        days[m] += 1
        if (row["precipitation_sum"] or 0) >= 1.0:
            rain[m] += 1
        elif row["cloud_cover_mean"] is not None:
            clear[m] += row["cloud_cover_mean"] < 30
            cloudy[m] += row["cloud_cover_mean"] > 70

    def mean(xs):
        if not xs:
            raise ValueError("a month has no data; try more years")
        return sum(xs) / len(xs)

    return {
        "tmax": [round(mean(x), 1) for x in sums["temperature_2m_max"]],
        "tmin": [round(mean(x), 1) for x in sums["temperature_2m_min"]],
        "rh": [round(mean(x)) for x in sums["relative_humidity_2m_mean"]],
        "rain_days": [round(rain[m] / n_years, 1) for m in range(12)],
        "clear_frac": [round(clear[m] / days[m], 2) for m in range(12)],
        "cloudy_frac": [round(cloudy[m] / days[m], 2) for m in range(12)],
    }


def to_toml(name: str, source: str, lat: float, normals: dict[str, list[float]]) -> str:
    lines = [f"name = {json.dumps(name)}", f"source = {json.dumps(source)}", f"lat = {lat}",
             "#             " + "  ".join(f"{m:>5}" for m in MONTHS)]
    for k, vals in normals.items():
        lines.append(f"{k:11} = [" + ", ".join(f"{v:5}" for v in vals) + "]")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--lat", type=float, required=True)
    p.add_argument("--lon", type=float, required=True)
    p.add_argument("--name", default="My garden")
    p.add_argument("--first-year", type=int, default=2015)
    p.add_argument("--last-year", type=int, default=2024)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    data = fetch(a.lat, a.lon, a.first_year, a.last_year)
    source = (f"Open-Meteo historical weather API, daily {a.first_year}-{a.last_year}, "
              f"lat {a.lat} lon {a.lon}")
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(to_toml(a.name, source, a.lat, monthly_normals(data["daily"])))
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
