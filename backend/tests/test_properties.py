from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from dueahead.engine import build_plan
from dueahead.models import Assessment, DailyCapacity

TODAY = date(2026, 7, 20)


def capacities(raw_minutes: list[int]) -> list[DailyCapacity]:
    return [
        DailyCapacity(day=TODAY + timedelta(days=index), raw_minutes=minutes)
        for index, minutes in enumerate(raw_minutes)
    ]


def assessment(effort: int) -> Assessment:
    return Assessment(
        id="test-assessment",
        course_code="TST101",
        title="Invariant Exercise",
        official_deadline=TODAY + timedelta(days=6),
        grade_weight=20,
        remaining_minutes=effort,
        earliest_start=TODAY,
    )


capacity_lists = st.lists(
    st.integers(min_value=0, max_value=480).map(lambda value: value // 15 * 15),
    min_size=7,
    max_size=7,
)


@given(capacity_lists, st.integers(min_value=15, max_value=2400))
@settings(max_examples=80)
def test_planned_and_unallocated_minutes_always_conserve_effort(
    raw_capacity: list[int],
    effort: int,
) -> None:
    result = build_plan([assessment(effort)], capacities(raw_capacity), TODAY)

    planned = sum(item.planned_minutes for item in result.sessions)
    unallocated = sum(item.minutes for item in result.unallocated_work)
    assert planned + unallocated == effort


@given(capacity_lists, st.integers(min_value=30, max_value=1800))
@settings(max_examples=60)
def test_adding_capacity_never_increases_unallocated_work(
    raw_capacity: list[int],
    effort: int,
) -> None:
    baseline = build_plan([assessment(effort)], capacities(raw_capacity), TODAY)
    expanded = list(raw_capacity)
    expanded[3] += 60
    with_more_capacity = build_plan(
        [assessment(effort)],
        capacities(expanded),
        TODAY,
    )

    baseline_missing = sum(item.minutes for item in baseline.unallocated_work)
    expanded_missing = sum(item.minutes for item in with_more_capacity.unallocated_work)
    assert expanded_missing <= baseline_missing


@given(capacity_lists, st.integers(min_value=30, max_value=1200))
@settings(max_examples=60)
def test_increasing_effort_never_reduces_unallocated_work(
    raw_capacity: list[int],
    effort: int,
) -> None:
    baseline = build_plan([assessment(effort)], capacities(raw_capacity), TODAY)
    increased = build_plan([assessment(effort + 60)], capacities(raw_capacity), TODAY)

    baseline_missing = sum(item.minutes for item in baseline.unallocated_work)
    increased_missing = sum(item.minutes for item in increased.unallocated_work)
    assert increased_missing >= baseline_missing


@given(capacity_lists, st.integers(min_value=30, max_value=1800))
@settings(max_examples=40)
def test_planning_is_deterministic(raw_capacity: list[int], effort: int) -> None:
    inputs = ([assessment(effort)], capacities(raw_capacity), TODAY)

    first = build_plan(*inputs)
    second = build_plan(*inputs)

    assert first.model_dump() == second.model_dump()
