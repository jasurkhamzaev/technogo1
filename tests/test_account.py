"""Account ownership, persistence and real session-management checks."""

import pytest
from fastapi.testclient import TestClient

from api import app
from auth import database
from auth.auth_security import delete_session
from security.rate_limit import global_rate_limiter


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "account-users.json"))
    monkeypatch.setattr(global_rate_limiter, "history", {})
    connection = TestClient(app, follow_redirects=False)
    yield connection
    token = connection.cookies.get("technogo_token")
    if token:
        delete_session(token)
    connection.close()


def sign_in(client, name="account_test"):
    credentials = {"email": f"{name}@example.com", "password": "StrongPassword123"}
    assert client.post("/api/v1/auth/register", json={"username": name, **credentials}).status_code == 200
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    return credentials


@pytest.mark.parametrize("path", ["/account", "/account/profile", "/account/services", "/account/security", "/account/privacy", "/account/notifications", "/account/sessions", "/account/language", "/account/storage"])
def test_account_pages_require_login(client, path):
    response = client.get(path)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login?next=/account/")


def test_account_api_requires_authentication(client):
    assert client.get("/api/v1/account").status_code == 401
    assert client.patch("/api/v1/account/profile", json={"display_name": "Attacker"}).status_code == 401
    assert client.get("/api/v1/account/export").status_code == 401


def test_profile_services_and_preferences_survive_another_login(client):
    credentials = sign_in(client)
    assert client.get("/account/profile").status_code == 200
    assert client.patch("/api/v1/account/profile", json={"display_name": "Javohir Bek", "bio": "Salom!", "avatar_color": "orange"}).status_code == 200
    assert client.patch("/api/v1/account/profile", json={"display_name": "X", "email": "stolen@example.com"}).status_code == 422
    assert client.put("/api/v1/account/services", json={"services": ["images", "maps", "images"]}).json()["services"] == ["search", "images", "maps"]
    assert client.put("/api/v1/account/services", json={"services": ["drive"]}).status_code == 400
    preferences = {"language": "en", "region": "Tashkent", "notifications": {"security": True, "updates": True, "tips": False}, "privacy": {"personalization": True}}
    assert client.put("/api/v1/account/preferences", json=preferences).status_code == 200
    client.post("/api/v1/auth/logout")
    assert client.post("/api/v1/auth/login", json=credentials).status_code == 200
    state = client.get("/api/v1/account").json()
    assert state["profile"]["display_name"] == "Javohir Bek"
    assert state["profile"]["avatar_color"] == "orange"
    assert state["preferences"] == preferences
    assert state["services"] == ["search", "images", "maps"]
    exported = client.get("/api/v1/account/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    assert "password_hash" not in exported.text
    assert "salt" not in exported.text
    assert "technogo_token" not in exported.text


def test_sessions_are_owned_and_can_be_revoked(client):
    credentials = sign_in(client)
    own_token = client.cookies.get("technogo_token")
    second = TestClient(app, follow_redirects=False)
    assert second.post("/api/v1/auth/login", json=credentials).status_code == 200
    sessions = client.get("/api/v1/account").json()["sessions"]
    assert len(sessions) == 2
    assert own_token not in str(sessions)
    other_session = next(session for session in sessions if not session["current"])
    assert client.delete("/api/v1/account/sessions/" + other_session["id"]).status_code == 200
    assert second.get("/api/v1/account").status_code == 401
    second.close()


def test_different_accounts_cannot_revoke_each_other(client):
    sign_in(client, "first_user")
    first_session = client.get("/api/v1/account").json()["sessions"][0]["id"]
    first_cookie = client.cookies.get("technogo_token")
    client.cookies.clear()
    sign_in(client, "second_user")
    assert client.delete("/api/v1/account/sessions/" + first_session).status_code == 404
    assert client.get("/api/v1/account").json()["profile"]["username"] == "second_user"
    delete_session(first_cookie)


def test_password_change_revokes_other_sessions(client):
    credentials = sign_in(client)
    second = TestClient(app, follow_redirects=False)
    second.post("/api/v1/auth/login", json=credentials)
    assert client.post("/api/v1/auth/security", json={"current_password": "wrong", "new_password": "UpdatedPassword456"}).status_code == 400
    assert client.post("/api/v1/auth/security", json={"current_password": credentials["password"], "new_password": "UpdatedPassword456"}).status_code == 200
    assert second.get("/api/v1/account").status_code == 401
    assert client.get("/api/v1/account").status_code == 200
    second.close()


def test_navigation_and_auth_entries_are_consistent(client):
    for path in ["/", "/about"]:
        html = client.get(path).text
        nav = html.split('class="landing-nav"', 1)[1].split('</div>', 1)[0]
        assert '/developers' not in nav
        assert '/coverage' not in nav
        assert 'nav-more' not in nav
        assert html.count('href="/developers"') == 1
        assert html.count('href="/coverage"') == 1
        assert 'class="explore-link"' not in html
    for path in ["/login", "/register"]:
        assert 'id="identityForm"' in client.get(path).text
    assert client.get("/dashboard").headers["location"] == "/account"
    assert client.get("/api/v1/auth/profile").headers["location"] == "/account/profile"


def test_translator_reports_actual_service_state(client):
    response = client.post('/api/translate', json={'text':'Salom','source':'uz','target':'en'})
    assert response.status_code == 200
    assert response.json()['status'] == 'unavailable'
    assert response.json()['translated'] is None
    same_language = client.post('/api/translate', json={'text':'Salom','source':'uz','target':'uz'})
    assert same_language.json()['translated'] == 'Salom'
    assert client.post('/api/translate', json={'text':'x'*5001,'source':'uz','target':'en'}).status_code == 422
    assert client.post('/api/translate', json={'text':'Salom','source':'invalid','target':'en'}).status_code == 422


def test_account_public_pages_drop_old_brand_and_unused_preload(client):
    for path in ['/', '/about', '/login', '/register']:
        html = client.get(path).text
        assert 'TechnoID' not in html
        assert 'TechnoGO ID' not in html
        assert 'rel="preload" href="/static/logo.png"' not in html
