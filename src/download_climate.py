"""Fetch one monthly NASA POWER series per World Bank capital, sequentially."""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "sources"
BASE = "https://power.larc.nasa.gov/api/temporal/monthly/point"


def fetch(url, path):
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl.exe", "-fsSL", "--max-time", "40", url, "-o", str(tmp)], check=True)
        json.loads(tmp.read_bytes())
        tmp.replace(path)
        time.sleep(1)
    return json.loads(path.read_bytes())


def points():
    codes = json.loads((ROOT / "assets/areas.json").read_bytes())
    countries = json.loads((CACHE / "countries.json").read_bytes())[1]
    return {c["id"]: c for c in countries if c["id"] in codes.values() and c["latitude"] and c["longitude"]}


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True)
    fetch("https://api.worldbank.org/v2/country?format=json&per_page=400", CACHE / "countries.json")
    for code, c in points().items():
        url = (f"{BASE}?parameters=T2M,PRECTOTCORR&community=AG&longitude={c['longitude']}"
               f"&latitude={c['latitude']}&start=1990&end=2023&format=JSON")
        try:
            fetch(url, CACHE / f"{code}.json")
        except (subprocess.CalledProcessError, ValueError):
            print("No usable response", code, flush=True)

