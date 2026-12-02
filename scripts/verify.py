#!/usr/bin/env python3
"""
verify.py — Deterministic verification suite for BiasAperture

Checks:
  1. Python AST syntax across codebase
  2. Ruff linter & formatting check
  3. Commit SHA integrity: Rejects placeholder tokens in commit references
     and validates all commit references are authentic 7-40 hex SHAs.

Run:
  python scripts/verify.py
  python scripts/verify.py --verbose

Exit codes: 0 = clean, 1 = errors found
"""

import ast
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

# Ensure local virtualenv binaries (.venv/Scripts or .venv/bin) are accessible
venv_scripts = os.path.join(ROOT, ".venv", "Scripts")
venv_bin = os.path.join(ROOT, ".venv", "bin")
os.environ["PATH"] = (
    venv_scripts + os.pathsep + venv_bin + os.pathsep + os.environ.get("PATH", "")
)

# Self-heal invalid SSL_CERT_FILE pointing to non-existent path (common Anaconda Windows issue)
if "SSL_CERT_FILE" in os.environ and not os.path.exists(os.environ["SSL_CERT_FILE"]):
    del os.environ["SSL_CERT_FILE"]

errors = []
passes = []

VERBOSE = "--verbose" in sys.argv


def ok(msg):
    passes.append(msg)
    if VERBOSE:
        print(f"  [PASS] {msg}")


def err(msg):
    errors.append(msg)
    print(f"  [FAIL] {msg}")


def check_python_syntax():
    print("\n[1/4] Python AST syntax check")
    py_files = []
    for scan_dir in ("src", "scripts"):
        if not os.path.isdir(scan_dir):
            continue
        for root_dir, _, files in os.walk(scan_dir):
            if any(
                d in root_dir for d in [".git", ".venv", "__pycache__", "graphify-out"]
            ):
                continue
            for file in files:
                if file.endswith(".py"):
                    py_files.append(os.path.join(root_dir, file))

    syntax_errors = 0
    for f in py_files:
        try:
            with open(f, encoding="utf-8") as fh:
                ast.parse(fh.read(), filename=f)
            ok(f"{f} AST parsed successfully")
        except SyntaxError as e:
            err(f"{f}: syntax error line {e.lineno}: {e.msg}")
            syntax_errors += 1

    if syntax_errors == 0:
        ok(f"all {len(py_files)} python files valid in src/ and scripts/")


def check_ruff():
    print("\n[2/4] Ruff lint and format verification")
    ruff = shutil.which("ruff")
    uv = shutil.which("uv")
    if ruff:
        command = [ruff]
    elif uv:
        command = [uv, "run", "--extra", "dev", "ruff"]
    else:
        err("Ruff is unavailable; lint and formatting could not be verified.")
        return

    for arguments in (["check", "src/"], ["format", "--check", "src/"]):
        label = "ruff " + " ".join(arguments)
        try:
            result = subprocess.run(
                command + arguments,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            err(f"{label} could not complete: {exc}")
            continue
        if result.returncode == 0:
            ok(f"{label} clean")
        else:
            detail = (result.stdout + "\n" + result.stderr).strip()
            err(f"{label} failed (exit {result.returncode}):\n{detail}")


def check_commit_sha_integrity():
    print("\n[3/4] Commit reference syntax & placeholders")
    placeholder_pattern = re.compile(
        r"\b(rel\d+|upg\d+|xtool\d+|dummy|todo)\b", re.IGNORECASE
    )
    commit_url_pattern = re.compile(r"github\.com/[^/]+/[^/]+/commit/([a-zA-Z0-9_\-]+)")
    sha_prop_pattern = re.compile(r"""sha:\s*['"]([^'"]+)['"]""")
    hex_sha_pattern = re.compile(r"^[0-9a-f]{7,40}$", re.IGNORECASE)

    scanned_extensions = {".md", ".py", ".json", ".ps1", ".txt", ".toml"}
    bad_shas = []

    for root_dir, _, files in os.walk("."):
        if any(
            d in root_dir
            for d in [".git", ".venv", "__pycache__", "graphify-out", ".uv-cache"]
        ):
            continue
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in scanned_extensions:
                file_path = os.path.join(root_dir, file)
                try:
                    with open(file_path, encoding="utf-8", errors="ignore") as fh:
                        content = fh.read()
                except Exception:
                    continue

                for m in commit_url_pattern.finditer(content):
                    sha = m.group(1)
                    if placeholder_pattern.match(sha) or not hex_sha_pattern.match(sha):
                        bad_shas.append(f"{file_path}: invalid commit URL SHA '{sha}'")

                for m in sha_prop_pattern.finditer(content):
                    sha = m.group(1)
                    if placeholder_pattern.match(sha) or not hex_sha_pattern.match(sha):
                        bad_shas.append(f"{file_path}: invalid sha property '{sha}'")

    if bad_shas:
        for b in bad_shas:
            err(b)
    else:
        ok("commit references use 7-40 hex syntax (0 placeholders found)")


def check_report_integrity():
    print("\n[4/4] Report integrity & self-healing reconciliation check")
    report_dir = os.path.join(ROOT, "report")
    if not os.path.exists(report_dir):
        err("report/ directory missing")
        return

    res = subprocess.run(
        [
            sys.executable,
            os.path.join(ROOT, "scripts", "reconcile_reports.py"),
            "--check",
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        ok("all canonical dossiers satisfy offline, evidence and PDF checks")
    else:
        err(
            f"Report reconciler check detected discrepancies:\n{res.stdout.strip()}"
        )
        print(
            "\n  --> Regenerate canonical reports from retained evidence; "
            "legacy display tables cannot recover statistical evidence."
        )

    src_dir = os.path.join(ROOT, "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    try:
        from pathlib import Path

        from bias_aperture.report.reconciler import ReportReconciler

        issues = ReportReconciler.audit_dossiers(Path(report_dir))
        if issues:
            for issue in issues:
                err(f"{issue.report_name}: [{issue.issue_type}] {issue.description}")
            print(
                "\n  --> Regenerate canonical reports from retained evidence; "
                "legacy display tables cannot recover statistical evidence."
            )
        else:
            ok("all canonical dossiers satisfy offline, evidence and PDF checks")
    except Exception as exc:
        err(f"Failed to execute report reconciler: {exc}")


def main():
    print(f"Running deterministic verification in {ROOT}")
    check_python_syntax()
    check_ruff()
    check_commit_sha_integrity()
    check_report_integrity()

    print(f"\n{'=' * 50}")
    print(f"Passed: {len(passes)}   Errors: {len(errors)}")
    if errors:
        print("\nFAILED — fix the above before proceeding.")
        sys.exit(1)
    print("\nALL CHECKS PASSED DETERMINISTICALLY.")
    sys.exit(0)


if __name__ == "__main__":
    main()
