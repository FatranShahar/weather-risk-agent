"""Step 0 smoke test: check each external source is reachable and has the fields we need.

Usage:
    uv run --project server python scripts/smoke_test.py [--nri-zip PATH]

--nri-zip: use a locally downloaded NRI_Table_Counties.zip instead of downloading it.
NWS_CONTACT (env or repo-root .env): contact put in the NWS User-Agent, "weather-risk-agent (<NWS_CONTACT>)".
"""

import argparse
import csv
import io
import os
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")  # repo-root .env, before reading env

NRI_URL = (
    "https://hazards.fema.gov/nri/Content/StaticDocuments/DataDownload/"
    "NRI_Table_Counties/NRI_Table_Counties.zip"
)
NRI_COLUMNS = [
    "WNTW_AFREQ", "ISTM_AFREQ", "CWAV_AFREQ", "HRCN_AFREQ",
    "IFLD_AFREQ", "CFLD_AFREQ", "TRND_AFREQ",
]
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
DENVER = {"latitude": 39.7392, "longitude": -104.9903}
NWS_URL = "https://api.weather.gov/alerts/active"
NWS_FIELDS = ["event", "severity", "onset", "expires", "geocode"]
_CONTACT = os.environ.get("NWS_CONTACT", "").strip()
USER_AGENT = f"weather-risk-agent ({_CONTACT})" if _CONTACT else "weather-risk-agent"
TIMEOUT = httpx.Timeout(30.0, read=300.0)


class Skip(Exception):
    """Source reachable but the check could not run (e.g. no data right now)."""


def check_nri(local_zip: Path | None) -> str:
    if local_zip:
        data = local_zip.read_bytes()
    else:
        r = httpx.get(NRI_URL, timeout=TIMEOUT, follow_redirects=True)
        r.raise_for_status()
        data = r.content
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith("nri_table_counties.csv"))
        with zf.open(name) as f:
            reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig"))
            header = next(reader)
            first = dict(zip(header, next(reader)))
            rows = 1 + sum(1 for _ in reader)
    missing = [c for c in NRI_COLUMNS if c not in header]
    if missing:
        afreq = [c for c in header if c.endswith("_AFREQ")]
        raise AssertionError(f"missing columns: {missing}; *_AFREQ columns found: {afreq}")
    version = first.get("NRI_VER", "n/a")
    return f"{len(data) / 1e6:.1f} MB, {rows} counties, all 7 AFREQ columns present, NRI_VER={version!r}"


def check_open_meteo() -> str:
    params = {
        **DENVER,
        "start_date": "2025-01-01",
        "end_date": "2025-12-31",
        "daily": "snowfall_sum",
        "timezone": "America/Denver",
    }
    r = httpx.get(OPEN_METEO_URL, params=params, timeout=TIMEOUT)
    r.raise_for_status()
    daily = r.json()["daily"]
    values = daily["snowfall_sum"]
    if len(daily["time"]) != 365:
        raise AssertionError(f"expected 365 days, got {len(daily['time'])}")
    nulls = sum(v is None for v in values)
    snow_days = sum(1 for v in values if v is not None and v > 0)
    return f"365 days, {nulls} null, {snow_days} days with snowfall_sum > 0"


def check_nws() -> str:
    r = httpx.get(
        NWS_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    features = r.json()["features"]
    if not features:
        raise Skip("no active alerts nationwide, field check not run")
    props = features[0]["properties"]
    missing = [k for k in NWS_FIELDS if k not in props]
    if missing:
        raise AssertionError(f"alert missing fields {missing}")
    return f"{len(features)} active alerts nationwide, fields {NWS_FIELDS} present"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nri-zip", type=Path, default=None)
    args = parser.parse_args()

    checks: list[tuple[str, Callable[[], str]]] = [
        ("NRI v1.20 county table", lambda: check_nri(args.nri_zip)),
        ("Open-Meteo archive Denver 2025", check_open_meteo),
        ("NWS active alerts (nationwide)", check_nws),
    ]
    failed = 0
    for label, check in checks:
        try:
            print(f"PASS  {label}: {check()}")
        except Skip as e:
            print(f"SKIP  {label}: {e}")
        except Exception as e:  # report every source, don't stop at the first failure
            failed += 1
            print(f"FAIL  {label}: {type(e).__name__}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
