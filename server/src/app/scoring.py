"""Pure scoring functions, no I/O. See PLAN.md, KPI."""

import math
from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence

from app.models import DataStatus, HazardCode, HazardGroup, HazardInput, HazardScore, Hub, HubRef, HubRisk, Method

GROUPS: dict[HazardGroup, tuple[HazardCode, ...]] = {
    "winter": ("WNTW", "ISTM", "CWAV"),
    "hurricane": ("HRCN",),
    "flood": ("IFLD", "CFLD"),
    "tornado": ("TRND",),
}
HAZARDS: tuple[HazardCode, ...] = tuple(c for codes in GROUPS.values() for c in codes)

# Technical Documentation §5.2.2: only Inland Flooding is a county-level event count; the rest are
# area-weighted aggregations of block/fishnet rates. IFLD is divided by county area before ranking.
METHOD: dict[HazardCode, Method] = {
    c: "county_reported_events_per_area" if c == "IFLD" else "area_weighted_rate" for c in HAZARDS
}
IFLD_CAVEAT = (
    "Inland flooding is ranked on NRI county-reported flood event-days per square mile. Flood reports "
    "concentrate in populous counties (Spearman rho = 0.45 with population), so urban counties may rank "
    "higher partly because of reporting, not only exposure."
)
CFLD_CAVEAT = (
    "NRI coastal flooding includes the Great Lakes shoreline (NRI Technical Documentation v1.20, Coastal "
    "Flooding), so Great Lakes counties can have coastal flood exposure."
)


def percentile_ranks(values: Sequence[float]) -> list[float]:
    """pctl(x) = 100 * count(v < x) / N over `values` (the non-missing population).

    The minimum gets 0, the maximum stays < 100, and ties share one rank.
    """
    ordered = sorted(values)
    n = len(ordered)
    return [100.0 * bisect_left(ordered, x) / n for x in values]


def ranking_value(code: HazardCode, afreq: float, area_sq_mi: float) -> float:
    """The value a hazard is percentile-ranked on: afreq, or afreq / area for county event counts."""
    return afreq / area_sq_mi if METHOD[code] == "county_reported_events_per_area" else afreq


def floor1(x: float | None) -> float | None:
    """Floor to 1 decimal (99.97 -> 99.9, never shows 100). Epsilon guards 0.3 -> 0.29999..."""
    return None if x is None else math.floor(x * 10 + 1e-9) / 10


def group_score(group: HazardGroup, pctls: Mapping[HazardCode, float | None]) -> float | None:
    """winter = mean, flood = max, single-input groups = the input. Any missing input -> None."""
    values = [pctls[c] for c in GROUPS[group]]
    if any(v is None for v in values):
        return None
    return sum(values) / len(values) if group == "winter" else max(values)


def group_status(statuses: Sequence[DataStatus]) -> DataStatus:
    if "missing" in statuses:
        return "missing"
    if all(s == "not_applicable" for s in statuses):
        return "not_applicable"
    return "ok"


def composite(
    scores: Mapping[HazardGroup, float | None], tie_order: Sequence[HazardGroup]
) -> tuple[float | None, HazardGroup | None, float]:
    """(composite = max of available groups, dominant = argmax with ties by tie_order, completeness)."""
    available = {g: s for g, s in scores.items() if s is not None}
    completeness = len(available) / len(scores)
    if not available:
        return None, None, completeness
    best = max(available.values())
    dominant = next(g for g in tie_order if available.get(g) == best)
    return best, dominant, completeness


def hub_risk(
    hub: Hub,
    nri: Mapping[HazardCode, tuple[float | None, float | None, str, DataStatus]],
    tie_order: Sequence[HazardGroup],
) -> HubRisk:
    """Assemble HubRisk from per-hazard (afreq, pctl, rating, status). Computed at full precision,
    floored to 1 decimal only in the returned model."""
    hazards, scores = [], {}
    for group, codes in GROUPS.items():
        score = group_score(group, {c: nri[c][1] for c in codes})
        scores[group] = score
        hazards.append(HazardScore(
            group=group,
            score=floor1(score),
            data_status=group_status([nri[c][3] for c in codes]),
            inputs=[HazardInput(code=c, pctl=floor1(nri[c][1]), data_status=nri[c][3], method=METHOD[c])
                    for c in codes],
        ))
    comp, dominant, completeness = composite(scores, tie_order)
    return HubRisk(hub=HubRef.model_validate(hub.model_dump()), hazards=hazards, composite=floor1(comp), composite_is_lower_bound=completeness < 1,
                   dominant_hazard=dominant, completeness=completeness, caveats=_caveats(nri))


def _caveats(nri: Mapping[HazardCode, tuple[float | None, float | None, str, DataStatus]]) -> list[str]:
    """Fixed caveats: IFLD always (it feeds every flood score); Great Lakes note when coastal flooding applies."""
    return [IFLD_CAVEAT] + ([CFLD_CAVEAT] if nri["CFLD"][3] != "not_applicable" else [])


def day_share(values: Sequence[float | None], is_event: Callable[[float], bool]) -> tuple[int, int, int]:
    """(numerator, denominator, missing_days). Missing days (None) are excluded from the denominator."""
    present = [v for v in values if v is not None]
    return sum(1 for v in present if is_event(v)), len(present), len(values) - len(present)


def pct1(numerator: int, denominator: int) -> float | None:
    """Share in percent, rounded to 1 decimal (43/365 -> 11.8). None when there is no data."""
    return round(100 * numerator / denominator, 1) if denominator else None


# --- current (operational) layer: baseline escalated by active NWS alerts ---

def current_group_scores(
    baseline: Mapping[HazardGroup, float | None],
    alerts: Sequence[tuple[HazardGroup | None, str]],
    floors: Mapping[str, float],
) -> dict[HazardGroup, float | None]:
    """current_g = max(baseline_g, floor of each active alert mapped to g). Unmapped events (group None) and
    severities without a floor change nothing. A missing baseline group with an alert takes the alert's floor."""
    out = dict(baseline)
    for group, severity in alerts:
        floor = floors.get(severity)
        if group is None or floor is None:
            continue
        out[group] = floor if out.get(group) is None else max(out[group], floor)  # type: ignore[type-var]
    return out


def current_composite(scores: Mapping[HazardGroup, float | None]) -> float | None:
    available = [s for s in scores.values() if s is not None]
    return max(available) if available else None


def band(score: float | None, limits: Sequence[tuple[str, float]], top: str) -> str | None:
    """Low < 40 <= Medium < 70 <= High < 90 <= Extreme (limits from config)."""
    if score is None:
        return None
    return next((name for name, upper in limits if score < upper), top)
