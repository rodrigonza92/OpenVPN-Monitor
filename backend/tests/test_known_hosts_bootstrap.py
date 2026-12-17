"""C9 (tranche 5): no real host keys in the repository.

Two layers:

* Shell-level tests run the REAL ``docker-entrypoint.sh`` with stubbed
  ``ssh-keyscan``/``uvicorn``/``python3``/``getent`` and an empty ``HOME``,
  so no network is touched, nothing is started and no SSH key is read.
  They pin the TOFU bootstrap: the entrypoint seeds the known_hosts file
  with ssh-keyscan only when SSH_HOST is set and the file is missing or
  empty, and a failed scan never aborts startup (the app fails closed at
  SSH time instead).
* Static tests pin the guard in the entrypoint script and fail if any
  file tracked by git ever carries host-key material again.
"""

import os
import re
import subprocess
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
ENTRYPOINT = BACKEND_ROOT / "docker-entrypoint.sh"

# A fake key body short enough that this test file itself can never match
# the host-key pattern asserted by the static test below.
FAKE_KEY_LINE = "192.0.2.99 ssh-ed25519 AAAAFAKEFAKEFAKE"

# Every SSH public key blob is base64 of a length-prefixed string, so it
# always starts with "AAAA" followed by a long base64 run. Built from pieces
# so this very file cannot contain the literal it searches for.
HOST_KEY_PATTERN = re.compile("AAAA[" + "A-Za-z0-9+/=" + "]{40,}")

# Tracked assets that are legitimately binary; the text scan skips them.
BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".webp", ".pdf", ".db", ".mmdb",
}


def _write_stub(directory: Path, name: str, body: str) -> None:
    stub = directory / name
    stub.write_text("#!/bin/sh\n" + body + "\n")
    stub.chmod(0o755)


def _run_entrypoint(
    tmp_path: Path,
    *,
    env=None,
    keyscan_output: str = FAKE_KEY_LINE,
    keyscan_ok: bool = True,
):
    """Run the real entrypoint with every external command it calls stubbed.

    The environment is built from scratch (never copied from the host), so an
    unset SSH_HOST stays unset and the entrypoint must not scan anything.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    argv_file = tmp_path / "uvicorn-argv.txt"
    keyscan_args_file = tmp_path / "keyscan-args.txt"

    _write_stub(bin_dir, "uvicorn", f'printf "%s\\n" "$@" > "{argv_file}"')
    if keyscan_ok:
        keyscan_body = f'printf "%s\\n" "$@" > "{keyscan_args_file}"\nprintf "%s\\n" "{keyscan_output}"'
    else:
        keyscan_body = f'printf "%s\\n" "$@" > "{keyscan_args_file}"\nexit 1'
    _write_stub(bin_dir, "ssh-keyscan", keyscan_body)
    _write_stub(bin_dir, "python3", 'echo "172.18.0.7"')
    _write_stub(bin_dir, "getent", 'echo "172.18.0.7 frontend"')

    home = tmp_path / "home"
    home.mkdir(exist_ok=True)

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
    return process, argv, keyscan_args_file


def test_seeds_known_hosts_when_ssh_host_is_set(tmp_path):
    known_hosts = tmp_path / "ssh_known_hosts"
    process, argv, keyscan_args = _run_entrypoint(
        tmp_path,
        env={
            "SSH_HOST": "vpn.example.internal",
            "SSH_PORT": "2222",
            "SSH_KNOWN_HOSTS_PATH": str(known_hosts),
        },
    )

    # Startup is never blocked by the bootstrap.
    assert process.returncode == 0, process.stderr
    assert argv and argv[argv.index("--port") + 1] == "8001"

    # The scan used the configured port, the 10s timeout and the host.
    args = keyscan_args.read_text().splitlines()
    assert args == ["-p", "2222", "-T", "10", "vpn.example.internal"]

    # The seeded file contains exactly what ssh-keyscan produced.
    assert known_hosts.read_text().splitlines() == [FAKE_KEY_LINE]

    # The TOFU warning is loud and explains the escape hatch.
    assert "WARNING" in process.stderr
    assert "trust-on-first-use" in process.stderr
    assert "SSH_KNOWN_HOSTS_PATH" in process.stderr


def test_no_scan_when_ssh_host_is_unset(tmp_path):
    known_hosts = tmp_path / "ssh_known_hosts"
    process, argv, keyscan_args = _run_entrypoint(
        tmp_path, env={"SSH_KNOWN_HOSTS_PATH": str(known_hosts)}
    )

    assert process.returncode == 0, process.stderr
    assert argv, "uvicorn must still start"
    assert not known_hosts.exists(), "nothing may be generated without SSH_HOST"
    assert not keyscan_args.exists(), "ssh-keyscan must not run without SSH_HOST"
    assert "known_hosts" not in process.stderr


def test_preseeded_known_hosts_is_preserved(tmp_path):
    known_hosts = tmp_path / "ssh_known_hosts"
    known_hosts.write_text("192.0.2.7 ssh-ed25519 AAAAPRESEEDED\n")
    process, argv, keyscan_args = _run_entrypoint(
        tmp_path,
        env={
            "SSH_HOST": "vpn.example.internal",
            "SSH_KNOWN_HOSTS_PATH": str(known_hosts),
        },
    )

    assert process.returncode == 0, process.stderr
    assert argv, "uvicorn must still start"
    assert not keyscan_args.exists(), "an existing file must not be rescanned"
    assert known_hosts.read_text() == "192.0.2.7 ssh-ed25519 AAAAPRESEEDED\n"
    assert "WARNING" not in process.stderr


def test_failed_scan_does_not_abort_startup(tmp_path):
    known_hosts = tmp_path / "ssh_known_hosts"
    process, argv, keyscan_args = _run_entrypoint(
        tmp_path,
        env={
            "SSH_HOST": "unreachable.example.internal",
            "SSH_KNOWN_HOSTS_PATH": str(known_hosts),
        },
        keyscan_ok=False,
    )

    # The app still boots; SSH access itself fails closed later.
    assert process.returncode == 0, process.stderr
    assert argv, "uvicorn must still start"
    assert "WARNING" in process.stderr


def test_entrypoint_contains_the_known_hosts_guard():
    script = ENTRYPOINT.read_text()

    # The guard honours the documented override path and the scan is bounded.
    assert "${SSH_KNOWN_HOSTS_PATH:-/app/data/ssh_known_hosts}" in script
    assert 'ssh-keyscan -p "${SSH_PORT:-22}" -T 10 "$SSH_HOST"' in script

    # A failed scan must not leave an empty known_hosts behind (the backend
    # would accept it as present and fail later with a confusing error).
    assert "KNOWN_HOSTS_TMP=" in script
    assert 'mv "$KNOWN_HOSTS_TMP" "$KNOWN_HOSTS_FILE"' in script
    assert 'rm -f "$KNOWN_HOSTS_TMP"' in script

    # TOFU is only ever a fallback, advertised as such.
    assert "trust-on-first-use" in script

    # The bootstrap must happen before uvicorn replaces the shell.
    guard_pos = script.index("SSH_KNOWN_HOSTS_PATH")
    exec_pos = script.index("exec uvicorn")
    assert guard_pos < exec_pos, "the known_hosts guard must run before uvicorn"


def test_no_tracked_file_contains_a_host_key():
    tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    # The real file was removed from the index (git rm, no commit needed).
    assert "backend/ssh_known_hosts" not in tracked

    offenders = []
    for rel in tracked:
        path = REPO_ROOT / rel
        if path.suffix.lower() in BINARY_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        if HOST_KEY_PATTERN.search(text):
            offenders.append(rel)

    assert not offenders, f"tracked files carry host-key material: {offenders}"
