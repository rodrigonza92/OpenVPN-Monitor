"""C1: the backend refuses placeholder or weak secrets (audit finding C1)."""

import pytest
from pydantic import ValidationError

from app.config import MIN_JWT_SECRET_BYTES


def test_known_jwt_secret_literal_is_rejected(make_settings):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(jwt_secret_key="change_me_to_a_random_secret")

    assert "published in this repository" in str(excinfo.value)


def test_known_local_admin_password_literal_is_rejected(make_settings):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(local_admin_password="change_this_password")

    assert "published in this repository" in str(excinfo.value)


def test_short_jwt_secret_is_rejected(make_settings):
    too_short = "a" * (MIN_JWT_SECRET_BYTES - 1)

    with pytest.raises(ValidationError) as excinfo:
        make_settings(jwt_secret_key=too_short)

    assert f"at least {MIN_JWT_SECRET_BYTES} bytes" in str(excinfo.value)


def test_jwt_secret_at_the_floor_is_accepted(make_settings):
    settings = make_settings(jwt_secret_key="b" * MIN_JWT_SECRET_BYTES)

    assert settings.jwt_secret_key == "b" * MIN_JWT_SECRET_BYTES


def test_local_mode_requires_an_admin_password(make_settings):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(local_admin_password=None)

    assert "LOCAL_ADMIN_PASSWORD is required" in str(excinfo.value)


def test_local_mode_rejects_the_empty_password_injected_by_compose(make_settings):
    # docker-compose.yml passes LOCAL_ADMIN_PASSWORD="" when it is unset.
    with pytest.raises(ValidationError) as excinfo:
        make_settings(local_admin_password="")

    assert "LOCAL_ADMIN_PASSWORD is required" in str(excinfo.value)


def test_ldap_mode_accepts_the_empty_password_injected_by_compose(make_settings):
    settings = make_settings(
        auth_mode="ldap",
        local_admin_password="",
        ldap_server="ldaps://dc01.example.com",
        ldap_domain="example.com",
        ldap_base_dn="DC=example,DC=com",
        ldap_bind_user="CN=svc-monitor,DC=example,DC=com",
        ldap_bind_password="not-a-real-password",
        ldap_user_search_base="OU=Users,DC=example,DC=com",
        ldap_group_search_base="OU=Groups,DC=example,DC=com",
    )

    assert settings.local_admin_password == ""


def test_jwt_secret_length_is_measured_in_utf8_bytes(make_settings):
    # 16 two-byte characters = 32 bytes, accepted; 15 = 30 bytes, rejected.
    settings = make_settings(jwt_secret_key="\u00e1" * 16)

    assert settings.jwt_secret_key == "\u00e1" * 16

    with pytest.raises(ValidationError) as excinfo:
        make_settings(jwt_secret_key="\u00e1" * 15)

    assert "at least 32 bytes" in str(excinfo.value)


def test_ldap_mode_does_not_require_a_local_admin_password(make_settings):
    settings = make_settings(
        auth_mode="ldap",
        local_admin_password=None,
        ldap_server="ldaps://dc01.example.com",
        ldap_domain="example.com",
        ldap_base_dn="DC=example,DC=com",
        ldap_bind_user="CN=svc-monitor,DC=example,DC=com",
        ldap_bind_password="not-a-real-password",
        ldap_user_search_base="OU=Users,DC=example,DC=com",
        ldap_group_search_base="OU=Groups,DC=example,DC=com",
    )

    assert settings.auth_mode == "ldap"


# MO-01: python-jose has an unpatched algorithm-confusion advisory, so the
# signing algorithm must stay pinned to HS256 at startup.

def test_jwt_algorithm_hs256_is_accepted(make_settings):
    settings = make_settings(jwt_algorithm="HS256")

    assert settings.jwt_algorithm == "HS256"


def test_jwt_algorithm_defaults_to_hs256(make_settings):
    settings = make_settings()

    assert settings.jwt_algorithm == "HS256"


@pytest.mark.parametrize("algorithm", ["RS256", "ES256", "HS384", "hs256", "Hs256", "", "none"])
def test_jwt_algorithm_other_values_are_rejected(make_settings, algorithm):
    with pytest.raises(ValidationError) as excinfo:
        make_settings(jwt_algorithm=algorithm)

    assert "JWT_ALGORITHM must be 'HS256'" in str(excinfo.value)
