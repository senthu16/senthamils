from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_register_duplicate_email(client: TestClient) -> None:
    payload = {"email": "dup@example.com", "password": "DupPass1234"}
    assert client.post("/auth/register", json=payload).status_code == 201
    r = client.post("/auth/register", json=payload)
    assert r.status_code == 409


def test_templates_list_and_user_can_create_by_default(client: TestClient, user_token: str) -> None:
    r = client.get("/templates", headers=auth_header(user_token))
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    r = client.post(
        "/templates",
        json={"title": "x", "body": "y", "notification_type": "email"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 201


def test_templates_post_forbidden_for_user_when_admin_required(client: TestClient, user_token: str, monkeypatch) -> None:
    monkeypatch.setattr("app.config.settings.require_admin_for_template_mutations", True)
    r = client.post(
        "/templates",
        json={"title": "z", "body": "w", "notification_type": "sms"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 403


def test_admin_template_crud(client: TestClient, admin_token: str) -> None:
    h = auth_header(admin_token)
    create = {
        "title": "Welcome",
        "body": "Hello there",
        "notification_type": "email",
    }
    r = client.post("/templates", json=create, headers=h)
    assert r.status_code == 201
    tid = r.json()["id"]

    r = client.get("/templates", headers=h)
    assert r.status_code == 200
    assert len(r.json()) >= 1

    r = client.put(f"/templates/{tid}", json={"title": "Welcome v2"}, headers=h)
    assert r.status_code == 200
    assert r.json()["title"] == "Welcome v2"

    r = client.delete(f"/templates/{tid}", headers=h)
    assert r.status_code == 204


def test_schedule_slightly_past_accepted_with_clock_skew_grace(
    client: TestClient, admin_token: str, user_token: str,
) -> None:
    h_admin = auth_header(admin_token)
    r = client.post(
        "/templates",
        json={"title": "Skew", "body": "B", "notification_type": "email"},
        headers=h_admin,
    )
    tid = r.json()["id"]
    when = (datetime.now(timezone.utc) - timedelta(seconds=15)).isoformat()
    r = client.post(
        "/notifications/schedule",
        json={"template_id": tid, "scheduled_at": when, "recipient": "x"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 201


def test_schedule_past_rejected(client: TestClient, admin_token: str, user_token: str) -> None:
    h_admin = auth_header(admin_token)
    r = client.post(
        "/templates",
        json={"title": "T", "body": "B", "notification_type": "sms"},
        headers=h_admin,
    )
    tid = r.json()["id"]

    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    r = client.post(
        "/notifications/schedule",
        json={"template_id": tid, "scheduled_at": past, "recipient": "+15550001"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 400


def test_schedule_past_allowed_when_env_flag(client: TestClient, admin_token: str, user_token: str, monkeypatch) -> None:
    monkeypatch.setattr("app.config.settings.allow_past_scheduling", True)
    h_admin = auth_header(admin_token)
    r = client.post(
        "/templates",
        json={"title": "PastOk", "body": "B", "notification_type": "sms"},
        headers=h_admin,
    )
    tid = r.json()["id"]
    past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    r = client.post(
        "/notifications/schedule",
        json={"template_id": tid, "scheduled_at": past, "recipient": "x"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 201


def test_schedule_cancel_flow(client: TestClient, admin_token: str, user_token: str) -> None:
    h_admin = auth_header(admin_token)
    r = client.post(
        "/templates",
        json={"title": "N", "body": "Msg", "notification_type": "in_app"},
        headers=h_admin,
    )
    tid = r.json()["id"]

    future = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    r = client.post(
        "/notifications/schedule",
        json={"template_id": tid, "scheduled_at": future, "recipient": "user-1"},
        headers=auth_header(user_token),
    )
    assert r.status_code == 201
    nid = r.json()["id"]

    r = client.patch(f"/notifications/{nid}/cancel", headers=auth_header(user_token))
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"

    r = client.patch(f"/notifications/{nid}/cancel", headers=auth_header(user_token))
    assert r.status_code == 409


def test_delete_template_conflict(client: TestClient, admin_token: str, user_token: str) -> None:
    h_admin = auth_header(admin_token)
    r = client.post(
        "/templates",
        json={"title": "Locked", "body": "x", "notification_type": "email"},
        headers=h_admin,
    )
    tid = r.json()["id"]

    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    client.post(
        "/notifications/schedule",
        json={"template_id": tid, "scheduled_at": future, "recipient": "a@b.co"},
        headers=auth_header(user_token),
    )

    r = client.delete(f"/templates/{tid}", headers=h_admin)
    assert r.status_code == 409
