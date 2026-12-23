"""MO-02: the development compose file must not publish the backend on every interface."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE = REPO_ROOT / "docker-compose.yml"


def test_dev_compose_binds_backend_port_to_loopback_only():
    text = COMPOSE.read_text()

    assert '"8001:8001"' not in text
    assert "- 8001:8001" not in text
    assert '"127.0.0.1:8001:8001"' in text
