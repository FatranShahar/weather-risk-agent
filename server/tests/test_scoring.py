import pytest

from app.models import Hub
from app.scoring import (
    CFLD_CAVEAT, IFLD_CAVEAT, METHOD, composite, floor1, group_score, group_status, hub_risk, percentile_ranks, ranking_value,
)

TIE_ORDER = ("winter", "hurricane", "flood", "tornado")


# --- percentiles ---

def test_zero_minimum_gets_zero() -> None:
    assert percentile_ranks([0.0, 1.0, 2.0])[0] == 0.0


def test_max_is_below_100() -> None:
    ranks = percentile_ranks([0.5, 3.0, 1.0, 2.0])
    assert max(ranks) == 75.0  # 3 of 4 values are below the max
    assert max(ranks) < 100


def test_ties_share_rank() -> None:
    # 0,0,0 -> nothing below -> 0; both 5s have three values below -> 60
    assert percentile_ranks([0.0, 0.0, 0.0, 5.0, 5.0]) == [0.0, 0.0, 0.0, 60.0, 60.0]


def test_single_value() -> None:
    assert percentile_ranks([7.0]) == [0.0]


# --- IFLD normalization ---

def test_only_ifld_is_divided_by_area() -> None:
    assert ranking_value("IFLD", 10.0, 100.0) == 0.1
    for code in ("WNTW", "ISTM", "CWAV", "HRCN", "CFLD", "TRND"):
        assert ranking_value(code, 10.0, 100.0) == 10.0
        assert METHOD[code] == "area_weighted_rate"
    assert METHOD["IFLD"] == "county_reported_events_per_area"


# --- flooring ---

@pytest.mark.parametrize(("x", "expected"), [(99.968, 99.9), (0.3, 0.3), (72.35, 72.3), (0.0, 0.0), (None, None)])
def test_floor1(x: float | None, expected: float | None) -> None:
    assert floor1(x) == expected


# --- groups ---

def test_winter_is_mean_flood_is_max() -> None:
    assert group_score("winter", {"WNTW": 30.0, "ISTM": 60.0, "CWAV": 90.0}) == 60.0
    assert group_score("flood", {"IFLD": 40.0, "CFLD": 90.0}) == 90.0


def test_any_missing_input_makes_group_missing_not_zero() -> None:
    assert group_score("winter", {"WNTW": 30.0, "ISTM": None, "CWAV": 90.0}) is None
    assert group_score("flood", {"IFLD": 40.0, "CFLD": None}) is None


def test_not_applicable_counts_as_available_zero() -> None:
    # Not Applicable is ingested as pctl 0 with status not_applicable: the group is scored, not missing
    assert group_score("flood", {"IFLD": 40.0, "CFLD": 0.0}) == 40.0
    assert group_status(["ok", "not_applicable"]) == "ok"
    assert group_status(["not_applicable"]) == "not_applicable"
    assert group_status(["ok", "missing"]) == "missing"


# --- composite / dominant / completeness ---

def test_composite_is_max_with_full_completeness() -> None:
    assert composite({"winter": 50.0, "hurricane": 20.0, "flood": 80.0, "tornado": 70.0}, TIE_ORDER) == (80.0, "flood", 1.0)


def test_dominant_tie_broken_by_config_order() -> None:
    scores = {"winter": 10.0, "hurricane": 90.0, "flood": 90.0, "tornado": 90.0}
    assert composite(scores, TIE_ORDER)[1] == "hurricane"
    assert composite(scores, ("tornado", "flood", "hurricane", "winter"))[1] == "tornado"


def test_missing_group_excluded_and_completeness_drops() -> None:
    comp, dominant, completeness = composite({"winter": 50.0, "hurricane": None, "flood": 30.0, "tornado": None}, TIE_ORDER)
    assert (comp, dominant, completeness) == (50.0, "winter", 0.5)


def test_all_groups_missing() -> None:
    assert composite(dict.fromkeys(TIE_ORDER), TIE_ORDER) == (None, None, 0.0)


def _hub() -> Hub:
    return Hub(hub_id="T", name="T Hub", city="T", state="TX", county_fips="48113", county_name="Dallas",
               lat=0.0, lon=0.0, region="South", criticality="low")


def test_hub_risk_lower_bound_and_floored_output() -> None:
    nri = {c: (1.0, 50.0, "Relatively Low", "ok") for c in ("WNTW", "ISTM", "CWAV", "IFLD", "CFLD", "TRND")}
    nri["HRCN"] = (None, None, "Insufficient Data", "missing")
    nri["TRND"] = (1.0, 99.968, "Very High", "ok")
    r = hub_risk(_hub(), nri, TIE_ORDER)
    hurricane = next(h for h in r.hazards if h.group == "hurricane")
    assert hurricane.score is None and hurricane.data_status == "missing"
    assert r.completeness == 0.75 and r.composite_is_lower_bound
    assert r.composite == 99.9 and r.dominant_hazard == "tornado"  # floored, never shown as 100
    assert r.caveats == [IFLD_CAVEAT, CFLD_CAVEAT]  # CFLD applies (status ok) -> Great Lakes note
    flood = next(h for h in r.hazards if h.group == "flood")
    assert {i.code: i.method for i in flood.inputs} == {"IFLD": "county_reported_events_per_area", "CFLD": "area_weighted_rate"}


def test_great_lakes_caveat_only_when_coastal_flood_applies() -> None:
    nri = {c: (1.0, 50.0, "Relatively Low", "ok") for c in ("WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "TRND")}
    nri["CFLD"] = (0.0, 0.0, "Not Applicable", "not_applicable")
    assert hub_risk(_hub(), nri, TIE_ORDER).caveats == [IFLD_CAVEAT]
