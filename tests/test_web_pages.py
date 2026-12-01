"""Verify standalone navigation and authentication at every documentation entry."""

import time

import pytest
from fastapi.testclient import TestClient

from api import app
from auth import database
from auth.auth_security import create_session, delete_session, generate_token
from security.rate_limit import global_rate_limiter


@pytest.fixture
def client(monkeypatch, tmp_path):
    # Exercise real registration/login without modifying existing user accounts.
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "users.json"))
    monkeypatch.setattr(global_rate_limiter, "history", {})
    connection = TestClient(app, follow_redirects=False)
    yield connection
    token = connection.cookies.get("technogo_token")
    if token:
        delete_session(token)
    connection.close()


@pytest.mark.parametrize("path", ["about", "name", "technology", "features", "coverage", "help", "privacy", "terms"])
def test_information_pages_are_independent(client, path):
    response = client.get(f"/{path}")
    assert response.status_code == 200
    assert 'class="page-interior"' in response.text
    assert '<!-- PAGE_CONTENT -->' not in response.text
    assert '<!-- PAGE_TITLE -->' not in response.text
    assert 'id="searchForm"' not in response.text
    assert 'id="mainFooter"' in response.text
    assert f'href="/{path}"' in response.text


def test_public_home_and_developer_gate_do_not_expose_documentation(client):
    for path in ["/", "/developers"]:
        response = client.get(path)
        assert response.status_code == 200
        assert 'href="/docs"' not in response.text
        assert 'href="/openapi.json"' not in response.text
        assert 'href="/developers/docs"' not in response.text
    assert 'data-action="register"' in client.get("/developers").text


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/docs/oauth2-redirect", "/developers/docs", "/developers/redoc"])
def test_guest_cannot_bypass_developer_gate(client, path):
    response = client.get(path)
    assert response.status_code == 303
    assert response.headers["location"] == "/developers?auth=register"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/openapi.json", "/developers/openapi.json"])
def test_schema_requires_a_server_session(client, path):
    assert client.get(path).status_code == 401
    client.cookies.set("technogo_token", "made-up-token")
    response = client.get(path)
    assert response.status_code == 401
    assert "openapi" not in response.json()


def test_registration_login_documentation_and_logout(client):
    account = {"username": "developer_test", "email": "developer@example.com", "password": "TestPassword123"}
    response = client.post("/api/v1/auth/register", json=account)
    assert response.status_code == 200, response.text
    # Registering alone does not fabricate a session.
    assert client.get("/developers/openapi.json").status_code == 401
    response = client.post("/api/v1/auth/login", json={"email": account["email"], "password": account["password"]})
    assert response.status_code == 200, response.text
    assert client.cookies.get("technogo_token")
    portal = client.get("/developers")
    assert portal.status_code == 200
    assert 'href="/developers/docs"' in portal.text
    assert portal.headers["cache-control"] == "no-store"
    for path in ["/developers/docs", "/developers/redoc"]:
        response = client.get(path)
        assert response.status_code == 200
        assert "/developers/openapi.json" in response.text
    schema = client.get("/developers/openapi.json")
    assert schema.status_code == 200
    assert "/api/search" in schema.json()["paths"]
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").headers["location"] == "/developers/docs"
    client.post("/api/v1/auth/logout")
    assert client.get("/developers/openapi.json").status_code == 401
    assert 'href="/developers/docs"' not in client.get("/developers").text


def test_expired_session_is_denied(client, monkeypatch):
    token = generate_token()
    create_session(token, {"username": "expired", "email": "expired@example.com"})
    client.cookies.set("technogo_token", token)
    expired_time = time.time() + 90000
    monkeypatch.setattr("auth.auth_security.time.time", lambda: expired_time)
    assert client.get("/developers/openapi.json").status_code == 401
    assert client.get("/developers/docs").status_code == 303


def test_private_portal_is_not_a_public_static_file(client):
    assert client.get("/static/developer-portal.html").status_code == 404
    assert client.get("/templates/pages/developer-portal.html").status_code == 404
