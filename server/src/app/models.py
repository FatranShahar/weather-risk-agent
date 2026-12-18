"""All Pydantic models. Only what step 1 needs so far."""

from typing import Literal

from pydantic import BaseModel, Field

DataStatus = Literal["ok", "missing", "stale", "not_applicable"]
Region = Literal["Midwest", "Northeast", "South", "West"]  # US Census regions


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
