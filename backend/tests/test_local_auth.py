"""C11: local auth does not reveal the failure cause and compares in constant time."""

import logging

import pytest

from app.auth import local_client as local_client_module
from app.auth.local_client import AUTH_FAILED_MESSAGE, LocalAuthClient

ADMIN_USER = "admin"
ADMIN_PASSWORD = "test-only-strong-password-123"


def test_both_failures_log_the_same_record(caplog):
    client = LocalAuthClient()

    with caplog.at_level(logging.WARNING, logger="app.auth.local_client"):
        caplog.clear()
        assert client.authenticate(ADMIN_USER, "wrong-password") is None
        wrong_password_records = [
            (record.levelname, record.getMessage()) for record in caplog.records
        ]

        caplog.clear()
        assert client.authenticate("not-the-admin", ADMIN_PASSWORD) is None
        unknown_user_records = [
            (record.levelname, record.getMessage()) for record in caplog.records
        ]

    assert wrong_password_records == unknown_user_records
    assert wrong_password_records == [("WARNING", AUTH_FAILED_MESSAGE)]


def test_failure_log_does_not_name_the_user(caplog):
    client = LocalAuthClient()

    with caplog.at_level(logging.DEBUG, logger="app.auth.local_client"):
        caplog.clear()
        assert client.authenticate("leaked-username", "wrong-password") is None
        failure_records = [
            record.getMessage()
            for record in caplog.records
            if record.levelno == logging.WARNING
        ]

    assert failure_records == [AUTH_FAILED_MESSAGE]
    assert "leaked-username" not in " ".join(failure_records)


def test_password_is_checked_even_when_the_username_does_not_match(monkeypatch):
    calls = []
    original_checkpw = local_client_module._bcrypt.checkpw

    def counting_checkpw(password, hashed):
        calls.append(1)
        return original_checkpw(password, hashed)

    monkeypatch.setattr(local_client_module._bcrypt, "checkpw", counting_checkpw)
    client = LocalAuthClient()

    assert client.authenticate("not-the-admin", ADMIN_PASSWORD) is None

    assert calls == [1]


@pytest.mark.parametrize(
    "username,password",
    [
        (ADMIN_USER, ""),
        ("", ADMIN_PASSWORD),
        (ADMIN_USER, "x" * 100),
        ("not-the-admin", "x" * 100),
        (ADMIN_USER, None),
        (None, ADMIN_PASSWORD),
        (None, None),
    ],
)
def test_edge_case_credentials_return_none_without_raising(username, password):
    client = LocalAuthClient()

    assert client.authenticate(username, password) is None


def test_successful_authentication_still_works():
    client = LocalAuthClient()

    user = client.authenticate(ADMIN_USER, ADMIN_PASSWORD)

    assert user is not None
    assert user["username"] == ADMIN_USER
    assert user["is_authorized"] is True
