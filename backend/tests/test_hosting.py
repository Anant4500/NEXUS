"""What a hosted NEXUS does differently: its first administrator comes from the
settings, and it does not start where its data would be lost."""

import pytest
from sqlalchemy import select

import run
from app.core.config import get_settings
from app.core.database import SessionLocal, init_database
from app.core.errors import ApiError
from app.models import User
from app.services import account_service

EMAIL, PASSWORD = "first@agency.example", "Only-For-The-Start-1"


@pytest.fixture()
def nobody_is_admin(monkeypatch):
    """No administrator, inside a transaction that is undone."""
    init_database()
    monkeypatch.setenv("FIRST_ADMIN_EMAIL", EMAIL)
    monkeypatch.setenv("FIRST_ADMIN_PASSWORD", PASSWORD)
    get_settings.cache_clear()
    with SessionLocal() as db:
        monkeypatch.setattr(db, "commit", db.flush)
        for user in db.scalars(select(User).where(User.role == "ADMIN")):
            user.role = "ANALYST"
        db.flush()
        yield db
        db.rollback()


def test_the_first_administrator_has_to_choose_a_password(nobody_is_admin):
    db = nobody_is_admin
    assert account_service.create_first_admin(db)
    user = account_service.find_by_email(db, EMAIL)
    assert (user.role, user.status, user.must_change_password) == ("ADMIN", "ACTIVE", True)
    assert PASSWORD not in user.password_hash


def test_it_happens_only_once(nobody_is_admin, monkeypatch):
    """Whoever changes the settings later cannot make a second one."""
    db = nobody_is_admin
    assert account_service.create_first_admin(db)
    monkeypatch.setenv("FIRST_ADMIN_EMAIL", "second@agency.example")
    get_settings.cache_clear()
    assert not account_service.create_first_admin(db)
    assert account_service.find_by_email(db, "second@agency.example") is None


def test_an_easy_password_is_refused(nobody_is_admin, monkeypatch):
    monkeypatch.setenv("FIRST_ADMIN_PASSWORD", "password123")
    get_settings.cache_clear()
    with pytest.raises(ApiError):
        account_service.create_first_admin(nobody_is_admin)


def test_without_the_settings_nothing_happens(nobody_is_admin, monkeypatch):
    monkeypatch.setenv("FIRST_ADMIN_PASSWORD", "")
    get_settings.cache_clear()
    assert not account_service.create_first_admin(nobody_is_admin)


def test_on_railway_it_needs_a_volume(monkeypatch):
    monkeypatch.setenv("DATA_DIR", "/data")
    monkeypatch.setenv("RAILWAY_PROJECT_ID", "x")
    monkeypatch.delenv("RAILWAY_VOLUME_MOUNT_PATH", raising=False)
    with pytest.raises(SystemExit) as stopped:
        run.check_storage()
    assert "volume" in str(stopped.value)
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", "/somewhere")
    run.check_storage()
    assert run.os.environ["DATA_DIR"] == "/somewhere"


def test_elsewhere_the_data_stays_where_it_is(monkeypatch):
    monkeypatch.delenv("RAILWAY_PROJECT_ID", raising=False)
    monkeypatch.setenv("DATA_DIR", "/mine")
    run.check_storage()
    assert run.os.environ["DATA_DIR"] == "/mine"
