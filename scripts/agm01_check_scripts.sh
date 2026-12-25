#!/usr/bin/env bash
# Syntax-check AGM-01 shell scripts and embedded Python fragments.
set -euo pipefail

AGM01_BASE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$AGM01_BASE"

scripts=(
  scripts/agm01_readonly_runtime_audit.sh
  scripts/agm01_owner_manual_approve.sh
  scripts/agm01_isolated_contour.sh
  scripts/agm01_check_scripts.sh
)

for script in "${scripts[@]}"; do
  bash -n "$script"
  echo "bash_n_ok=${script}"
done

python3 - <<'PY'
from __future__ import annotations

import ast
import pathlib
import re
import subprocess
import sys

AGM01_BASE = pathlib.Path(".")
SCRIPTS = [
    AGM01_BASE / "scripts/agm01_readonly_runtime_audit.sh",
    AGM01_BASE / "scripts/agm01_owner_manual_approve.sh",
    AGM01_BASE / "scripts/agm01_isolated_contour.sh",
    AGM01_BASE / "scripts/agm01_check_scripts.sh",
]
HEREDOC = re.compile(r"python3?\s+-\s+<<'PY'\n(.*?)\nPY\n", re.S)


def extract_python(path: pathlib.Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [match.group(1) for match in HEREDOC.finditer(text)]


audit = AGM01_BASE / "scripts/agm01_readonly_runtime_audit.sh"
audit_text = audit.read_text(encoding="utf-8")
if "python -c" in audit_text:
    raise SystemExit("readonly audit still uses python -c; heredoc is required")
if r'\"' in audit_text:
    raise SystemExit("readonly audit still contains escaped quotes")

fragments = 0
for script in SCRIPTS:
    for index, source in enumerate(extract_python(script), start=1):
        ast.parse(source)
        fragments += 1
        print(f"python_syntax_ok={script} fragment={index}")

if fragments < 2:
    raise SystemExit(f"expected embedded Python fragments, found {fragments}")

probe = extract_python(audit)
if len(probe) != 1:
    raise SystemExit("readonly audit must contain exactly one Python heredoc")

completed = subprocess.run(
    [sys.executable, "-c", probe[0]],
    check=False,
    capture_output=True,
    text=True,
    env={
        "APP_VERSION": "agm01-syntax",
        "APP_COMMIT_SHA": "syntax-check",
        "ORCHESTRATION_ENGINE": "rule_based",
        "PATH": "/usr/bin:/bin",
    },
)
if completed.returncode != 0:
    raise SystemExit(completed.stderr or "readonly python fragment failed")
if "APP_VERSION=agm01-syntax" not in completed.stdout:
    raise SystemExit("readonly python fragment did not print APP_VERSION")
if "openai_api_key_set=no" not in completed.stdout:
    raise SystemExit("readonly python fragment did not print secret-presence flags")
print("python_fragment_exec_ok=scripts/agm01_readonly_runtime_audit.sh")
print("PASS: AGM-01 script syntax")
PY
