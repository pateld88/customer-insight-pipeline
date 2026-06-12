from pydantic import BaseModel, field_validator
from typing import Literal, Optional


class RawEvent(BaseModel):
    event_id: str
    customer_id: Optional[str]
    session_id: str
    type: str
    url: Optional[str] = None
    ts: str
    user_agent: str
    scroll_depth: Optional[float] = None
    target: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    text: Optional[str] = None


class IssueLog(BaseModel):
    event_id: str
    issue_type: Literal["duplicate", "missing_customer_id", "malformed_timestamp", "suspicious_bot", "injection_attempt"]
    detail: str


class CleanResult(BaseModel):
    clean_events: list[RawEvent]
    issues: list[IssueLog]


class CustomerProfile(BaseModel):
    customer_id: str
    total_events: int
    session_count: int
    pages_visited: list[str]
    clicked_high_intent: bool
    made_purchase: bool
    purchase_amount: float
    has_deep_scroll: bool
    suspicious_flags: list[str]
    session_duration_seconds: float


class CustomerInsight(BaseModel):
    customer_id: str
    summary: str
    engagement_level: Literal["low", "medium", "high"]
    risk_flags: list[str]
    confidence: float
    recommended_follow_up: str

    @field_validator("confidence")
    @classmethod
    def confidence_in_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("confidence must be between 0.0 and 1.0")
        return v


class PipelineReport(BaseModel):
    total_raw_events: int
    clean_events_count: int
    issues: list[IssueLog]
    insights: list[CustomerInsight]
