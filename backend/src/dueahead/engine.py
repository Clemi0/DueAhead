from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from math import floor

from .models import (
    Assessment,
    ChangeKind,
    DailyCapacity,
    Explanation,
    PlanChange,
    PlanResult,
    ReasonCode,
    ReplanResult,
    RiskState,
    StudySession,
    UnallocatedWork,
    WeeklyRisk,
)

_CAPACITY_INCREMENT_MINUTES = 15


def usable_minutes(capacity: DailyCapacity, safety_buffer_percent: int) -> int:
    if capacity.protected:
        return 0
    after_buffer = capacity.raw_minutes * (100 - safety_buffer_percent) / 100
    return floor(after_buffer / _CAPACITY_INCREMENT_MINUTES) * _CAPACITY_INCREMENT_MINUTES


def _assessment_order(
    assessment: Assessment,
    usable_by_day: dict[date, int],
    today: date,
) -> tuple[date, int, float, str]:
    start = max(today, assessment.earliest_start or today)
    available = sum(
        minutes
        for day, minutes in usable_by_day.items()
        if start <= day <= assessment.official_deadline
    )
    slack = available - assessment.remaining_minutes
    return (
        assessment.official_deadline,
        slack,
        -assessment.grade_weight,
        assessment.id,
    )


def _reason_codes(
    assessment: Assessment,
    assessments: list[Assessment],
    slack: int,
) -> list[ReasonCode]:
    codes: list[ReasonCode] = []
    earliest_deadline = min(item.official_deadline for item in assessments)
    if assessment.official_deadline == earliest_deadline:
        codes.append(ReasonCode.EARLY_DEADLINE)
    if slack < 120:
        codes.append(ReasonCode.LOW_SLACK)
    if assessment.grade_weight >= 20:
        codes.append(ReasonCode.HIGH_WEIGHT)
    if assessment.official_deadline > earliest_deadline:
        codes.append(ReasonCode.PRESERVE_FUTURE_CAPACITY)
    return codes or [ReasonCode.PRESERVE_FUTURE_CAPACITY]


def _session_size(
    remaining: int,
    available: int,
    minimum: int,
    maximum: int,
) -> int:
    proposed = min(remaining, available, maximum)
    if proposed <= 0:
        return 0
    if remaining <= minimum:
        return proposed
    if proposed < minimum:
        return 0
    remainder = remaining - proposed
    if 0 < remainder < minimum and proposed - (minimum - remainder) >= minimum:
        proposed -= minimum - remainder
    return proposed


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _weekly_risks(
    assessments: list[Assessment],
    capacities: list[DailyCapacity],
    usable_by_day: dict[date, int],
    sessions: list[StudySession],
    unallocated_work: list[UnallocatedWork],
    today: date,
) -> list[WeeklyRisk]:
    if not capacities:
        return []

    raw_by_day = {
        capacity.day: 0 if capacity.protected else capacity.raw_minutes
        for capacity in capacities
    }
    allocated_by_day: dict[date, int] = defaultdict(int)
    for session in sessions:
        allocated_by_day[session.day] += session.planned_minutes

    first_week = _monday(today)
    risks: list[WeeklyRisk] = []
    for week_index in range(4):
        week_start = first_week + timedelta(days=7 * week_index)
        week_end = week_start + timedelta(days=6)
        days = [week_start + timedelta(days=offset) for offset in range(7)]
        raw = sum(raw_by_day.get(day, 0) for day in days)
        usable = sum(usable_by_day.get(day, 0) for day in days)
        allocated = sum(allocated_by_day.get(day, 0) for day in days)

        due_this_week = [
            assessment
            for assessment in assessments
            if week_start <= assessment.official_deadline <= week_end
        ]
        deficit = sum(
            item.minutes
            for item in unallocated_work
            if week_start <= item.deadline <= week_end
        )

        slacks = []
        for assessment in due_this_week:
            demand = sum(
                item.remaining_minutes
                for item in assessments
                if item.official_deadline <= assessment.official_deadline
            )
            capacity = sum(
                minutes
                for day, minutes in usable_by_day.items()
                if today <= day <= assessment.official_deadline
            )
            slacks.append(capacity - demand)
        minimum_slack = min(slacks, default=usable - allocated)
        utilization = (allocated / usable * 100) if usable else (100.0 if allocated else 0.0)

        if deficit > 0:
            state = RiskState.INFEASIBLE
        elif utilization > 90 or minimum_slack < 120:
            state = RiskState.AT_RISK
        elif utilization >= 70:
            state = RiskState.TIGHT
        else:
            state = RiskState.ON_TRACK

        risks.append(
            WeeklyRisk(
                week_start=week_start,
                week_end=week_end,
                raw_capacity_minutes=raw,
                reserved_minutes=max(0, raw - usable),
                usable_capacity_minutes=usable,
                allocated_minutes=allocated,
                utilization_percent=round(utilization, 1),
                minimum_slack_minutes=minimum_slack,
                deficit_minutes=deficit,
                state=state,
            )
        )
    return risks


def build_plan(
    assessments: list[Assessment],
    capacities: list[DailyCapacity],
    today: date,
    safety_buffer_percent: int = 15,
    minimum_session_minutes: int = 30,
    maximum_session_minutes: int = 120,
) -> PlanResult:
    usable_by_day = {
        capacity.day: usable_minutes(capacity, safety_buffer_percent)
        for capacity in capacities
        if capacity.day >= today
    }
    remaining_by_day = dict(usable_by_day)
    sessions: list[StudySession] = []
    unallocated: list[UnallocatedWork] = []
    ordered = sorted(
        assessments,
        key=lambda item: _assessment_order(item, usable_by_day, today),
    )

    for assessment in ordered:
        remaining = assessment.remaining_minutes
        start = max(today, assessment.earliest_start or today)
        eligible_days = sorted(
            day
            for day in remaining_by_day
            if start <= day <= assessment.official_deadline
        )
        available_before_deadline = sum(remaining_by_day[day] for day in eligible_days)
        slack = available_before_deadline - remaining
        session_index = 0

        for day in eligible_days:
            while remaining > 0 and remaining_by_day[day] > 0:
                size = _session_size(
                    remaining,
                    remaining_by_day[day],
                    minimum_session_minutes,
                    maximum_session_minutes,
                )
                if size == 0:
                    break
                days_remaining = max(0, (assessment.official_deadline - day).days)
                sessions.append(
                    StudySession(
                        id=f"{assessment.id}:{day.isoformat()}:{session_index}",
                        assessment_id=assessment.id,
                        course_code=assessment.course_code,
                        title=assessment.title,
                        day=day,
                        planned_minutes=size,
                        explanation=Explanation(
                            reason_codes=_reason_codes(assessment, assessments, slack),
                            days_remaining=days_remaining,
                            grade_weight=assessment.grade_weight,
                            assessment_remaining_minutes=assessment.remaining_minutes,
                            usable_minutes_before_deadline=available_before_deadline,
                        ),
                    )
                )
                session_index += 1
                remaining -= size
                remaining_by_day[day] -= size

        if remaining > 0:
            reason = (
                "The deadline has passed."
                if assessment.official_deadline < today
                else "Not enough usable capacity exists before the official deadline."
            )
            unallocated.append(
                UnallocatedWork(
                    assessment_id=assessment.id,
                    course_code=assessment.course_code,
                    title=assessment.title,
                    minutes=remaining,
                    deadline=assessment.official_deadline,
                    reason=reason,
                )
            )

    sessions.sort(key=lambda item: (item.day, item.id))
    return PlanResult(
        today=today,
        sessions=sessions,
        weekly_risks=_weekly_risks(
            assessments,
            capacities,
            usable_by_day,
            sessions,
            unallocated,
            today,
        ),
        unallocated_work=unallocated,
    )


def replan_missed_session(
    assessments: list[Assessment],
    capacities: list[DailyCapacity],
    current_plan: PlanResult,
    missed_session_id: str,
    safety_buffer_percent: int = 15,
    minimum_session_minutes: int = 30,
    maximum_session_minutes: int = 120,
) -> ReplanResult:
    missed = next(
        (session for session in current_plan.sessions if session.id == missed_session_id),
        None,
    )
    if missed is None:
        raise ValueError("missed session does not exist in the current plan")

    assessment_by_id = {item.id: item for item in assessments}
    assessment = assessment_by_id[missed.assessment_id]
    usable_by_day = {
        capacity.day: usable_minutes(capacity, safety_buffer_percent)
        for capacity in capacities
        if capacity.day >= current_plan.today
    }
    usable_by_day[missed.day] = max(
        0, usable_by_day.get(missed.day, 0) - missed.planned_minutes
    )

    kept = [session for session in current_plan.sessions if session.id != missed.id]
    occupied: dict[date, int] = defaultdict(int)
    for session in kept:
        occupied[session.day] += session.planned_minutes
    free_by_day = {
        day: max(0, minutes - occupied.get(day, 0))
        for day, minutes in usable_by_day.items()
    }

    remaining = missed.planned_minutes
    recovery_sessions: list[StudySession] = []
    eligible_days = sorted(
        day
        for day in free_by_day
        if missed.day < day <= assessment.official_deadline
    )
    recovery_index = 0
    for day in eligible_days:
        while remaining > 0 and free_by_day[day] > 0:
            size = _session_size(
                remaining,
                free_by_day[day],
                minimum_session_minutes,
                maximum_session_minutes,
            )
            if size == 0:
                break
            explanation = missed.explanation.model_copy(deep=True)
            explanation.reason_codes = list(
                dict.fromkeys(
                    [ReasonCode.MISSED_WORK_RECOVERY, *explanation.reason_codes]
                )
            )
            explanation.days_remaining = (assessment.official_deadline - day).days
            recovery_sessions.append(
                StudySession(
                    id=missed.id if recovery_index == 0 else f"{missed.id}:r{recovery_index}",
                    assessment_id=missed.assessment_id,
                    course_code=missed.course_code,
                    title=missed.title,
                    day=day,
                    planned_minutes=size,
                    explanation=explanation,
                )
            )
            recovery_index += 1
            remaining -= size
            free_by_day[day] -= size

    relocated_sessions: list[StudySession] = []
    relocation_changes: list[PlanChange] = []
    if remaining:
        missed_order = _assessment_order(assessment, usable_by_day, current_plan.today)
        candidates = sorted(
            (
                session
                for session in kept
                if not session.locked
                and missed.day < session.day <= assessment.official_deadline
                and session.planned_minutes >= remaining
                and _assessment_order(
                    assessment_by_id[session.assessment_id],
                    usable_by_day,
                    current_plan.today,
                )
                > missed_order
            ),
            key=lambda session: (session.day, session.id),
            reverse=True,
        )
        for candidate in candidates:
            candidate_assessment = assessment_by_id[candidate.assessment_id]
            simulated_free = dict(free_by_day)
            relocation_parts: list[tuple[date, int]] = []
            displaced_remaining = candidate.planned_minutes
            for day in sorted(simulated_free):
                if not candidate.day < day <= candidate_assessment.official_deadline:
                    continue
                while displaced_remaining > 0 and simulated_free[day] > 0:
                    size = _session_size(
                        displaced_remaining,
                        simulated_free[day],
                        minimum_session_minutes,
                        maximum_session_minutes,
                    )
                    if size == 0:
                        break
                    relocation_parts.append((day, size))
                    displaced_remaining -= size
                    simulated_free[day] -= size

            if displaced_remaining:
                continue

            free_by_day = simulated_free
            free_by_day[candidate.day] += candidate.planned_minutes - remaining
            kept.remove(candidate)

            recovery_explanation = missed.explanation.model_copy(deep=True)
            recovery_explanation.reason_codes = list(
                dict.fromkeys(
                    [
                        ReasonCode.MISSED_WORK_RECOVERY,
                        *recovery_explanation.reason_codes,
                    ]
                )
            )
            recovery_explanation.days_remaining = (
                assessment.official_deadline - candidate.day
            ).days
            recovery_sessions.append(
                StudySession(
                    id=(
                        missed.id
                        if recovery_index == 0
                        else f"{missed.id}:r{recovery_index}"
                    ),
                    assessment_id=missed.assessment_id,
                    course_code=missed.course_code,
                    title=missed.title,
                    day=candidate.day,
                    planned_minutes=remaining,
                    explanation=recovery_explanation,
                )
            )
            recovery_index += 1

            for index, (day, size) in enumerate(relocation_parts):
                relocated_explanation = candidate.explanation.model_copy(deep=True)
                relocated_explanation.days_remaining = (
                    candidate_assessment.official_deadline - day
                ).days
                relocated = candidate.model_copy(
                    update={
                        "id": (
                            candidate.id
                            if index == 0
                            else f"{candidate.id}:m{index}"
                        ),
                        "day": day,
                        "planned_minutes": size,
                        "explanation": relocated_explanation,
                    }
                )
                relocated_sessions.append(relocated)
                relocation_changes.append(
                    PlanChange(
                        kind=ChangeKind.MOVED if index == 0 else ChangeKind.ADDED,
                        session_id=relocated.id,
                        assessment_id=relocated.assessment_id,
                        minutes=relocated.planned_minutes,
                        from_day=candidate.day if index == 0 else None,
                        to_day=relocated.day,
                        reason="Lower-priority work moved so the earlier deadline could recover.",
                    )
                )
            remaining = 0
            break

    combined_unallocated: dict[str, UnallocatedWork] = {
        item.assessment_id: item.model_copy(deep=True)
        for item in current_plan.unallocated_work
    }
    if remaining:
        existing = combined_unallocated.get(assessment.id)
        if existing:
            existing.minutes += remaining
            existing.reason = "A missed session could not be recovered before the deadline."
        else:
            combined_unallocated[assessment.id] = UnallocatedWork(
                assessment_id=assessment.id,
                course_code=assessment.course_code,
                title=assessment.title,
                minutes=remaining,
                deadline=assessment.official_deadline,
                reason="A missed session could not be recovered before the deadline.",
            )

    new_sessions = sorted(
        [*kept, *recovery_sessions, *relocated_sessions],
        key=lambda item: (item.day, item.id),
    )
    new_plan = PlanResult(
        today=current_plan.today,
        sessions=new_sessions,
        weekly_risks=_weekly_risks(
            assessments,
            capacities,
            usable_by_day,
            new_sessions,
            list(combined_unallocated.values()),
            current_plan.today,
        ),
        unallocated_work=sorted(
            combined_unallocated.values(),
            key=lambda item: (item.deadline, item.assessment_id),
        ),
    )

    changes = [
        PlanChange(
            kind=ChangeKind.KEPT,
            session_id=session.id,
            assessment_id=session.assessment_id,
            minutes=session.planned_minutes,
            from_day=session.day,
            to_day=session.day,
            reason="This session still fits, so it was preserved.",
        )
        for session in kept
    ]
    changes.extend(relocation_changes)
    recovered_minutes = sum(item.planned_minutes for item in recovery_sessions)
    for index, session in enumerate(recovery_sessions):
        changes.append(
            PlanChange(
                kind=ChangeKind.MOVED if index == 0 else ChangeKind.ADDED,
                session_id=session.id,
                assessment_id=session.assessment_id,
                minutes=session.planned_minutes,
                from_day=missed.day if index == 0 else None,
                to_day=session.day,
                reason="Missed work moved to the nearest available day before its deadline.",
            )
        )
    if remaining:
        changes.append(
            PlanChange(
                kind=ChangeKind.UNALLOCATED,
                assessment_id=missed.assessment_id,
                minutes=remaining,
                from_day=missed.day,
                reason="No usable capacity remains before the official deadline.",
            )
        )
    elif recovered_minutes == 0:
        changes.append(
            PlanChange(
                kind=ChangeKind.REMOVED,
                session_id=missed.id,
                assessment_id=missed.assessment_id,
                minutes=missed.planned_minutes,
                from_day=missed.day,
                reason="The missed session was removed.",
            )
        )

    return ReplanResult(plan=new_plan, changes=changes)
