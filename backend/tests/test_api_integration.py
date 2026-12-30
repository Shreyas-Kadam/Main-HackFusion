"""Integration tests for the HackFusion API walking skeleton.

Tests the full flow: auth → intake → confirmation → grievance → graph →
tracking number + policy decision, using FastAPI TestClient with mocked DB.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app

_socket_app = create_app()
app = _socket_app.other_asgi_app  # inner FastAPI app

client = TestClient(app)


def test_health_endpoint():
    """Health check should return ok."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_auth_me_mock_token():
    """GET /api/v1/me with mock dev token should return a citizen profile."""
    response = client.get(
        "/api/v1/me",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"]["profile"]["role"] == "citizen"


def test_create_intake_session():
    """POST /api/v1/intake/sessions should create a draft session."""
    response = client.post(
        "/api/v1/intake/sessions",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["success"] is True
    assert "session_id" in data["data"]


def test_process_intake_message():
    """POST /api/v1/intake/sessions/{id}/messages should process a chat turn."""
    create_resp = client.post(
        "/api/v1/intake/sessions",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    session_id = create_resp.json()["data"]["session_id"]

    response = client.post(
        f"/api/v1/intake/sessions/{session_id}/messages",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"text": "Pothole on Main Street near bus stop", "language": "en"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "normalized_text_en" in data["data"]


def test_confirm_intake_session():
    """POST /api/v1/intake/sessions/{id}/confirm should create a grievance."""
    create_resp = client.post(
        "/api/v1/intake/sessions",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    session_id = create_resp.json()["data"]["session_id"]

    client.post(
        f"/api/v1/intake/sessions/{session_id}/messages",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"text": "Water pipe leaking near Shivaji Chowk for 3 days", "language": "en"},
    )

    response = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"idempotency_key": "idem-test-001"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "tracking_no" in data["data"]
    assert data["data"]["tracking_no"].startswith("HF-")


def test_idempotent_confirmation():
    """Same idempotency key should return the same grievance."""
    create_resp = client.post(
        "/api/v1/intake/sessions",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    session_id = create_resp.json()["data"]["session_id"]

    client.post(
        f"/api/v1/intake/sessions/{session_id}/messages",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"text": "Streetlight not working on MG Road", "language": "en"},
    )

    resp1 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"idempotency_key": "idem-test-002"},
    )
    assert resp1.status_code == 200

    resp2 = client.post(
        f"/api/v1/intake/sessions/{session_id}/confirm",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={"idempotency_key": "idem-test-002"},
    )
    assert resp2.status_code == 200
    assert resp1.json()["data"]["tracking_no"] == resp2.json()["data"]["tracking_no"]


def test_list_grievances():
    """GET /api/v1/grievances should list citizen's grievances."""
    response = client.get(
        "/api/v1/grievances",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "items" in data["data"]


def test_create_grievance_direct():
    """POST /api/v1/grievances should create a grievance directly."""
    response = client.post(
        "/api/v1/grievances",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={
            "idempotency_key": "idem-direct-001",
            "original_text": "Garbage not collected for 2 days on Station Road",
            "original_language": "en",
            "category_id": "C004",
            "taluka": "Nanded",
            "locality": "Station Road",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["success"] is True
    assert "tracking_no" in data["data"]


def test_grievance_detail_and_timeline():
    """GET /api/v1/grievances/{id} and /timeline should return details."""
    create_resp = client.post(
        "/api/v1/grievances",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={
            "idempotency_key": "idem-detail-001",
            "original_text": "Test complaint for detail endpoint",
            "original_language": "en",
            "category_id": "C001",
        },
    )

    list_resp = client.get(
        "/api/v1/grievances",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    items = list_resp.json()["data"]["items"]
    assert len(items) > 0

    grievance_id = str(items[0]["id"])
    detail_resp = client.get(
        f"/api/v1/grievances/{grievance_id}",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert detail_data["success"] is True
    assert detail_data["data"]["tracking_no"] == items[0]["tracking_no"]

    timeline_resp = client.get(
        f"/api/v1/grievances/{grievance_id}/timeline",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert timeline_resp.status_code == 200
    timeline_data = timeline_resp.json()
    assert timeline_data["success"] is True
    assert "timeline" in timeline_data["data"]


def test_work_order_creation():
    """POST /api/v1/work-orders should create a work order."""
    response = client.post(
        "/api/v1/work-orders",
        headers={"Authorization": "Bearer mock-dev-token"},
        json={
            "grievance_id": "00000000-0000-0000-0000-000000000001",
            "department_id": "00000000-0000-0000-0000-000000000002",
            "instructions": "Fix the pothole",
            "idempotency_key": "wo-test-001",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


def test_review_queue():
    """GET /api/v1/reviews should list review requests."""
    response = client.get(
        "/api/v1/reviews",
        headers={"Authorization": "Bearer mock-dev-token"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


if __name__ == "__main__":
    test_health_endpoint()
    test_auth_me_mock_token()
    test_create_intake_session()
    test_process_intake_message()
    test_confirm_intake_session()
    test_idempotent_confirmation()
    test_list_grievances()
    test_create_grievance_direct()
    test_grievance_detail_and_timeline()
    test_work_order_creation()
    test_review_queue()
    print("All API integration tests passed!")
