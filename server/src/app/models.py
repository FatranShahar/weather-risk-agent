"""All Pydantic models: domain, tool I/O, agent answer, chat DTOs."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DataStatus = Literal["ok", "missing", "stale", "not_applicable"]
Region = Literal["Midwest", "Northeast", "South", "West"]  # US Census regions
HazardGroup = Literal["winter", "hurricane", "flood", "tornado"]
HazardCode = Literal["WNTW", "ISTM", "CWAV", "HRCN", "IFLD", "CFLD", "TRND"]
Method = Literal["area_weighted_rate", "county_reported_events_per_area"]
QuestionType = Literal["rank", "compare", "stat", "explain", "out_of_scope"]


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


class HubRef(BaseModel):
    """The hub fields a risk result carries; get_hub_risk returns the full Hub alongside."""
    hub_id: str
    name: str
    state: str
    region: Region


class HazardInput(BaseModel):
    # NRI afreq and the EAL-based *_RISKR rating stay in the DB and in scoring, but not in tool output:
    # the rating contradicts the percentile (DAL WNTW "Very High" at pctl 21.5) and confused the model.
    code: HazardCode
    pctl: float | None = Field(description="National percentile 0-100, floored to 1 decimal; null when missing")
    data_status: DataStatus
    method: Method


class HazardScore(BaseModel):
    group: HazardGroup
    score: float | None = Field(description="0-100, floored to 1 decimal; null when the group is missing")
    data_status: DataStatus
    inputs: list[HazardInput]


class HubRisk(BaseModel):
    hub: HubRef
    hazards: list[HazardScore]
    composite: float | None = Field(description="max of available group scores, floored to 1 decimal")
    composite_is_lower_bound: bool = Field(description="true when completeness < 1")
    dominant_hazard: HazardGroup | None
    completeness: float = Field(description="available groups / total groups")
    caveats: list[str] = Field(description="caveats for this hub's inputs; pass them on to the answer")


class ToolErrorBody(BaseModel):
    error: str
    message: str
    details: dict[str, object] = {}


# --- tool inputs / outputs ---

class ListHubsInput(BaseModel):
    region: Region | None = Field(None, description="US Census region; omit for all hubs")


class ListHubsOutput(BaseModel):
    source: str
    hubs: list[Hub]


class RankHubsInput(BaseModel):
    region: Region | None = Field(None, description="US Census region; omit for all hubs")
    hazard: HazardGroup | None = Field(None, description="rank by this hazard group; omit to rank by composite")
    top_n: int = Field(5, ge=1, le=20)


class RankHubsOutput(BaseModel):
    source: str
    ranked_by: Literal["composite", "winter", "hurricane", "flood", "tornado"]
    region: Region | None
    results: list[HubRisk] = Field(
        description="highest first; hubs whose ranked score is missing come last. When ranked by a hazard, "
        "`hazards` holds only that group; composite, dominant_hazard and caveats still cover all groups."
    )


class CompareHubsInput(BaseModel):
    hub_ids: list[str] = Field(min_length=2, max_length=5, description="hub ids or exact city names")
    hazards: list[HazardGroup] | None = Field(None, description="hazard groups to focus on; omit for all")


class ActiveAlert(BaseModel):
    event: str
    severity: str = Field(description="NWS severity: Extreme, Severe, Moderate, Minor or Unknown")
    group: HazardGroup | None = Field(description="hazard group it escalates; null = not mapped, does not change the score")
    expires: str | None


class CurrentExposure(BaseModel):
    """Today's operational exposure: the baseline (NRI) escalated by active NWS alerts in the hub's county."""
    hub_id: str
    baseline_composite: float | None = Field(description="long-term NRI composite (investment priority)")
    current_composite: float | None = Field(description="baseline escalated by active alerts (today's operational exposure)")
    current_band: Literal["Low", "Medium", "High", "Extreme"] | None
    escalated_groups: list[HazardGroup] = Field(description="groups whose current score is above baseline")
    alerts: list[ActiveAlert] = Field(description="active NWS alerts in the hub's county")
    alerts_fetched_at: str | None = Field(description="when the active alert set was last refreshed; null = never")


class CompareHubsOutput(BaseModel):
    source: str
    focus: list[HazardGroup]
    hubs: list[HubRisk] = Field(
        description="per hub, in the order requested. `hazards` holds only the focus groups; composite, "
        "dominant_hazard and caveats still cover all groups."
    )
    current: list[CurrentExposure] = Field(description="per hub, same order: baseline vs current composite and alerts")


class GetHubRiskInput(BaseModel):
    hub_id: str = Field(description="hub id or exact city name")


class GetHubRiskOutput(BaseModel):
    source: str
    hub: Hub
    risk: HubRisk
    current: CurrentExposure = Field(description="full breakdown, all hazard groups")


class GetActiveAlertsInput(BaseModel):
    region: Region | None = Field(None, description="US Census region; omit for all hubs")


class GetActiveAlertsOutput(BaseModel):
    source: str
    alerts_fetched_at: str | None = Field(description="when the active alert set was last refreshed; null = never")
    hubs_checked: int
    hubs_with_alerts: list[CurrentExposure] = Field(description="only hubs with at least one active alert in their county")


# --- agent output (structured output schema for the final turn) ---

class AgentAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")  # additionalProperties: false, required by structured outputs

    answer: str = Field(description="Answer for the analyst. Every number in it must appear in a tool result.")
    question_type: QuestionType
    hubs_referenced: list[str] = Field(description="hub_ids mentioned in the answer")
    tools_used: list[str] = Field(description="names of the tools called for this answer")
    assumptions: list[str]
    caveats: list[str] = Field(description="include every caveat string returned by the tools that applies")


# --- chat API DTOs ---

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)


Mode = Literal["real", "mock"]


class HealthResponse(BaseModel):
    mode: Mode = Field(description="real = Anthropic API, mock = deterministic rule-based client")
    model: str | None = Field(description="Claude model id in real mode; null in mock mode")
    nri_version: str
    hubs: int


class ChatResponse(BaseModel):
    reply: str
    structured: AgentAnswer


# --- weather stat tool ---

WeatherMetric = Literal["snow_days_pct", "freeze_days_pct"]


class GetWeatherStatInput(BaseModel):
    hub_id: str = Field(description="hub id or exact city name")
    metric: WeatherMetric = Field(description="snow_days_pct: share of days with snowfall; "
                                              "freeze_days_pct: share of days with minimum temperature below freezing")
    year: int = Field(description="calendar year, e.g. 2025; the current year is partial, future years are rejected")


class GetWeatherStatOutput(BaseModel):
    source: str
    hub_id: str
    metric: WeatherMetric
    year: int
    period_start: str
    period_end: str
    partial_year: bool = Field(description="true for the current year: the period ends yesterday")
    value: float | None = Field(description="numerator / denominator in percent, rounded to 1 decimal; "
                                            "null when no day has data")
    numerator: int = Field(description="days meeting the definition")
    denominator: int = Field(description="days with data (missing days excluded)")
    missing_days: int = Field(description="days in the period without data; excluded, never counted as 0")
    threshold: float
    definition: str


# --- agent result (answer + tool trace, for the service and the eval runner) ---

class ToolCall(BaseModel):
    name: str
    input: dict[str, object]
    output: str = Field(description="serialized tool result, exactly as sent to the model")
    is_error: bool
    round: int = Field(default=1, description="model response (tool round) that requested this call, from 1")
    model_text: str = Field(default="", description="text the model wrote in that same response, if any")
    repeat: bool = Field(default=False, description="same name + args as an earlier call: not re-executed")


class AgentResult(BaseModel):
    answer: AgentAnswer
    trace: list[ToolCall]
