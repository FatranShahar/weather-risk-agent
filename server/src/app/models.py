"""All Pydantic models: domain, tool I/O."""

from typing import Literal

from pydantic import BaseModel, Field

DataStatus = Literal["ok", "missing", "stale", "not_applicable"]
Region = Literal["Midwest", "Northeast", "South", "West"]  # US Census regions
HazardGroup = Literal["winter", "hurricane", "flood", "tornado"]
HazardCode = Literal["WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "CFLD", "TRND"]
Method = Literal["area_weighted_rate", "county_reported_events_per_area"]


class Hub(BaseModel):
    hub_id: str
    name: str
    city: str
    state: str = Field(pattern=r"^[A-Z]{2}$")
    county_fips: str = Field(pattern=r"^\d{5}$")
    county_name: str  # must equal NRI COUNTY for county_fips (checked at ingest)
    lat: float
    lon: float
    region: Region
    criticality: Literal["high", "medium", "low"]  # stored, not scored


class HazardInput(BaseModel):
    code: HazardCode
    afreq: float | None = Field(description="NRI annualized frequency as published; null when missing")
    pctl: float | None = Field(description="National percentile 0-100, floored to 1 decimal; null when missing")
    rating: str = Field(description="NRI *_RISKR rating as published")
    data_status: DataStatus
    method: Method


class HazardScore(BaseModel):
    group: HazardGroup
    score: float | None = Field(description="0-100, floored to 1 decimal; null when the group is missing")
    data_status: DataStatus
    inputs: list[HazardInput]
    caveats: list[str]


class HubRisk(BaseModel):
    hub: Hub
    hazards: list[HazardScore]
    composite: float | None = Field(description="max of available group scores, floored to 1 decimal")
    composite_is_lower_bound: bool = Field(description="true when completeness < 1")
    dominant_hazard: HazardGroup | None
    completeness: float = Field(description="available groups / total groups")


class ToolErrorBody(BaseModel):
    error: str
    message: str
    details: dict[str, object] = {}


# --- tool inputs / outputs ---

class ListHubsInput(BaseModel):
    region: Region | None = Field(None, description="US Census region; omit for all hubs")


class ListHubsOutput(BaseModel):
    hubs: list[Hub]


class RankHubsInput(BaseModel):
    region: Region | None = Field(None, description="US Census region; omit for all hubs")
    hazard: HazardGroup | None = Field(None, description="rank by this hazard group; omit to rank by composite")
    top_n: int = Field(5, ge=1, le=20)


class RankHubsOutput(BaseModel):
    ranked_by: Literal["composite", "winter", "hurricane", "flood", "tornado"]
    region: Region | None
    results: list[HubRisk] = Field(description="highest first; hubs whose ranked score is missing come last")


class CompareHubsInput(BaseModel):
    hub_ids: list[str] = Field(min_length=2, max_length=5, description="hub ids or exact city names")
    hazards: list[HazardGroup] | None = Field(None, description="hazard groups to focus on; omit for all")


class CompareHubsOutput(BaseModel):
    focus: list[HazardGroup]
    hubs: list[HubRisk] = Field(description="full risk per hub, in the order requested")


class GetHubRiskInput(BaseModel):
    hub_id: str = Field(description="hub id or exact city name")
