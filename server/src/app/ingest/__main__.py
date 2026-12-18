"""Ingest CLI: uv run python -m app.ingest nri | open_meteo [--year 2025] | refresh"""

import argparse
import json
from datetime import date

from app import config
from app.db import connect
from app.ingest import nri, open_meteo
from app.tools.base import all_hubs


def run_nri() -> None:
    if config.NRI_ZIP_PATH.exists():
        n = nri.build_subset(config.NRI_ZIP_PATH, config.NRI_SUBSET_PATH, config.NRI_META_PATH, config.NRI_SOURCE_URL)
        print(f"built {config.NRI_SUBSET_PATH.name} from {config.NRI_ZIP_PATH.name}: {n} counties")
    else:
        print(f"{config.NRI_ZIP_PATH.name} not found, using committed {config.NRI_SUBSET_PATH.name}")
    conn = connect(config.DB_PATH)
    try:
        n = nri.ingest(conn, config.NRI_SUBSET_PATH, config.HUBS_PATH)
    finally:
        conn.close()
    print(f"nri_county: {n} rows -> {config.DB_PATH}")


def run_open_meteo(year: int) -> None:
    conn = connect(config.DB_PATH)
    try:
        hubs = all_hubs(conn)
        if not hubs:
            raise SystemExit("no hubs in the database; run `python -m app.ingest nri` first")
        fetched = open_meteo.prefetch(conn, hubs, year)
        (rows,) = conn.execute("SELECT count(*) FROM daily_weather WHERE date LIKE ?", (f"{year}-%",)).fetchone()
    finally:
        conn.close()
    print(f"open_meteo {year}: fetched {fetched} of {len(hubs)} hubs (rest cached); daily_weather rows for {year}: {rows}")


def run_refresh_cli() -> None:
    from app.refresh import run_refresh

    conn = connect(config.DB_PATH)
    try:
        result = run_refresh(conn)
    finally:
        conn.close()
    print(json.dumps(result, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.ingest")
    parser.add_argument("source", choices=["nri", "open_meteo", "refresh"],
                        help="refresh = NWS active alerts + score snapshot + band-change alerts (as the scheduler does)")
    parser.add_argument("--year", type=int, default=date.today().year - 1, help="open_meteo: past year to prefetch")
    args = parser.parse_args()
    if args.source == "nri":
        run_nri()
    elif args.source == "refresh":
        run_refresh_cli()
    else:
        run_open_meteo(args.year)


if __name__ == "__main__":
    main()
