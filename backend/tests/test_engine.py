from datetime import date, timedelta

import pytest

from dueahead.engine import build_plan, replan_missed_session, usable_minutes
from dueahead.fixtures import get_scenario, verified_assessments
from dueahead.models import Assessment, ChangeKind, DailyCapacity, RiskState

TODAY = date(2026, 7, 20)


def complete_fixture():
    scenario = get_scenario(TODAY)
    verified_ids = {
        proposal.id
        for draft in scenario.assessment_drafts
        for proposal in draft.proposals
    }
    assessments = verified_assessments(scenario, verified_ids)
    return scenario, assessments


def test_safety_buffer_rounds_down_to_fifteen_minutes() -> None:
    capacity = DailyCapacity(day=TODAY, raw_minutes=120)
    assert usable_minutes(capacity, 15) == 90
    assert usable_minutes(capacity.model_copy(update={"protected": True}), 15) == 0


def test_fixture_exposes_known_shortfall() -> None:
    scenario, assessments = complete_fixture()

    result = build_plan(assessments, scenario.default_capacities, TODAY)

    assert sum(item.minutes for item in result.unallocated_work) == 330
    assert [(item.assessment_id, item.minutes) for item in result.unallocated_work] == [
        ("sta302-report", 120),
        ("psy220-essay", 210),
    ]
    assert result.weekly_risks[0].state == RiskState.INFEASIBLE
    assert result.weekly_risks[0].deficit_minutes == 120
    assert result.weekly_risks[1].state == RiskState.INFEASIBLE
    assert result.weekly_risks[1].deficit_minutes == 210
    assert result.weekly_risks[2].state == RiskState.ON_TRACK


def test_plan_respects_capacity_protected_days_and_deadlines() -> None:
    scenario, assessments = complete_fixture()
    result = build_plan(assessments, scenario.default_capacities, TODAY)
    assessment_by_id = {item.id: item for item in assessments}
    capacity_by_day = {item.day: item for item in scenario.default_capacities}

    totals: dict[date, int] = {}
    for session in result.sessions:
        totals[session.day] = totals.get(session.day, 0) + session.planned_minutes
        assert session.day <= assessment_by_id[session.assessment_id].official_deadline
        assert not capacity_by_day[session.day].protected

    for day, planned in totals.items():
        assert planned <= usable_minutes(capacity_by_day[day], 15)


def test_effort_is_conserved_between_sessions_and_unallocated_work() -> None:
    scenario, assessments = complete_fixture()
    result = build_plan(assessments, scenario.default_capacities, TODAY)

    for assessment in assessments:
        planned = sum(
            item.planned_minutes
            for item in result.sessions
            if item.assessment_id == assessment.id
        )
        unallocated = sum(
            item.minutes
            for item in result.unallocated_work
            if item.assessment_id == assessment.id
        )
        assert planned + unallocated == assessment.remaining_minutes


def test_missed_session_replan_preserves_every_other_session() -> None:
    scenario, assessments = complete_fixture()
    original = build_plan(assessments, scenario.default_capacities, TODAY)
    missed = original.sessions[0]

    result = replan_missed_session(
        assessments,
        scenario.default_capacities,
        original,
        missed.id,
    )

    original_unchanged = {
        (item.id, item.day, item.planned_minutes)
        for item in original.sessions
        if item.id != missed.id
    }
    replanned_unchanged = {
        (item.id, item.day, item.planned_minutes)
        for item in result.plan.sessions
        if item.id != missed.id
    }
    assert original_unchanged <= replanned_unchanged
    assert len(
        [change for change in result.changes if change.kind == ChangeKind.KEPT]
    ) == len(original.sessions) - 1
    assert result.plan.weekly_risks[0].deficit_minutes == 210


def test_unknown_missed_session_is_rejected() -> None:
    scenario, assessments = complete_fixture()
    original = build_plan(assessments, scenario.default_capacities, TODAY)

    with pytest.raises(ValueError, match="does not exist"):
        replan_missed_session(
            assessments,
            scenario.default_capacities,
            original,
            "not-a-session",
        )


def test_replan_moves_lower_priority_work_only_when_it_can_recover() -> None:
    assessments = [
        Assessment(
            id="urgent",
            course_code="CSC263",
            title="Urgent problem set",
            official_deadline=TODAY + timedelta(days=1),
            grade_weight=25,
            remaining_minutes=90,
        ),
        Assessment(
            id="later",
            course_code="PSY220",
            title="Later essay",
            official_deadline=TODAY + timedelta(days=2),
            grade_weight=15,
            remaining_minutes=90,
        ),
    ]
    capacities = [
        DailyCapacity(day=TODAY + timedelta(days=offset), raw_minutes=120)
        for offset in range(3)
    ]
    original = build_plan(assessments, capacities, TODAY)
    missed = next(item for item in original.sessions if item.assessment_id == "urgent")

    result = replan_missed_session(
        assessments,
        capacities,
        original,
        missed.id,
    )

    urgent = next(
        item for item in result.plan.sessions if item.assessment_id == "urgent"
    )
    later = next(item for item in result.plan.sessions if item.assessment_id == "later")
    assert urgent.day == TODAY + timedelta(days=1)
    assert later.day == TODAY + timedelta(days=2)
    assert result.plan.unallocated_work == []
    assert sum(change.kind == ChangeKind.MOVED for change in result.changes) == 2
