import sqlite3
from datetime import date, timedelta

import httpx

from app import config
from app.ingest import open_meteo
from app.models import GetWeatherStatInput, GetWeatherStatOutput
from app.scoring import day_share, pct1
from app.tools.base import ToolError, resolve_hub

# metric -> (daily_weather column, threshold, test, definition)
METRICS = {
    "snow_days_pct": ("snowfall_cm", config.SNOW_DAY_MIN_CM, lambda v: v > config.SNOW_DAY_MIN_CM,
                      f"snow day = daily snowfall_sum > {config.SNOW_DAY_MIN_CM} cm"),
    "freeze_days_pct": ("tmin_c", config.FREEZE_DAY_MAX_C, lambda v: v < config.FREEZE_DAY_MAX_C,
                        f"freeze day = daily minimum 2 m temperature < {config.FREEZE_DAY_MAX_C} °C"),
}


class GetWeatherStat:
    name = "get_weather_stat"
    description = (
        "Share of days in a calendar year at a hub's location that were snow days or freezing days, from daily "
        "Open-Meteo archive data. Returns value (%), numerator, denominator, missing days, the definition used "
        "and whether the year is partial. Use for questions like 'what percentage of days had snowfall'."
    )
    input_model = GetWeatherStatInput

    def run(self, args: GetWeatherStatInput, conn: sqlite3.Connection) -> GetWeatherStatOutput:
        hub = resolve_hub(conn, args.hub_id)
        today = date.today()
        if args.year > today.year:
            raise ToolError("future_year", f"{args.year} is in the future; only past and current years have data.",
                            {"current_year": today.year})
        if args.year < config.OPEN_METEO_FIRST_YEAR:
            raise ToolError("year_out_of_range", f"The archive starts in {config.OPEN_METEO_FIRST_YEAR}.")
        start, end, partial = open_meteo.year_period(args.year, today)
        if end < start:
            raise ToolError("no_data_yet", f"No completed days in {args.year} yet.")
        try:
            open_meteo.ensure_cached(conn, hub, start, end)
        except (httpx.HTTPError, ValueError) as e:
            raise ToolError("weather_unavailable", f"Could not fetch Open-Meteo data: {e}") from e

        column, threshold, is_event, definition = METRICS[args.metric]
        rows = open_meteo.load_daily(conn, hub.hub_id, start, end)
        days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        values = [rows[d][column] if d in rows else None for d in days]  # absent or NULL -> missing
        numerator, denominator, missing = day_share(values, is_event)
        return GetWeatherStatOutput(
            source=open_meteo.SOURCE, hub_id=hub.hub_id, metric=args.metric, year=args.year,
            period_start=start.isoformat(), period_end=end.isoformat(), partial_year=partial,
            value=pct1(numerator, denominator), numerator=numerator, denominator=denominator,
            missing_days=missing, threshold=threshold, definition=definition,
        )


TOOL = GetWeatherStat()
