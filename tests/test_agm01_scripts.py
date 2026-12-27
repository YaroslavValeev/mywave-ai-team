"""AGM-01 script syntax and isolated-copy guards.

These tests never start the dashboard and never touch production.
"""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

AGM01_BASE = Path(__file__).resolve().parents[1]
SCRIPTS = [
    AGM01_BASE / "scripts" / "agm01_readonly_runtime_audit.sh",
    AGM01_BASE / "scripts" / "agm01_owner_manual_approve.sh",
    AGM01_BASE / "scripts" / "agm01_isolated_contour.sh",
    AGM01_BASE / "scripts" / "agm01_check_scripts.sh",
]
MANUAL = AGM01_BASE / "scripts" / "agm01_owner_manual_approve.sh"
CHECKER = AGM01_BASE / "scripts" / "agm01_check_scripts.sh"


def _clean_env(**overrides: str) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "LANG": os.environ.get("LANG", "C"),
        "LC_ALL": os.environ.get("LC_ALL", "C"),
    }
    env.update(overrides)
    return env


def _run(args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=AGM01_BASE,
        env=env or _clean_env(),
        check=False,
        capture_output=True,
        text=True,
    )


def test_agm01_scripts_are_executable_and_parse_with_bash_n():
    for script in SCRIPTS:
        assert script.is_file(), script
        mode = script.stat().st_mode
        if not (mode & stat.S_IXUSR):
            script.chmod(mode | stat.S_IXUSR)
        parsed = _run(["bash", "-n", str(script)])
        assert parsed.returncode == 0, parsed.stderr


def test_agm01_embedded_python_and_readonly_fragment_execute():
    checked = _run(["bash", str(CHECKER)])
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert "PASS: AGM-01 script syntax" in checked.stdout
    assert "python_fragment_exec_ok=scripts/agm01_readonly_runtime_audit.sh" in checked.stdout
    audit = (AGM01_BASE / "scripts" / "agm01_readonly_runtime_audit.sh").read_text(encoding="utf-8")
    assert "python -c" not in audit
    assert r'\"' not in audit
    assert "docker exec -i" in audit


def test_agm01_manual_approve_guard_accepts_clean_isolated_copy():
    result = _run(["bash", str(MANUAL), "--guard-only"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS: isolated copy guard" in result.stdout


@pytest.mark.parametrize(
    "token_name",
    [
        "TELEGRAM_BOT_TOKEN",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "CURSOR_API_KEY",
        "OPENAI_API_KEY",
    ],
)
def test_agm01_manual_approve_guard_refuses_tokens(token_name: str):
    result = _run(
        ["bash", str(MANUAL), "--guard-only"],
        env=_clean_env(**{token_name: "agm01-fake-token"}),
    )
    assert result.returncode == 2
    assert "REFUSE:" in result.stderr
    assert token_name in result.stderr
    assert "agm01-fake-token" not in result.stdout
    assert "agm01-fake-token" not in result.stderr


def test_agm01_manual_approve_guard_refuses_real_owner_key():
    result = _run(
        ["bash", str(MANUAL), "--guard-only"],
        env=_clean_env(OWNER_API_KEY="production-looking-key"),
    )
    assert result.returncode == 2
    assert "OWNER_API_KEY" in result.stderr
    assert "production-looking-key" not in result.stderr


def test_agm01_manual_approve_guard_refuses_env_file():
    env_path = AGM01_BASE / ".env"
    assert not env_path.exists(), "workspace already has .env; isolated guard test cannot run safely"
    env_path.write_text("TELEGRAM_BOT_TOKEN=agm01-must-not-print\n", encoding="utf-8")
    try:
        result = _run(["bash", str(MANUAL), "--guard-only"])
        assert result.returncode == 2
        assert ".env" in result.stderr
        assert "agm01-must-not-print" not in result.stdout
        assert "agm01-must-not-print" not in result.stderr
    finally:
        if env_path.exists():
            env_path.unlink()
        assert not env_path.exists()
