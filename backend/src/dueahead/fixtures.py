from __future__ import annotations

from datetime import date, timedelta

from .models import (
    Assessment,
    AssessmentDraft,
    DailyCapacity,
    FieldProposal,
    Scenario,
    SourceDocument,
)

SCENARIO_ID = "midterm-crunch"

_ASSESSMENTS = (
    {
        "id": "csc263-problem-set",
        "course_code": "CSC263",
        "title": "Problem Set 2",
        "deadline_offset": 3,
        "grade_weight": 15,
        "remaining_minutes": 300,
        "page": 3,
        "deadline_quote": "Problem Set 2 is due Thursday at 11:59 PM.",
        "weight_quote": "Problem sets: 15% each.",
        "effort_quote": "Students should budget approximately five hours per problem set.",
    },
    {
        "id": "sta302-report",
        "course_code": "STA302",
        "title": "Regression Report",
        "deadline_offset": 6,
        "grade_weight": 20,
        "remaining_minutes": 540,
        "page": 5,
        "deadline_quote": "The regression report is due Sunday at 9:00 PM.",
        "weight_quote": "Regression report — 20% of the final grade.",
        "effort_quote": "Plan for roughly nine hours across analysis, writing, and revision.",
    },
    {
        "id": "psy220-essay",
        "course_code": "PSY220",
        "title": "Research Essay",
        "deadline_offset": 10,
        "grade_weight": 25,
        "remaining_minutes": 600,
        "page": 7,
        "deadline_quote": "Research essays must be submitted by Thursday at 5:00 PM.",
        "weight_quote": "Research essay: 25%.",
        "effort_quote": "A complete essay normally requires about ten hours of focused work.",
    },
)

_TWO_WEEK_CAPACITY = (
    120,
    180,
    0,
    120,
    180,
    180,
    120,
    120,
    180,
    0,
    180,
    120,
    180,
    120,
)
_RAW_CAPACITY = _TWO_WEEK_CAPACITY * 2
_PROTECTED_OFFSETS = {2, 9}


def _proposal(
    assessment_id: str,
    field_name: str,
    value: str | int,
    page: int,
    quote: str,
    confidence: float,
) -> FieldProposal:
    return FieldProposal(
        id=f"{assessment_id}:{field_name}",
        assessment_id=assessment_id,
        field_name=field_name,
        proposed_value=value,
        source_document_id="synthetic-midterm-syllabus",
        source_page=page,
        source_text=quote,
        confidence=confidence,
    )


def get_scenario(today: date) -> Scenario:
    drafts: list[AssessmentDraft] = []
    for item in _ASSESSMENTS:
        assessment_id = str(item["id"])
        deadline = today + timedelta(days=int(item["deadline_offset"]))
        proposals = [
            _proposal(
                assessment_id,
                "official_deadline",
                deadline.isoformat(),
                int(item["page"]),
                str(item["deadline_quote"]),
                0.97,
            ),
            _proposal(
                assessment_id,
                "grade_weight",
                int(item["grade_weight"]),
                int(item["page"]),
                str(item["weight_quote"]),
                0.94,
            ),
            _proposal(
                assessment_id,
                "remaining_minutes",
                int(item["remaining_minutes"]),
                int(item["page"]),
                str(item["effort_quote"]),
                0.82,
            ),
        ]
        drafts.append(
            AssessmentDraft(
                id=assessment_id,
                course_code=str(item["course_code"]),
                title=str(item["title"]),
                proposals=proposals,
            )
        )

    capacities = [
        DailyCapacity(
            day=today + timedelta(days=offset),
            raw_minutes=minutes,
            protected=offset % 14 in _PROTECTED_OFFSETS,
        )
        for offset, minutes in enumerate(_RAW_CAPACITY)
    ]

    return Scenario(
        id=SCENARIO_ID,
        today=today,
        source_document=SourceDocument(
            id="synthetic-midterm-syllabus",
            name="Sample Midterm Syllabi.pdf",
            page_count=9,
        ),
        assessment_drafts=drafts,
        default_capacities=capacities,
        expected_deficit_minutes=330,
    )


def verified_assessments(scenario: Scenario, verified_field_ids: set[str]) -> list[Assessment]:
    assessments: list[Assessment] = []
    required_fields = {"official_deadline", "grade_weight", "remaining_minutes"}

    for draft in scenario.assessment_drafts:
        accepted = {
            proposal.field_name: proposal
            for proposal in draft.proposals
            if proposal.id in verified_field_ids
        }
        if set(accepted) != required_fields:
            continue
        assessments.append(
            Assessment(
                id=draft.id,
                course_code=draft.course_code,
                title=draft.title,
                official_deadline=date.fromisoformat(
                    str(accepted["official_deadline"].proposed_value)
                ),
                grade_weight=float(accepted["grade_weight"].proposed_value),
                remaining_minutes=int(accepted["remaining_minutes"].proposed_value),
                earliest_start=scenario.today,
            )
        )

    return assessments
