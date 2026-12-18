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
        r = {"STCOFIPS": fips, "STATEABBRV": "XX", "COUNTY": fips, "NRI_VER": "December 2025", "AREA": "100"}
        for h in ("WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "CFLD", "TRND"):
            r[f"{h}_AFREQ"], r[f"{h}_RISKR"] = value, rating
        return r

    rows = [row("00001", "", "Not Applicable"), row("00002", "2", "Very High"),
            row("00003", "0", "Insufficient Data")]
    trnd = {r[0]: r for r in nri_long_rows(rows) if r[5] == "TRND"}
    assert trnd["00001"][8:] == ("not_applicable", 0.0)  # (status, pctl)
    assert trnd["00002"][8:] == ("ok", 50.0)             # N = 2, not 3
    assert trnd["00003"][6] is None and trnd["00003"][8:] == ("missing", None)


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


def test_ifld_percentile_uses_events_per_area() -> None:
    def row(fips: str, area: str, value: str) -> dict[str, str]:
        r = {"STCOFIPS": fips, "STATEABBRV": "XX", "COUNTY": fips, "NRI_VER": "December 2025", "AREA": area}
        for h in ("WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "CFLD", "TRND"):
            r[f"{h}_AFREQ"], r[f"{h}_RISKR"] = value, "Relatively Low"
        return r

    # same afreq everywhere; the small county has the highest IFLD density, other hazards stay tied
    rows = [row("00001", "1000", "5"), row("00002", "10", "5"), row("00003", "100", "5")]
    out = {(r[0], r[5]): r for r in nri_long_rows(rows)}
    assert [out[(f, "IFLD")][9] for f in ("00001", "00003", "00002")] == [0.0, 100 / 3, 200 / 3]
    assert {out[(f, "TRND")][9] for f in ("00001", "00002", "00003")} == {0.0}
    assert out[("00002", "IFLD")][6] == 5.0  # stored afreq is the published value, not divided
