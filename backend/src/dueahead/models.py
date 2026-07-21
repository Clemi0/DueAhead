from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VerificationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class RiskState(StrEnum):
    ON_TRACK = "on_track"
    TIGHT = "tight"
    AT_RISK = "at_risk"
    INFEASIBLE = "infeasible"


class ReasonCode(StrEnum):
    EARLY_DEADLINE = "early_deadline"
    LOW_SLACK = "low_slack"
    HIGH_WEIGHT = "high_weight"
    PRESERVE_FUTURE_CAPACITY = "preserve_future_capacity"
    MISSED_WORK_RECOVERY = "missed_work_recovery"


class ChangeKind(StrEnum):
    KEPT = "kept"
    MOVED = "moved"
    ADDED = "added"
    REMOVED = "removed"
    UNALLOCATED = "unallocated"


class SourceDocument(StrictModel):
    id: str
    name: str
    page_count: int = Field(gt=0)
    synthetic: bool = True


class FieldProposal(StrictModel):
    id: str
    assessment_id: str
    field_name: str
    proposed_value: str | int
    source_document_id: str
    source_page: int = Field(gt=0)
    source_text: str
    confidence: float = Field(ge=0, le=1)
    verification_status: VerificationStatus = VerificationStatus.PENDING


class AssessmentDraft(StrictModel):
    id: str
    course_code: str
    title: str
    proposals: list[FieldProposal]


class Scenario(StrictModel):
    id: str
    today: date
    source_document: SourceDocument
    assessment_drafts: list[AssessmentDraft]
    default_capacities: list[DailyCapacity]
    expected_deficit_minutes: int


class Assessment(StrictModel):
    id: str
    course_code: str
    title: str
    official_deadline: date
    grade_weight: float = Field(gt=0, le=100)
    remaining_minutes: int = Field(gt=0)
    earliest_start: date | None = None


class DailyCapacity(StrictModel):
    day: date
    raw_minutes: int = Field(ge=0, le=24 * 60)
    protected: bool = False


class Explanation(StrictModel):
    reason_codes: list[ReasonCode]
    days_remaining: int
    grade_weight: float
    assessment_remaining_minutes: int
    usable_minutes_before_deadline: int


class StudySession(StrictModel):
    id: str
    assessment_id: str
    course_code: str
    title: str
    day: date
    planned_minutes: int = Field(gt=0)
    locked: bool = False
    explanation: Explanation


class UnallocatedWork(StrictModel):
    assessment_id: str
    course_code: str
    title: str
    minutes: int = Field(gt=0)
    deadline: date
    reason: str


class WeeklyRisk(StrictModel):
    week_start: date
    week_end: date
    raw_capacity_minutes: int = Field(ge=0)
    reserved_minutes: int = Field(ge=0)
    usable_capacity_minutes: int = Field(ge=0)
    allocated_minutes: int = Field(ge=0)
    utilization_percent: float = Field(ge=0)
    minimum_slack_minutes: int
    deficit_minutes: int = Field(ge=0)
    state: RiskState


class PlanResult(StrictModel):
    today: date
    sessions: list[StudySession]
    weekly_risks: list[WeeklyRisk]
    unallocated_work: list[UnallocatedWork]


class PlanRequest(StrictModel):
    scenario_id: str
    today: date
    verified_field_ids: list[str]
    capacities: list[DailyCapacity]
    safety_buffer_percent: int = Field(default=15, ge=0, le=50)
    minimum_session_minutes: int = Field(default=30, ge=15, le=120)
    maximum_session_minutes: int = Field(default=120, ge=30, le=240)

    @model_validator(mode="after")
    def validate_session_bounds(self) -> PlanRequest:
        if self.minimum_session_minutes > self.maximum_session_minutes:
            raise ValueError("minimum session length cannot exceed maximum")
        if len({capacity.day for capacity in self.capacities}) != len(self.capacities):
            raise ValueError("capacity dates must be unique")
        return self


class ReplanRequest(StrictModel):
    plan_request: PlanRequest
    current_plan: PlanResult
    missed_session_id: str


class PlanChange(StrictModel):
    kind: ChangeKind
    session_id: str | None = None
    assessment_id: str
    minutes: int = Field(gt=0)
    from_day: date | None = None
    to_day: date | None = None
    reason: str


class ReplanResult(StrictModel):
    plan: PlanResult
    changes: list[PlanChange]
