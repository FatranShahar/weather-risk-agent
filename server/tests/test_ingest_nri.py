import pytest

from app.ingest.nri import HubValidationError, nri_long_rows, nri_value, validate_hubs
from app.models import Hub


@pytest.mark.parametrize(
    ("raw", "rating", "expected"),
    [
        ("", "Not Applicable", (0.0, "not_applicable")),
        ("0", "No Rating", (0.0, "ok")),
        ("0.0013", "No Rating", (0.0013, "ok")),  # value kept as given, not forced to 0
        ("0", "Insufficient Data", (None, "missing")),
        ("", "Insufficient Data", (None, "missing")),
        ("0.42", "Relatively High", (0.42, "ok")),
    ],
)
def test_status_from_rating(raw: str, rating: str, expected: tuple) -> None:
    assert nri_value(raw, rating) == expected


def test_blank_value_with_real_rating_fails_loudly() -> None:
    with pytest.raises(ValueError):
        nri_value("", "Very High")


def test_missing_excluded_from_percentile_population() -> None:
    def row(fips: str, value: str, rating: str) -> dict[str, str]:
        r = {"STCOFIPS": fips, "STATEABBRV": "XX", "COUNTY": fips, "NRI_VER": "December 2025"}
        for h in ("WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "CFLD", "TRND"):
            r[f"{h}_AFREQ"], r[f"{h}_RISKR"] = value, rating
        return r

    rows = [row("00001", "", "Not Applicable"), row("00002", "2", "Very High"),
            row("00003", "0", "Insufficient Data")]
    trnd = {r[0]: r for r in nri_long_rows(rows) if r[4] == "TRND"}
    assert trnd["00001"][7:] == ("not_applicable", 0.0)  # (status, pctl)
    assert trnd["00002"][7:] == ("ok", 50.0)             # N = 2, not 3
    assert trnd["00003"][5] is None and trnd["00003"][7:] == ("missing", None)


def _hub(fips: str, county: str) -> Hub:
    return Hub(hub_id="X", name="X Hub", city="X", state="TX", county_fips=fips, county_name=county,
               lat=0.0, lon=0.0, region="South", criticality="low")


def test_hub_validation_passes() -> None:
    validate_hubs([_hub("48113", "Dallas")], {"48113": "Dallas"})


def test_hub_validation_fips_not_in_nri() -> None:
    with pytest.raises(HubValidationError, match="not in NRI"):
        validate_hubs([_hub("48999", "Dallas")], {"48113": "Dallas"})


def test_hub_validation_county_name_mismatch() -> None:
    with pytest.raises(HubValidationError, match="!= NRI 'Dallas'"):
        validate_hubs([_hub("48113", "Harris")], {"48113": "Dallas"})
