"""C3: LDAP TLS validates the server certificate unless explicitly disabled."""

import logging
import ssl

import pytest

from app.auth.ldap_client import LDAPAuthClient
from app.config import settings


def _fake_ca_file(tmp_path):
    """ldap3 validates that the CA path exists when Tls is constructed."""
    ca_file = tmp_path / "corporate-ca.pem"
    ca_file.write_text("-----BEGIN CERTIFICATE-----\ntest-only\n-----END CERTIFICATE-----\n")
    return str(ca_file)


def test_tls_requires_certificate_validation_without_ca():
    client = LDAPAuthClient(tls_ca_cert=None, allow_insecure_tls=False)

    tls = client._build_tls()

    assert tls is not None
    assert tls.validate == ssl.CERT_REQUIRED
    assert tls.ca_certs_file is None


def test_tls_uses_the_configured_ca(tmp_path):
    ca_file = _fake_ca_file(tmp_path)
    client = LDAPAuthClient(tls_ca_cert=ca_file, allow_insecure_tls=False)

    tls = client._build_tls()

    assert tls.validate == ssl.CERT_REQUIRED
    assert tls.ca_certs_file == ca_file


def test_insecure_tls_requires_the_explicit_opt_in_and_warns(caplog):
    # Constructed outside the capture block on purpose: the assertion below must
    # prove that _build_tls() itself warns when an insecure handshake happens.
    client = LDAPAuthClient(tls_ca_cert=None, allow_insecure_tls=True)

    with caplog.at_level(logging.WARNING, logger="app.auth.ldap_client"):
        caplog.clear()
        tls = client._build_tls()

    assert tls.validate == ssl.CERT_NONE
    assert len(caplog.records) == 1
    assert "LDAP_ALLOW_INSECURE_TLS" in caplog.text
    assert "NOT validated" in caplog.text


def test_insecure_opt_in_is_ignored_when_a_ca_is_configured(tmp_path, caplog):
    ca_file = _fake_ca_file(tmp_path)

    with caplog.at_level(logging.WARNING, logger="app.auth.ldap_client"):
        client = LDAPAuthClient(tls_ca_cert=ca_file, allow_insecure_tls=True)
        tls = client._build_tls()

    assert tls.validate == ssl.CERT_REQUIRED
    assert "LDAP_ALLOW_INSECURE_TLS" not in caplog.text


def test_startup_warning_only_when_tls_is_actually_used(monkeypatch, caplog):
    monkeypatch.setattr(settings, "ldap_server", None)
    monkeypatch.setattr(settings, "ldap_start_tls", False)

    with caplog.at_level(logging.WARNING, logger="app.auth.ldap_client"):
        LDAPAuthClient(tls_ca_cert=None, allow_insecure_tls=True)

    assert caplog.records == []

    monkeypatch.setattr(settings, "ldap_server", "ldaps://dc01.example.com")

    with caplog.at_level(logging.WARNING, logger="app.auth.ldap_client"):
        LDAPAuthClient(tls_ca_cert=None, allow_insecure_tls=True)

    assert "startup" in caplog.text


@pytest.mark.parametrize("server", ["ldaps://dc01.example.com", "dc01.example.com"])
def test_start_tls_counts_as_tls_in_use(monkeypatch, server):
    monkeypatch.setattr(settings, "ldap_server", server)
    monkeypatch.setattr(settings, "ldap_start_tls", True)

    client = LDAPAuthClient(tls_ca_cert=None, allow_insecure_tls=True)

    assert client._uses_tls() is True


# MO-05: reject the insecure LDAP TLS opt-in in production (default); allow it
# only in an explicitly marked non-production environment.

def test_insecure_ldap_tls_is_rejected_in_production(make_settings):
    from pydantic import ValidationError

    with pytest.raises(ValidationError) as excinfo:
        make_settings(ldap_allow_insecure_tls=True)

    message = str(excinfo.value)
    assert "LDAP_ALLOW_INSECURE_TLS" in message
    assert "ENVIRONMENT" in message
    assert "LDAP_TLS_CA_CERT" in message


def test_insecure_ldap_tls_is_allowed_in_explicit_non_production(make_settings, caplog):
    with caplog.at_level(logging.WARNING, logger="app.config"):
        settings_obj = make_settings(environment="development", ldap_allow_insecure_tls=True)

    assert settings_obj.ldap_allow_insecure_tls is True
    assert settings_obj.environment == "development"
    assert "non-production" in caplog.text
    assert "LDAP_ALLOW_INSECURE_TLS" in caplog.text


def test_production_allows_secure_ldap_tls_configuration(make_settings):
    settings_obj = make_settings(ldap_allow_insecure_tls=False)

    assert settings_obj.ldap_allow_insecure_tls is False
    assert settings_obj.enable_docs is False


def test_non_production_without_insecure_opt_in_is_silent(make_settings, caplog):
    with caplog.at_level(logging.WARNING, logger="app.config"):
        settings_obj = make_settings(environment="development", ldap_allow_insecure_tls=False)

    assert settings_obj.ldap_allow_insecure_tls is False
    assert "LDAP_ALLOW_INSECURE_TLS" not in caplog.text
