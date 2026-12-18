"""Settings from env (repo-root .env is loaded). Paths default to the repo's data/ folder."""

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]  # server/src/app/config.py -> repo root
DATA_DIR = REPO_ROOT / "data"

load_dotenv(REPO_ROOT / ".env")

DB_PATH = Path(os.environ.get("DB_PATH") or DATA_DIR / "app.db")
HAS_ANTHROPIC_KEY = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())  # mock/real switch (main.py)
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL") or "claude-sonnet-5-5"
CLAUDE_MAX_TOKENS = int(os.environ.get("CLAUDE_MAX_TOKENS") or 4096)
CLAUDE_MAX_TOOL_ROUNDS = int(os.environ.get("CLAUDE_MAX_TOOL_ROUNDS") or 6)
DOMINANT_TIE_ORDER = ("winter", "hurricane", "flood", "tornado")  # dominant_hazard tie-break
SNOW_DAY_MIN_CM = 0.0   # snow day: daily snowfall_sum > this (cm)
FREEZE_DAY_MAX_C = 0.0  # freeze day: daily temperature_2m_min < this (deg C)
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
OPEN_METEO_FIRST_YEAR = 1940  # archive start
HUBS_PATH = DATA_DIR / "hubs.json"
NRI_ZIP_PATH = DATA_DIR / "raw" / "NRI_Table_Counties.zip"
NRI_SUBSET_PATH = DATA_DIR / "nri_counties_subset.csv"
NRI_META_PATH = DATA_DIR / "nri_counties_subset.meta.json"
NRI_SOURCE_URL = (
    "https://hazards.fema.gov/nri/Content/StaticDocuments/DataDownload/"
    "NRI_Table_Counties/NRI_Table_Counties.zip"
)
