"""Ingest CLI: uv run python -m app.ingest nri"""

import argparse

from app import config
from app.db import connect
from app.ingest import nri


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


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.ingest")
    parser.add_argument("source", choices=["nri"])
    parser.parse_args()
    run_nri()


if __name__ == "__main__":
    main()
