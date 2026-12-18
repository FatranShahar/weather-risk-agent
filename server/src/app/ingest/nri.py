"""FEMA NRI v1.20 county table -> committed subset CSV -> SQLite (long format).

Status comes from the *_RISKR rating, not the value (see PLAN.md, KPI).
"""

import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path

from app.models import DataStatus, Hub
from app.scoring import HAZARDS, percentile_ranks, ranking_value

ID_COLUMNS = ("STCOFIPS", "STATEABBRV", "COUNTY", "NRI_VER", "AREA")
SUBSET_COLUMNS = (
    *ID_COLUMNS,
    *(f"{h}_AFREQ" for h in HAZARDS),
    *(f"{h}_RISKR" for h in HAZARDS),
)


class HubValidationError(ValueError):
    pass


def build_subset(zip_path: Path, subset_path: Path, meta_path: Path, source_url: str) -> int:
    """Write the committed subset CSV + .meta.json from the downloaded zip. Returns row count."""
    data = zip_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        version = _dictionary_version(zf)
        with zf.open("NRI_Table_Counties.csv") as f:
            rows = list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")))
    rows.sort(key=lambda r: r["STCOFIPS"])
    with subset_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUBSET_COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    meta = {
        "source_url": source_url,
        "version": version,
        "nri_ver": sorted({r["NRI_VER"] for r in rows}),
        "download_date": date.fromtimestamp(zip_path.stat().st_mtime).isoformat(),
        "zip_sha256": hashlib.sha256(data).hexdigest(),
        "rows": len(rows),
        "columns": list(SUBSET_COLUMNS),
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return len(rows)


def _dictionary_version(zf: zipfile.ZipFile) -> str:
    text = zf.read("NRIDataDictionary.csv").decode("utf-8-sig")
    versions = {r["Version"] for r in csv.DictReader(io.StringIO(text))}
    if len(versions) != 1:
        raise ValueError(f"expected one data dictionary version, got {sorted(versions)}")
    return versions.pop()


def nri_value(raw: str, rating: str) -> tuple[float | None, DataStatus]:
    """Map one NRI cell + its *_RISKR rating to (value, status).

    The rating only detects two cases; any other rating (incl. "No Rating") keeps the value as given.
    """
    raw = raw.strip()
    if rating == "Insufficient Data":
        return None, "missing"
    if rating == "Not Applicable":
        if raw and float(raw) != 0:
            raise ValueError(f"rating {rating!r} with non-zero value {raw!r}")
        return 0.0, "not_applicable"
    return float(raw), "ok"  # blank value with any other rating raises: fail loudly


def load_subset(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_hubs(path: Path) -> list[Hub]:
    return [Hub.model_validate(h) for h in json.loads(path.read_text(encoding="utf-8"))]


def validate_hubs(hubs: list[Hub], nri_names: dict[str, str]) -> None:
    """Every hub's FIPS must exist in NRI and its county_name must equal NRI's COUNTY."""
    errors = []
    for hub in hubs:
        nri_name = nri_names.get(hub.county_fips)
        if nri_name is None:
            errors.append(f"{hub.hub_id}: FIPS {hub.county_fips} not in NRI")
        elif nri_name != hub.county_name:
            errors.append(f"{hub.hub_id}: county_name {hub.county_name!r} != NRI {nri_name!r} ({hub.county_fips})")
    if errors:
        raise HubValidationError("hub validation failed:\n  " + "\n  ".join(errors))


def nri_long_rows(rows: list[dict[str, str]]) -> list[tuple]:
    """Long-format rows with value, rating, status and per-hazard national percentile.

    The percentile is taken over scoring.ranking_value (afreq, or afreq / AREA for IFLD).
    """
    out = []
    for h in HAZARDS:
        cells = [(r, *nri_value(r[f"{h}_AFREQ"], r[f"{h}_RISKR"])) for r in rows]
        present = [ranking_value(h, v, float(r["AREA"])) for r, v, s in cells if s != "missing"]
        pctls = iter(percentile_ranks(present))
        for r, value, status in cells:
            pctl = None if status == "missing" else next(pctls)
            out.append((r["STCOFIPS"], r["STATEABBRV"], r["COUNTY"], r["NRI_VER"], float(r["AREA"]),
                        h, value, r[f"{h}_RISKR"], status, pctl))
    return out


def ingest(conn: sqlite3.Connection, subset_path: Path, hubs_path: Path) -> int:
    """Validate hubs against NRI, then replace hubs + nri_county. Returns nri_county row count."""
    started = datetime.now(UTC).isoformat()
    rows = load_subset(subset_path)
    hubs = load_hubs(hubs_path)
    validate_hubs(hubs, {r["STCOFIPS"]: r["COUNTY"] for r in rows})
    long_rows = nri_long_rows(rows)
    with conn:
        conn.execute("DELETE FROM nri_county")
        conn.executemany("INSERT INTO nri_county VALUES (?,?,?,?,?,?,?,?,?,?)", long_rows)
        conn.execute("DELETE FROM hubs")
        conn.executemany(
            "INSERT INTO hubs VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(h.hub_id, h.name, h.city, h.state, h.county_fips, h.county_name,
              h.lat, h.lon, h.region, h.criticality) for h in hubs],
        )
        conn.execute(
            "INSERT INTO refresh_runs VALUES ('nri', ?, ?, 'ok', ?)",
            (started, datetime.now(UTC).isoformat(), len(long_rows)),
        )
    return len(long_rows)
