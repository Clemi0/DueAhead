from datetime import date

from fastapi.testclient import TestClient

from dueahead.api import app

client = TestClient(app)
TODAY = date(2026, 7, 20)


def scenario_payload() -> dict:
    response = client.get("/api/scenario", params={"today": TODAY.isoformat()})
    assert response.status_code == 200
    return response.json()


def plan_request(scenario: dict, verified_ids: list[str]) -> dict:
    return {
        "scenario_id": scenario["id"],
        "today": scenario["today"],
        "verified_field_ids": verified_ids,
        "capacities": scenario["default_capacities"],
        "safety_buffer_percent": 15,
        "minimum_session_minutes": 30,
        "maximum_session_minutes": 120,
    }


def test_scenario_includes_field_level_provenance() -> None:
    scenario = scenario_payload()

    proposal = scenario["assessment_drafts"][0]["proposals"][0]
    assert proposal["verification_status"] == "pending"
    assert proposal["source_page"] > 0
    assert proposal["source_text"]
    assert 0 <= proposal["confidence"] <= 1


def test_unverified_assessments_do_not_enter_plan() -> None:
    scenario = scenario_payload()
    first_draft = scenario["assessment_drafts"][0]
    first_ids = [proposal["id"] for proposal in first_draft["proposals"]]

    response = client.post("/api/plan", json=plan_request(scenario, first_ids))

    assert response.status_code == 200
    result = response.json()
    assert {item["assessment_id"] for item in result["sessions"]} == {
        first_draft["id"]
    }


def test_no_verified_assessment_returns_clear_error() -> None:
    scenario = scenario_payload()

    response = client.post("/api/plan", json=plan_request(scenario, []))

    assert response.status_code == 422
    assert "Verify all required fields" in response.json()["detail"]


def test_full_api_flow_plans_then_repairs_one_miss() -> None:
    scenario = scenario_payload()
    verified_ids = [
        proposal["id"]
        for draft in scenario["assessment_drafts"]
        for proposal in draft["proposals"]
    ]
    request = plan_request(scenario, verified_ids)
    plan_response = client.post("/api/plan", json=request)
    assert plan_response.status_code == 200
    plan = plan_response.json()
    assert sum(item["minutes"] for item in plan["unallocated_work"]) == 330

    missed_session = next(
        session for session in plan["sessions"] if session["day"] == scenario["today"]
    )
    replan_response = client.post(
        "/api/replan",
        json={
            "plan_request": request,
            "current_plan": plan,
            "missed_session_id": missed_session["id"],
        },
    )

    assert replan_response.status_code == 200
    repaired = replan_response.json()
    assert any(change["kind"] == "unallocated" for change in repaired["changes"])
    assert sum(
        change["kind"] == "kept" for change in repaired["changes"]
    ) == len(plan["sessions"]) - 1


def test_request_validation_rejects_negative_capacity() -> None:
    scenario = scenario_payload()
    verified_ids = [
        proposal["id"]
        for draft in scenario["assessment_drafts"]
        for proposal in draft["proposals"]
    ]
    request = plan_request(scenario, verified_ids)
    request["capacities"][0]["raw_minutes"] = -1

    response = client.post("/api/plan", json=request)

    assert response.status_code == 422
