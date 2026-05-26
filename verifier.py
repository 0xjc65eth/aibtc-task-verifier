#!/usr/bin/env python3
"""
Deterministic verifier for a narrow agent task class:

Claim: "This GitHub repository contains a runnable Python CLI with documented
usage, permissive license, and expected sample output."

Evidence: a JSON file with a local repository path, command to run, expected
JSON fields, and required files.

Mechanism: deterministic local re-execution. No LLM judge, no private data, no
network requirement after the repository/evidence is present.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_TIMEOUT_SECONDS = 20


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class VerificationResult:
    verdict: str
    checks: list[Check] = field(default_factory=list)
    cost: dict[str, Any] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "checks": [check.__dict__ for check in self.checks],
            "cost": self.cost,
        }


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def contains_case_insensitive(haystack: str, needle: str) -> bool:
    return needle.lower() in haystack.lower()


def check_required_files(repo: Path, required_files: list[str]) -> list[Check]:
    checks = []
    for file_name in required_files:
        file_path = repo / file_name
        checks.append(Check(f"required_file:{file_name}", file_path.is_file(), f"{file_name} {'exists' if file_path.is_file() else 'is missing'}"))
    return checks


def check_license(repo: Path, allowed: list[str]) -> Check:
    license_path = repo / "LICENSE"
    if not license_path.is_file():
        return Check("license", False, "LICENSE file is missing")
    text = license_path.read_text(encoding="utf-8", errors="replace")
    matched = [item for item in allowed if contains_case_insensitive(text, item)]
    return Check("license", bool(matched), f"matched {matched}" if matched else f"no allowed license marker found: {allowed}")


def check_readme_usage(repo: Path, required_terms: list[str]) -> Check:
    readme = repo / "README.md"
    if not readme.is_file():
        return Check("readme_usage", False, "README.md is missing")
    text = readme.read_text(encoding="utf-8", errors="replace")
    missing = [term for term in required_terms if not contains_case_insensitive(text, term)]
    return Check("readme_usage", not missing, "all required terms present" if not missing else f"missing terms: {missing}")


def run_command(repo: Path, command: list[str], timeout: int, expected_exit_codes: list[int]) -> tuple[Check, str]:
    start = time.monotonic()
    try:
        completed = subprocess.run(
            command,
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return Check("command", False, f"command timed out after {timeout}s"), ""

    elapsed = time.monotonic() - start
    detail = f"exit={completed.returncode}; elapsed_ms={int(elapsed * 1000)}"
    output = completed.stdout.strip()
    if completed.stderr.strip():
        detail += f"; stderr={completed.stderr.strip()[:240]}"
    return Check("command", completed.returncode in expected_exit_codes, detail), output


def check_json_output(output: str, expected: dict[str, Any]) -> Check:
    try:
        data = json.loads(output)
    except json.JSONDecodeError as error:
        return Check("json_output", False, f"stdout is not valid JSON: {error}")

    missing_paths = []
    mismatched = []

    for dotted_path, expected_value in expected.items():
        cursor: Any = data
        for part in dotted_path.split("."):
            if isinstance(cursor, list):
                try:
                    cursor = cursor[int(part)]
                except (ValueError, IndexError):
                    missing_paths.append(dotted_path)
                    cursor = None
                    break
            elif isinstance(cursor, dict) and part in cursor:
                cursor = cursor[part]
            else:
                missing_paths.append(dotted_path)
                cursor = None
                break

        if dotted_path in missing_paths:
            continue
        if expected_value != "*" and cursor != expected_value:
            mismatched.append({"path": dotted_path, "expected": expected_value, "actual": cursor})

    ok = not missing_paths and not mismatched
    detail = "expected JSON fields verified" if ok else f"missing={missing_paths}; mismatched={mismatched}"
    return Check("json_output", ok, detail)


def verify(evidence: dict[str, Any], evidence_path: Path) -> VerificationResult:
    start = time.monotonic()
    repo = Path(evidence["repo_path"])
    if not repo.is_absolute():
        repo = (evidence_path.parent / repo).resolve()

    checks: list[Check] = [Check("repo_path", repo.is_dir(), str(repo))]
    if not repo.is_dir():
        return VerificationResult("REJECT", checks, {"wall_ms": int((time.monotonic() - start) * 1000), "network_calls": 0, "sats_estimate": 0})

    checks.extend(check_required_files(repo, evidence.get("required_files", [])))
    checks.append(check_license(repo, evidence.get("allowed_licenses", ["MIT", "Apache", "BSD"])))
    checks.append(check_readme_usage(repo, evidence.get("readme_terms", [])))

    command = evidence.get("command")
    if command:
        expected_exit_codes = [int(item) for item in evidence.get("expected_exit_codes", [0])]
        command_check, output = run_command(repo, command, int(evidence.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)), expected_exit_codes)
        checks.append(command_check)
        if command_check.ok:
            checks.append(check_json_output(output, evidence.get("expected_json", {})))

    verdict = "ACCEPT" if all(check.ok for check in checks) else "REJECT"
    cost = {
        "wall_ms": int((time.monotonic() - start) * 1000),
        "network_calls": 0,
        "sats_estimate": 0,
        "trust_model": "deterministic local re-execution of public files",
    }
    return VerificationResult(verdict, checks, cost)


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a narrow GitHub CLI artifact claim from local evidence JSON.")
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()

    evidence = load_json(args.evidence)
    result = verify(evidence, args.evidence)
    print(json.dumps(result.as_json(), indent=2 if args.pretty else None, sort_keys=True))
    return 0 if result.verdict == "ACCEPT" else 2


if __name__ == "__main__":
    sys.exit(main())
