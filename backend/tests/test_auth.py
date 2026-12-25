"""Signing in, sessions, account requests and user administration.

NEXUS will face the internet, so most of these tests are about what must
*not* work: guessing passwords, using a dead session, finding out who has an
account, or gaining a role nobody granted.
"""

from __future__ import annotations

import re
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models import AuditLog, User, UserSession
from app.security import passwords, sessions
from auth_helpers import ROLE_IDENTITIES, bearer, session_token

GOOD = "Correct-Horse-4821"


@pytest.fixture(autouse=True)
def _fresh_limiter(monkeypatch):
    monkeypatch.setattr(sessions, "login_limiter", sessions.LoginLimiter())


@pytest.fixture
def browser():
    """A separate browser: its cookies do not affect any other test."""
    return TestClient(app)


@pytest.fixture
def account(client, admin):
    """A fresh approved investigator with a known password."""
    email = f"user-{uuid.uuid4().hex[:10]}@agency.gov.in"
    r = client.post("/api/v1/users", headers=admin,
                    json={"name": "Test Officer", "email": email})
    assert r.status_code == 201, r.text
    body = r.json()
    return SimpleNamespace(id=body["user"]["id"], email=email,
                           password=body["temporary_password"])


def sign_in(browser, email, password):
    return browser.post("/api/v1/auth/login", json={"email": email, "password": password})


def code(response) -> str:
    return response.json()["error"]["code"]


# ------------------------------------------------------------------- sign in

def test_sign_in_and_out(browser, account):
    r = sign_in(browser, account.email, account.password)
    assert r.status_code == 200
    assert r.json()["email"] == account.email and r.json()["role"] == "INVESTIGATOR"
    assert browser.get("/api/v1/auth/me").json()["id"] == account.id

    stolen = browser.cookies.get(sessions.COOKIE_NAME)
    assert browser.post("/api/v1/auth/logout").status_code == 204
    assert browser.cookies.get(sessions.COOKIE_NAME) is None
    assert browser.get("/api/v1/auth/me").status_code == 401
    # a copy of the cookie is worthless after signing out
    assert browser.get("/api/v1/auth/me", headers=bearer(stolen)).status_code == 401


def test_email_is_not_case_sensitive(browser, account):
    assert sign_in(browser, f"  {account.email.upper()} ", account.password).status_code == 200


def test_wrong_email_and_wrong_password_look_the_same(browser, account):
    a = sign_in(browser, account.email, "wrong-password")
    b = sign_in(browser, "nobody@agency.gov.in", "wrong-password")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_no_session_no_access(browser):
    for path in ("/api/v1/auth/me", "/api/v1/cases", "/api/v1/alerts", "/api/v1/map"):
        assert browser.get(path).status_code == 401
    for bad in ("Bearer nonsense", "Bearer ", "Basic abc", ""):
        r = browser.get("/api/v1/cases", headers={"Authorization": bad})
        assert r.status_code == 401 and code(r) == "UNAUTHENTICATED"


def test_a_bad_token_does_not_fall_back_to_the_cookie(browser, account):
    sign_in(browser, account.email, account.password)
    assert browser.get("/api/v1/auth/me", headers=bearer("nonsense")).status_code == 401


def test_expired_session_is_refused(client):
    token = session_token(ROLE_IDENTITIES["INVESTIGATOR"]["email"], hours=-0.01)
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401


def test_logout_without_a_session_is_harmless(browser):
    assert browser.post("/api/v1/auth/logout").status_code == 204


def test_user_without_a_password_cannot_sign_in(browser):
    """The owner of the demo cases must never be a way in."""
    for attempt in ("", "x", "password"):
        assert sign_in(browser, "synthetic-data@nexus.local", attempt).status_code in (401, 422)


# ------------------------------------------------------------- the cookie

def test_cookie_is_protected(browser, account):
    cookie = sign_in(browser, account.email, account.password).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie


def test_cookie_needs_https_in_production(browser, account, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    assert "secure" in sign_in(browser, account.email, account.password).headers["set-cookie"].lower()


def test_secrets_are_never_stored_or_returned(browser, account):
    r = sign_in(browser, account.email, account.password)
    token = browser.cookies.get(sessions.COOKIE_NAME)
    assert token not in r.text and "password" not in r.text.replace("must_change_password", "")
    with SessionLocal() as db:
        user = db.get(User, account.id)
        assert user.password_hash.startswith("$2") and account.password not in user.password_hash
        stored = db.scalars(select(UserSession.token_hash).where(
            UserSession.user_id == account.id)).all()
        assert stored and token not in stored


# --------------------------------------------------------- password guessing

def test_guessing_is_stopped(browser, account):
    for _ in range(5):
        assert sign_in(browser, account.email, "wrong-password").status_code == 401
    r = sign_in(browser, account.email, account.password)   # even the right one
    assert r.status_code == 429 and code(r) == "TOO_MANY_ATTEMPTS"
    assert int(r.headers["Retry-After"]) > 0


def test_guessing_an_unknown_email_is_stopped_the_same_way(browser):
    got = [sign_in(browser, "ghost@agency.gov.in", "x").status_code for _ in range(6)]
    assert got == [401] * 5 + [429]


def test_one_persons_mistakes_do_not_block_another(browser, account):
    for _ in range(6):
        sign_in(browser, "someone-else@agency.gov.in", "x")
    assert sign_in(browser, account.email, account.password).status_code == 200


def test_success_clears_earlier_mistakes(browser, account):
    for _ in range(2):
        for _ in range(4):
            sign_in(browser, account.email, "wrong-password")
        assert sign_in(browser, account.email, account.password).status_code == 200


def test_limiter_memory_is_bounded():
    limiter = sessions.LoginLimiter(window_seconds=0)
    for n in range(sessions.MAX_TRACKED_EMAILS + 50):
        limiter.failed(f"{n}@x")
    assert len(limiter._failures) <= sessions.MAX_TRACKED_EMAILS


# ----------------------------------------------------------------- passwords

def test_change_password(browser, account):
    sign_in(browser, account.email, account.password)
    other = TestClient(app)
    sign_in(other, account.email, account.password)

    def change(old, new):
        return browser.post("/api/v1/auth/password",
                            json={"current_password": old, "new_password": new})

    assert code(change("not-it", GOOD)) == "WRONG_PASSWORD"
    assert code(change(account.password, "short")) == "WEAK_PASSWORD"
    assert code(change(account.password, account.password)) == "WEAK_PASSWORD"
    assert change(account.password, GOOD).status_code == 204

    assert browser.get("/api/v1/auth/me").json()["must_change_password"] is False
    assert other.get("/api/v1/auth/me").status_code == 401   # signed out elsewhere
    assert sign_in(other, account.email, account.password).status_code == 401
    assert sign_in(other, account.email, GOOD).status_code == 200


@pytest.mark.parametrize("bad", ["", "short", "aaaaaaaaaaaa", "Password123", "x" * 73, "प" * 30])
def test_weak_passwords_are_refused(bad):
    with pytest.raises(Exception) as err:
        passwords.check_new_password(bad)
    assert getattr(err.value, "code", "") == "WEAK_PASSWORD"


def test_generated_passwords_are_acceptable_and_different():
    made = {passwords.generate_password() for _ in range(200)}
    assert len(made) == 200
    for p in made:
        passwords.check_new_password(p)


# ---------------------------------------------------------- account requests

def test_sign_up_waits_for_approval(browser, client, admin):
    email = f"new-{uuid.uuid4().hex[:8]}@agency.gov.in"
    r = browser.post("/api/v1/auth/signup",
                     json={"name": "New Officer", "email": email, "password": GOOD})
    assert r.status_code == 202 and r.json() == {"status": "pending"}
    assert "set-cookie" not in r.headers
    r = sign_in(browser, email, GOOD)
    assert r.status_code == 403 and code(r) == "ACCOUNT_PENDING"
    # the state is told only to someone who knows the password
    assert sign_in(browser, email, "wrong-password").status_code == 401

    user = next(u for u in client.get("/api/v1/users", headers=admin).json() if u["email"] == email)
    assert user["status"] == "PENDING"
    r = client.patch(f"/api/v1/users/{user['id']}", headers=admin,
                     json={"is_active": True, "role": "INVESTIGATOR"})
    assert r.status_code == 200 and r.json()["status"] == "ACTIVE"
    assert sign_in(browser, email, GOOD).status_code == 200


def test_sign_up_cannot_choose_a_role(browser, client, admin):
    email = f"sneaky-{uuid.uuid4().hex[:8]}@agency.gov.in"
    browser.post("/api/v1/auth/signup", json={
        "name": "Sneaky", "email": email, "password": GOOD,
        "role": "ADMIN", "is_active": True, "status": "ACTIVE"})
    user = next(u for u in client.get("/api/v1/users", headers=admin).json() if u["email"] == email)
    assert user["role"] == "INVESTIGATOR" and user["status"] == "PENDING"


def test_sign_up_does_not_reveal_or_change_existing_accounts(browser, account):
    r = browser.post("/api/v1/auth/signup",
                     json={"name": "Impostor", "email": account.email.upper(), "password": GOOD})
    assert r.status_code == 202 and r.json() == {"status": "pending"}
    assert sign_in(browser, account.email, GOOD).status_code == 401
    assert sign_in(browser, account.email, account.password).json()["name"] == "Test Officer"


def test_sign_up_can_be_switched_off(browser, monkeypatch):
    assert browser.get("/api/v1/auth/options").json() == {"signup_enabled": True}
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    get_settings.cache_clear()
    assert browser.get("/api/v1/auth/options").json() == {"signup_enabled": False}
    r = browser.post("/api/v1/auth/signup",
                     json={"name": "Late", "email": "late@agency.gov.in", "password": GOOD})
    assert r.status_code == 403 and code(r) == "SIGNUP_DISABLED"


def test_a_request_can_be_turned_down_but_an_account_cannot_be_deleted(browser, client, admin, account):
    email = f"no-{uuid.uuid4().hex[:8]}@agency.gov.in"
    browser.post("/api/v1/auth/signup", json={"name": "No Body", "email": email, "password": GOOD})
    user = next(u for u in client.get("/api/v1/users", headers=admin).json() if u["email"] == email)
    assert client.delete(f"/api/v1/users/{user['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/v1/users/{user['id']}", headers=admin).status_code == 404
    r = client.delete(f"/api/v1/users/{account.id}", headers=admin)
    assert r.status_code == 409 and code(r) == "NOT_PENDING"


# ------------------------------------------------------------ administration

def test_switching_an_account_off_works_at_once(browser, client, admin, account):
    sign_in(browser, account.email, account.password)
    client.patch(f"/api/v1/users/{account.id}", headers=admin, json={"is_active": False})
    assert browser.get("/api/v1/auth/me").status_code == 401
    r = sign_in(browser, account.email, account.password)
    assert r.status_code == 403 and code(r) == "ACCOUNT_DISABLED"


def test_a_temporary_password_opens_nothing_but_the_password_page(browser, client, admin, account):
    """The administrator knows it too. Only the screen used to insist on
    replacing it; the server let its owner do everything."""
    sign_in(browser, account.email, account.password)
    paths = [(m.upper(), p) for p, methods in app.openapi()["paths"].items() for m in methods]
    free = {"/api/v1/auth/me", "/api/v1/auth/password", "/api/v1/auth/login", "/api/v1/auth/logout",
            "/api/v1/auth/options", "/api/v1/auth/signup", "/api/v1/health", "/api/v1/readyz"}
    for method, path in paths:
        if path not in free:
            r = browser.request(method, re.sub(r"\{\w+\}", "1", path), json={})
            assert r.status_code == 403 and "PASSWORD_CHANGE_REQUIRED" in r.text, (method, path, r.text)
    assert len(paths) > 90 and browser.get("/api/v1/auth/me").status_code == 200
    own_password(browser, account)
    assert browser.get("/api/v1/cases").status_code == 200


def own_password(browser, account):
    r = browser.post("/api/v1/auth/password", json={"current_password": account.password, "new_password": GOOD})
    assert r.status_code == 204, r.text


def test_one_user_can_be_looked_up(client, supervisor, account):
    one = client.get(f"/api/v1/users/{account.id}", headers=supervisor)
    assert one.status_code == 200 and one.json()["email"] == account.email and "password" not in one.json()
    assert client.get("/api/v1/users/999999", headers=supervisor).status_code == 404


def test_a_role_change_works_at_once(browser, client, admin, account):
    sign_in(browser, account.email, account.password)
    own_password(browser, account)
    assert browser.get("/api/v1/users").status_code == 403
    client.patch(f"/api/v1/users/{account.id}", headers=admin, json={"role": "SUPERVISOR"})
    assert browser.get("/api/v1/users").status_code == 200


def test_reset_password(browser, client, admin, account):
    sign_in(browser, account.email, account.password)
    new = client.post(f"/api/v1/users/{account.id}/reset-password",
                      headers=admin).json()["temporary_password"]
    assert browser.get("/api/v1/auth/me").status_code == 401
    assert sign_in(browser, account.email, account.password).status_code == 401
    assert sign_in(browser, account.email, new).json()["must_change_password"] is True


def test_only_administrators_manage_users(client, investigator, analyst, supervisor, account):
    for headers in (investigator, analyst, supervisor):
        assert client.post("/api/v1/users", headers=headers,
                           json={"name": "Xx", "email": "x@agency.gov.in"}).status_code == 403
        assert client.patch(f"/api/v1/users/{account.id}", headers=headers,
                            json={"role": "ADMIN"}).status_code == 403
        assert client.post(f"/api/v1/users/{account.id}/reset-password",
                           headers=headers).status_code == 403
        assert client.delete(f"/api/v1/users/{account.id}", headers=headers).status_code == 403


def test_an_admin_cannot_lock_themselves_out(client, admin):
    me = client.get("/api/v1/auth/me", headers=admin).json()
    for change in ({"role": "ANALYST"}, {"is_active": False}):
        r = client.patch(f"/api/v1/users/{me['id']}", headers=admin, json=change)
        assert r.status_code == 409 and code(r) == "CANNOT_CHANGE_SELF"


def test_emails_are_unique_and_roles_are_checked(client, admin, account):
    r = client.post("/api/v1/users", headers=admin,
                    json={"name": "Copy", "email": account.email.upper()})
    assert r.status_code == 409 and code(r) == "EMAIL_TAKEN"
    assert client.patch(f"/api/v1/users/{account.id}", headers=admin,
                        json={"role": "GOD"}).status_code == 422


def test_the_demo_data_owner_is_not_a_manageable_user(client, admin):
    assert "synthetic-data@nexus.local" not in client.get("/api/v1/users", headers=admin).text
    with SessionLocal() as db:
        owner = db.scalar(select(User.id).where(User.email == "synthetic-data@nexus.local"))
    assert client.post(f"/api/v1/users/{owner}/reset-password", headers=admin).status_code == 404


def test_account_actions_are_recorded(browser, client, admin, account):
    sign_in(browser, account.email, "wrong-password")
    sign_in(browser, account.email, account.password)
    client.patch(f"/api/v1/users/{account.id}", headers=admin, json={"role": "ANALYST"})
    with SessionLocal() as db:
        rows = db.scalars(select(AuditLog).where(AuditLog.resource_type == "user",
                                                 AuditLog.resource_id == str(account.id))).all()
    assert {"ACCOUNT_CREATED", "LOGIN_FAILED", "LOGIN", "ACCOUNT_UPDATED"} <= {r.action for r in rows}
    assert account.password not in str([r.meta for r in rows])


# ------------------------------------------------------------ server commands

def test_demo_users_command(browser, capsys, monkeypatch, tmp_path):
    from app import manage
    path = f"{get_settings().data_dir}/demo-logins.txt"
    assert manage.main(["demo-users"]) == 0
    text = open(path, encoding="utf-8").read()
    logins = dict(zip([l.split()[-1] for l in text.splitlines() if "Email:" in l],
                      [l.split()[-1] for l in text.splitlines() if "Password:" in l]))
    assert len(logins) == 3
    for email, password in logins.items():
        assert sign_in(browser, email, password).status_code == 200
        assert password not in capsys.readouterr().out
    assert manage.main(["demo-users"]) == 0      # again: new passwords, same users
    email, password = next(iter(logins.items()))
    assert sign_in(browser, email, password).status_code == 401

    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    assert manage.main(["demo-users"]) == 1


def test_create_admin_command(browser, monkeypatch):
    from app import manage
    monkeypatch.setattr(manage.getpass, "getpass", lambda _prompt: GOOD)
    email = f"chief-{uuid.uuid4().hex[:8]}@agency.gov.in"
    assert manage.main(["create-admin", "--email", email, "--name", "Chief"]) == 0
    assert sign_in(browser, email, GOOD).json()["role"] == "ADMIN"
    assert manage.main(["create-admin", "--email", email, "--name", "Chief"]) == 1
