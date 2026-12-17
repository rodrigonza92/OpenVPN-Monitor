"""C4 (tranche 2, follow-up): the entrypoint must hand uvicorn an EXACT proxy IP.

uvicorn 0.24 compares ``--forwarded-allow-ips`` against the peer IP as an exact
host list, so the previous CIDR default was silently inert. These tests run the
real ``docker-entrypoint.sh`` with a stubbed ``uvicorn`` (which records its
argv), a stubbed ``python3``/``getent`` (which control name resolution) and an
empty ``HOME``, so nothing is started and no SSH key is touched.
"""

import os
import re
import subprocess
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = BACKEND_ROOT / "docker-entrypoint.sh"

EXACT_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def _write_stub(directory: Path, name: str, body: str) -> None:
    stub = directory / name
    stub.write_text("#!/bin/sh\n" + body + "\n")
    stub.chmod(0o755)


def _run_entrypoint(
    tmp_path: Path,
    *,
    env=None,
    python3_output: str = "",
    python3_ok: bool = True,
    getent_output: str = "",
    getent_ok: bool = True,
):
    """Run the real entrypoint with every external command it calls stubbed.

    The environment is built from scratch (never copied from the host), so an
    unset FORWARDED_ALLOW_IPS stays unset.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    argv_file = tmp_path / "uvicorn-argv.txt"

    _write_stub(bin_dir, "uvicorn", f'printf "%s\\n" "$@" > "{argv_file}"')
    if python3_ok:
        _write_stub(bin_dir, "python3", f'echo "{python3_output}"')
    else:
        _write_stub(bin_dir, "python3", "exit 1")
    if getent_ok:
        _write_stub(bin_dir, "getent", f'echo "{getent_output}"')
    else:
        _write_stub(bin_dir, "getent", "exit 1")

    home = tmp_path / "home"
    home.mkdir()

    run_env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "API_PORT": "8001",
    }
    run_env.update(env or {})

    process = subprocess.run(
        ["bash", str(ENTRYPOINT)],
        env=run_env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    argv = argv_file.read_text().splitlines() if argv_file.exists() else []
    return process, argv


def _flag_value(argv, flag):
    assert flag in argv, f"{flag} missing from uvicorn argv: {argv}"
    return argv[argv.index(flag) + 1]


def test_unset_env_var_resolves_the_frontend_container_ip(tmp_path):
    process, argv = _run_entrypoint(tmp_path, python3_output="172.18.0.7")

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--proxy-headers") == "--forwarded-allow-ips"
    allow_ips = _flag_value(argv, "--forwarded-allow-ips")
    assert allow_ips == "172.18.0.7"
    assert EXACT_IPV4.match(allow_ips)
    assert "*" not in allow_ips
    assert "WARNING" not in process.stderr


def test_falls_back_to_getent_when_python_3_fails(tmp_path):
    process, argv = _run_entrypoint(
        tmp_path,
        python3_ok=False,
        getent_output="172.18.0.9  frontend",
    )

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--forwarded-allow-ips") == "172.18.0.9"


def test_falls_back_to_loopback_when_resolution_fails(tmp_path):
    process, argv = _run_entrypoint(tmp_path, python3_ok=False, getent_ok=False)

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--forwarded-allow-ips") == "127.0.0.1"
    assert "WARNING" in process.stderr
    assert "FORWARDED_ALLOW_IPS" in process.stderr


def test_explicit_env_var_wins_over_resolution(tmp_path):
    process, argv = _run_entrypoint(
        tmp_path,
        env={"FORWARDED_ALLOW_IPS": "203.0.113.9"},
        python3_output="172.18.0.7",
    )

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--forwarded-allow-ips") == "203.0.113.9"
    assert "WARNING" not in process.stderr


def test_cidr_env_var_is_passed_through_but_warned_about(tmp_path):
    process, argv = _run_entrypoint(
        tmp_path, env={"FORWARDED_ALLOW_IPS": "172.16.0.0/12"}
    )

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--forwarded-allow-ips") == "172.16.0.0/12"
    assert "CIDR" in process.stderr
    assert "WARNING" in process.stderr


def test_api_port_expansion_still_works(tmp_path):
    process, argv = _run_entrypoint(
        tmp_path, env={"API_PORT": "9123"}, python3_output="172.18.0.7"
    )

    assert process.returncode == 0, process.stderr
    assert _flag_value(argv, "--port") == "9123"
