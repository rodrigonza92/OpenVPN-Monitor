"""List settings must accept the plain comma-separated form from the environment.

pydantic-settings decodes complex fields at the source, before any validator, so
``AUTHORIZED_GROUPS=admins`` aborted the process with a SettingsError. These
tests pin both halves of the fix: the normalisation itself and the real boot,
which is where the crash happened.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import Settings, _normalize_list_env

BACKEND_ROOT = Path(__file__).resolve().parents[1]

BASE = {
    "openvpn_host": "127.0.0.1",
    "openvpn_port": 7505,
    "api_host": "127.0.0.1",
    "api_port": 8001,
    "jwt_secret_key": "test-" + "b" * 40,
    "auth_mode": "local",
    "local_admin_password": "test-only-strong-password-456",
}


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ('["vpn-admins"]', '["vpn-admins"]'),
        ("", ""),
        ("admins", '["admins"]'),
        ("admins, operadores", '["admins", "operadores"]'),
        (" admins ,, operadores ,", '["admins", "operadores"]'),
    ],
)
def test_normalizacion_de_lista(monkeypatch, entrada, esperado):
    monkeypatch.setenv("AUTHORIZED_GROUPS", entrada)
    _normalize_list_env("AUTHORIZED_GROUPS")
    assert os.environ["AUTHORIZED_GROUPS"] == esperado


def test_valor_separado_por_comas_llega_como_lista(monkeypatch):
    monkeypatch.setenv("AUTHORIZED_GROUPS", "admins, operadores")
    _normalize_list_env("AUTHORIZED_GROUPS")

    settings = Settings(**{**BASE, "cors_origins": ["http://x"]})

    assert settings.authorized_groups == ["admins", "operadores"]


def test_lista_json_sigue_funcionando(monkeypatch):
    monkeypatch.setenv("AUTHORIZED_GROUPS", '["solo-este"]')
    _normalize_list_env("AUTHORIZED_GROUPS")

    settings = Settings(**{**BASE, "cors_origins": ["http://x"]})

    assert settings.authorized_groups == ["solo-este"]


def test_el_modulo_arranca_con_el_valor_sin_corchetes():
    """The real failure mode: importing app.config with a plain env value.

    Runs in a subprocess because the module builds ``settings`` at import time,
    which is exactly the step that used to raise SettingsError.
    """
    entorno = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(BACKEND_ROOT),
        "OPENVPN_HOST": "127.0.0.1",
        "OPENVPN_PORT": "7505",
        "API_HOST": "127.0.0.1",
        "API_PORT": "8001",
        "JWT_SECRET_KEY": "test-" + "c" * 40,
        "AUTHORIZED_GROUPS": "admins, operadores",
        "CORS_ORIGINS": "http://localhost:5173, http://localhost:8090",
        "AUTH_MODE": "local",
        "LOCAL_ADMIN_PASSWORD": "test-only-strong-password-456",
    }

    resultado = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json; from app.config import settings; "
            "print(json.dumps({'groups': settings.authorized_groups, "
            "'cors': settings.cors_origins}))",
        ],
        cwd=str(BACKEND_ROOT),
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert resultado.returncode == 0, resultado.stderr[-800:]
    datos = json.loads(resultado.stdout.strip().splitlines()[-1])
    assert datos["groups"] == ["admins", "operadores"]
    assert datos["cors"] == ["http://localhost:5173", "http://localhost:8090"]
