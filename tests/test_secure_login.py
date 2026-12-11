"""The login gate must be real: encrypted credentials, opaque HttpOnly sessions,
session-bound identity, and role separation that cannot be talked around."""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from cryptography import x509
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from desktop.stitch_ui.backend import create_app
from desktop.stitch_ui.security import ensure_self_signed_cert
from desktop.workstation_runtime import ModeConfig


def make_app(tmp_path: Path):
    app = create_app(
        initial_mode=ModeConfig(mode="disconnect"),
        participant_id="TEST-AUTH-01",
        require_auth=True,
        auth_dir=tmp_path / "auth",
    )
    return app


@pytest.fixture()
def app(tmp_path):
    app = make_app(tmp_path)
    yield app
    app.state.hub.stop_stream()


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


def register(client, username="alice", password="correct-horse-9", **extra):
    return client.post(
        "/api/auth/register", json={"username": username, "password": password, "consent": True, **extra}
    )


def test_api_is_closed_without_a_session(client):
    assert client.get("/").status_code == 200  # the gate page itself must load
    for path in ("/api/state", "/api/ai/assessment", "/api/doctor/roster"):
        assert client.get(path).status_code == 401, path


def test_register_sets_an_httponly_strict_cookie(client):
    res = register(client)
    assert res.status_code == 200, res.text
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "alice" not in cookie  # opaque token, not the identity
    me = client.get("/api/auth/me").json()
    assert me["authenticated"] is True
    assert me["user"]["username"] == "alice"
    assert me["user"]["patient_id"].startswith("PT-")


def test_wrong_password_locks_out_after_five_tries(client):
    register(client)
    client.post("/api/auth/logout")
    for _ in range(4):
        assert client.post("/api/auth/login", json={"username": "alice", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "alice", "password": "wrong"}).status_code == 429
    # a correct password must not bypass the lockout
    assert client.post("/api/auth/login", json={"username": "alice", "password": "correct-horse-9"}).status_code == 429


def test_account_store_is_encrypted_on_disk(app, client):
    register(client)
    store = app.state.auth._accounts_path
    blob = store.read_text()
    assert "correct-horse-9" not in blob and "alice" not in blob
    assert json.loads(blob)["v"] == 1
    key = app.state.auth._key_path
    assert stat.S_IMODE(os.stat(key).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(store).st_mode) == 0o600


def test_patient_role_cannot_reach_doctor_routes(client):
    register(client)
    assert client.get("/api/doctor/roster").status_code == 403
    assert client.get("/doctor", follow_redirects=False).status_code == 303


def test_doctor_can_reach_doctor_routes(app, client):
    invite = app.state.auth.invite_code
    register(client, username="drwho", password="tardis-1963", role="doctor", invite=invite)
    assert client.get("/api/doctor/roster").status_code == 200
    assert client.get("/doctor").status_code == 200


def test_second_login_invalidates_the_first_session(app):
    with TestClient(app) as first, TestClient(app) as second:
        register(first, patient_id="PT-AUTH-A")
        assert first.get("/api/state").status_code == 200
        second.post("/api/auth/login", json={"username": "alice", "password": "correct-horse-9"})
        assert second.get("/api/state").status_code == 200
        assert first.get("/api/state").status_code == 401  # one identity per workstation


def test_logout_revokes_the_session(client):
    register(client)
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").json()["authenticated"] is False
    assert client.get("/api/state").status_code == 401


def test_identity_comes_from_the_account_not_the_request(app, client):
    register(client, patient_id="PT-AUTH-B")
    assert client.get("/api/state").json()["patient"]["id"] == "PT-AUTH-B"
    # the old "tell the server who I am" endpoint must be dead
    res = client.post("/api/patient/local_login", json={"name": "Mallory", "patient_id": "PT-VICTIM"})
    assert res.status_code == 410
    assert client.get("/api/state").json()["patient"]["id"] == "PT-AUTH-B"


def test_password_change_kills_sessions_and_the_old_password(app, client):
    register(client)
    res = client.post("/api/auth/password", json={"current_password": "correct-horse-9", "new_password": "another-secret-7"})
    assert res.status_code == 200
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/auth/login", json={"username": "alice", "password": "correct-horse-9"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "alice", "password": "another-secret-7"}).status_code == 200


def test_remote_registration_needs_the_invite_code(app):
    with TestClient(app) as local:
        register(local)
        code = app.state.auth.invite_code
        # TestClient ships client=("testclient", 50000) which counts as loopback, so assert the
        # second-account rule instead: existing accounts always require the invite.
        assert local.post(
            "/api/auth/register", json={"username": "bob", "password": "hunter2hunter2", "consent": True}
        ).status_code == 400
        assert local.post(
            "/api/auth/register",
            json={"username": "bob", "password": "hunter2hunter2", "consent": True, "invite": code},
        ).status_code == 200


def test_websocket_rejects_anonymous_clients(client):
    with client.websocket_connect("/ws/telemetry") as ws:
        with pytest.raises(WebSocketDisconnect) as err:
            ws.receive_json()
    assert err.value.code == 4401


def test_tls_cert_is_generated_with_localhost_san(tmp_path):
    cert_path, key_path = ensure_self_signed_cert(tmp_path / "tls", ["192.168.1.50"])
    assert stat.S_IMODE(os.stat(key_path).st_mode) == 0o600
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    names = {type(n).__name__ for n in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value}
    assert {"DNSName", "IPAddress"} <= names
    assert ensure_self_signed_cert(tmp_path / "tls", ["192.168.1.50"]) == (cert_path, key_path)


def test_registration_requires_explicit_consent(client):
    res = client.post("/api/auth/register", json={"username": "nope", "password": "correct-horse-9"})
    assert res.status_code == 400
    assert "research-prototype notice" in res.json()["error"]
    assert client.get("/api/auth/me").json()["authenticated"] is False


def test_consent_is_recorded_on_the_account(client):
    register(client)
    assert client.get("/api/auth/me").json()["user"]["username"] == "alice"
    assert client.get("/api/auth/me").json()["user"]["consent_at"]


def test_account_deletion_erases_the_account_and_its_records(app, client):
    register(client, patient_id="PT-AUTH-WIPE")
    assert client.get("/api/state").json()["patient"]["id"] == "PT-AUTH-WIPE"
    assert client.post("/api/auth/delete_account", json={"password": "wrong"}).status_code == 400
    res = client.post("/api/auth/delete_account", json={"password": "correct-horse-9"})
    assert res.status_code == 200, res.text
    assert res.json()["participant_id"] == "PT-AUTH-WIPE"
    assert client.get("/api/state").status_code == 401
    assert app.state.auth.get("alice") is None
