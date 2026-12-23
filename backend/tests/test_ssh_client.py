"""MO-03: SSH command construction rejects injection and keeps normal actions working."""

import subprocess

import pytest

from app.services.ssh_client import SSHClientService


class _Result:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


@pytest.fixture
def temp_known_hosts(tmp_path):
    path = tmp_path / "ssh_known_hosts"
    path.write_text("192.0.2.7 ssh-ed25519 AAAAFAKE\n")
    return str(path)


@pytest.fixture
def ssh(tmp_path, temp_known_hosts, monkeypatch):
    client = SSHClientService()
    client.ssh_user = "vpnmon"
    client.ssh_host = "vpn.example.internal"
    client.ssh_port = 22
    client.ssh_key_path = None
    client.ssh_known_hosts_path = temp_known_hosts
    client.ssh_ccd_path = "/etc/openvpn/ccd/"
    client._ccd_path_checked = True
    return client


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return _Result(stdout="exists\n")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


INJECTION_PAYLOADS = [
    "/etc/openvpn/ccd/a; rm -rf /",
    "/etc/openvpn/ccd/a\nrm -rf /",
    "/etc/openvpn/ccd/$(id)",
    "/etc/openvpn/ccd/`id`",
    "/etc/openvpn/ccd/a' ; id #",
    '/etc/openvpn/ccd/a" ; id #',
    "/etc/openvpn/ccd/../../etc/shadow",
]


def test_normal_commands_still_work(ssh, captured):
    ssh.list_directory("/etc/openvpn/ccd/")
    ssh.read_file("/etc/openvpn/ccd/ana")
    ssh.file_exists("/etc/openvpn/ccd/ana")
    ssh.get_file_info("/etc/openvpn/ccd/ana")

    remote_commands = [cmd[-1] for cmd, _ in captured]
    assert remote_commands == [
        "ls -1 /etc/openvpn/ccd/",
        "cat /etc/openvpn/ccd/ana",
        'test -f /etc/openvpn/ccd/ana && echo "exists" || echo "not_exists"',
        'stat -c "%s %Y" /etc/openvpn/ccd/ana',
    ]
    for cmd, kwargs in captured:
        assert isinstance(cmd, list)
        assert cmd[0] == "ssh"
        assert "shell" not in kwargs


def test_batch_commands_still_work(ssh, captured, monkeypatch):
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **kwargs: captured.append((cmd, kwargs)) or _Result(
            stdout="===FILE:/etc/openvpn/ccd/a=== \n1 2\n"
        ),
    )

    ssh.batch_read_files(["/etc/openvpn/ccd/a", "/etc/openvpn/ccd/b"])
    ssh.batch_get_file_info(["/etc/openvpn/ccd/a"])

    commands = [cmd[-1] for cmd, _ in captured]
    assert "for f in /etc/openvpn/ccd/a /etc/openvpn/ccd/b; do" in commands[0]
    assert 'cat "$f" 2>/dev/null' in commands[0]
    assert "for f in /etc/openvpn/ccd/a; do" in commands[1]
    assert 'stat -c "%s %Y" "$f"' in commands[1]


@pytest.mark.parametrize("payload", INJECTION_PAYLOADS)
@pytest.mark.parametrize(
    "method",
    ["list_directory", "read_file", "file_exists", "get_file_info", "batch_read_files", "batch_get_file_info"],
)
def test_injection_payloads_are_rejected_on_every_path(ssh, captured, payload, method):
    arg = [payload] if method.startswith("batch_") else payload

    with pytest.raises(ValueError):
        getattr(ssh, method)(arg)

    assert captured == []


def test_directory_exists_rejects_injection_without_running_ssh(ssh, captured):
    assert ssh._directory_exists("/etc/openvpn/ccd/a; id") is False
    assert captured == []


@pytest.mark.parametrize(
    "user,host",
    [
        ("root; rm -rf /", "vpn.example"),
        ("root", "vpn.example; id"),
        ("-oProxyCommand=id", "vpn.example"),
        ("root", "-oProxyCommand=id"),
        ("root$(id)", "vpn.example"),
        ("root", "vpn.example`id`"),
    ],
)
def test_unsafe_ssh_user_or_host_is_rejected(ssh, captured, user, host):
    ssh.ssh_user = user
    ssh.ssh_host = host

    with pytest.raises(ValueError):
        ssh.read_file("/etc/openvpn/ccd/ana")

    assert captured == []


@pytest.mark.parametrize("command", ["rm -rf /", "cat /etc/passwd; id", "ls /tmp\nrm -rf /"])
def test_remote_command_allowlist_rejects_other_commands(ssh, command):
    with pytest.raises(ValueError):
        ssh._validate_remote_command(command)


def test_remote_command_allowlist_accepts_known_commands(ssh):
    assert ssh._validate_remote_command("ls -1 /etc/openvpn/ccd/") is True
    assert ssh._validate_remote_command("find /etc/openvpn -maxdepth 3 -print | head -n 1") is True


def test_ssh_argv_uses_separate_options_for_user_and_host(ssh, captured):
    ssh.read_file("/etc/openvpn/ccd/ana")

    cmd = captured[0][0]
    assert "-l" in cmd
    assert cmd[cmd.index("-l") + 1] == "vpnmon"
    assert "vpn.example.internal" in cmd
    assert "vpnmon@vpn.example.internal" not in cmd
