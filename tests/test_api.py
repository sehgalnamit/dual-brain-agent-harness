from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.main import app

client = TestClient(app)


def test_healthz():
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_triage_system1_auto_approve():
    response = client.post(
        "/v1/triage",
        json={
            "session_id": "api-test-1",
            "query": "small clean claim",
            "facts": {
                "amount_claimed": 500,
                "fraud_score": 0.05,
                "policy_active": True,
                "days_since_loss": 1,
                "ambiguous_coverage": False,
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["system"] == "system1"
    assert body["action"] == "auto_approve"
    assert body["passed_feedback_checks"] is True


def test_triage_system2_escalation():
    response = client.post(
        "/v1/triage",
        json={
            "session_id": "api-test-2",
            "query": "large claim needing review",
            "facts": {
                "amount_claimed": 75000,
                "fraud_score": 0.05,
                "policy_active": True,
                "days_since_loss": 1,
                "ambiguous_coverage": False,
            },
        },
    )
    assert response.status_code == 200
    assert response.json()["system"] == "system2"


def test_gate_report_endpoint_returns_five_gates():
    response = client.get("/v1/gate-report")
    assert response.status_code == 200
    body = response.json()
    assert len(body["gates"]) == 5
