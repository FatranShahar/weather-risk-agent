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

# --- current (operational) score layer: NWS active alerts, scheduled refresh, band-change alerts ---
NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"
NWS_CONTACT = os.environ.get("NWS_CONTACT", "").strip()  # NWS asks for a contact in the User-Agent
NWS_USER_AGENT = f"weather-risk-agent ({NWS_CONTACT})" if NWS_CONTACT else "weather-risk-agent"
REFRESH_INTERVAL_MINUTES = int(os.environ.get("REFRESH_INTERVAL_MINUTES") or 1440)
ALERT_WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "").strip()
# current_g = max(baseline_g, floor of the most severe active alert mapped to g). Uncalibrated judgement values.
SEVERITY_FLOORS = {"Extreme": 100.0, "Severe": 90.0, "Moderate": 75.0, "Minor": 60.0}  # "Unknown" -> no floor
# bands on current_composite: Low < 40 <= Medium < 70 <= High < 90 <= Extreme
BAND_LIMITS = (("Low", 40.0), ("Medium", 70.0), ("High", 90.0))
BAND_TOP = "Extreme"
# NWS event name -> hazard group. Unmapped events are stored and shown, but don't change the score.
NWS_EVENT_GROUP = {
    **dict.fromkeys(["Winter Storm Warning", "Winter Storm Watch", "Winter Weather Advisory", "Blizzard Warning",
                     "Ice Storm Warning", "Freezing Rain Advisory", "Lake Effect Snow Warning", "Extreme Cold Warning",
                     "Extreme Cold Watch", "Cold Weather Advisory", "Wind Chill Warning", "Wind Chill Watch",
                     "Wind Chill Advisory"], "winter"),
    **dict.fromkeys(["Hurricane Warning", "Hurricane Watch", "Tropical Storm Warning", "Tropical Storm Watch",
                     "Storm Surge Warning", "Storm Surge Watch", "Extreme Wind Warning"], "hurricane"),
    **dict.fromkeys(["Flood Warning", "Flood Watch", "Flood Advisory", "Flash Flood Warning", "Flash Flood Watch",
                     "Coastal Flood Warning", "Coastal Flood Watch", "Coastal Flood Advisory",
                     "Lakeshore Flood Warning", "Lakeshore Flood Watch", "Lakeshore Flood Advisory"], "flood"),
    **dict.fromkeys(["Tornado Warning", "Tornado Watch"], "tornado"),
}
