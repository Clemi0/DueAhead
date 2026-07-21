from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .engine import build_plan, replan_missed_session
from .fixtures import SCENARIO_ID, get_scenario, verified_assessments
from .models import PlanRequest, PlanResult, ReplanRequest, ReplanResult, Scenario

app = FastAPI(
    title="DueAhead API",
    version="0.1.0",
    description="Stateless academic feasibility and stable-replanning API.",
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "DUEAHEAD_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/scenario", response_model=Scenario)
def scenario(
    today: date = Query(default_factory=date.today),
) -> Scenario:
    return get_scenario(today)


def _validated_assessments(request: PlanRequest):
    if request.scenario_id != SCENARIO_ID:
        raise HTTPException(status_code=404, detail="Unknown scenario")
    source = get_scenario(request.today)
    return verified_assessments(source, set(request.verified_field_ids))


@app.post("/api/plan", response_model=PlanResult)
def plan(request: PlanRequest) -> PlanResult:
    assessments = _validated_assessments(request)
    if not assessments:
        raise HTTPException(
            status_code=422,
            detail="Verify all required fields for at least one assessment.",
        )
    return build_plan(
        assessments=assessments,
        capacities=request.capacities,
        today=request.today,
        safety_buffer_percent=request.safety_buffer_percent,
        minimum_session_minutes=request.minimum_session_minutes,
        maximum_session_minutes=request.maximum_session_minutes,
    )


@app.post("/api/replan", response_model=ReplanResult)
def replan(request: ReplanRequest) -> ReplanResult:
    assessments = _validated_assessments(request.plan_request)
    try:
        return replan_missed_session(
            assessments=assessments,
            capacities=request.plan_request.capacities,
            current_plan=request.current_plan,
            missed_session_id=request.missed_session_id,
            safety_buffer_percent=request.plan_request.safety_buffer_percent,
            minimum_session_minutes=request.plan_request.minimum_session_minutes,
            maximum_session_minutes=request.plan_request.maximum_session_minutes,
        )
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


static_directory = os.getenv("DUEAHEAD_STATIC_DIR")
if static_directory and Path(static_directory).is_dir():
    app.mount("/", StaticFiles(directory=static_directory, html=True), name="web")
