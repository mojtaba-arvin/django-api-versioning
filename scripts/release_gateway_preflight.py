#!/usr/bin/env python3
"""Repository-owned, fail-closed preflight for Gateway-driven releases."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 is part of the supported test matrix.
    import tomli as tomllib


class PreflightError(RuntimeError):
    """The requested release is not safe to start."""


def _run(*command: str) -> str:
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise PreflightError(
            f"{' '.join(command)} failed (exit {result.returncode})"
            + (f": {detail}" if detail else ".")
        )
    return result.stdout.strip()


def validate_release_inputs(version: str, expected_sha: str) -> None:
    version_pattern = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    if not re.fullmatch(version_pattern, version):
        raise PreflightError(f"Expected a stable X.Y.Z version, got {version!r}.")
    if not re.fullmatch(r"[0-9a-f]{40}", expected_sha):
        raise PreflightError(
            "expected_sha must be a full lowercase 40-character commit SHA."
        )

    if os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise PreflightError(
            "Release preflight must run from the protected main branch."
        )
    actual_sha = _run("git", "rev-parse", "HEAD")
    workflow_sha = os.environ.get("GITHUB_SHA")
    if actual_sha != expected_sha or workflow_sha != expected_sha:
        raise PreflightError(
            f"Source mismatch: expected {expected_sha}, checkout {actual_sha}, "
            f"workflow event {workflow_sha!r}."
        )

    remote_main = _run("git", "ls-remote", "origin", "refs/heads/main").split()
    if (
        len(remote_main) != 2
        or remote_main[1] != "refs/heads/main"
        or remote_main[0] != expected_sha
    ):
        observed = remote_main[0] if remote_main else "unavailable"
        raise PreflightError(
            f"Protected main moved or could not be verified: expected {expected_sha}, "
            f"remote main {observed}."
        )

    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    actual_version = project.get("project", {}).get("version")
    if actual_version != version:
        raise PreflightError(
            f"pyproject.toml declares {actual_version!r}, not requested {version!r}."
        )

    lines = Path("CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    heading = f"## [{version}] - "
    starts = [index for index, line in enumerate(lines) if line.startswith(heading)]
    if len(starts) != 1:
        raise PreflightError(
            f"Expected exactly one dated CHANGELOG.md section beginning {heading!r}."
        )
    start = starts[0]
    end = next(
        (
            index
            for index in range(start + 1, len(lines))
            if lines[index].startswith("## ")
        ),
        len(lines),
    )
    notes = "\n".join(lines[start + 1 : end]).strip()
    if not notes or not any(
        line.lstrip().startswith(("-", "*")) for line in notes.splitlines()
    ):
        raise PreflightError(
            "The release changelog section must contain non-empty release notes."
        )

    tag = f"v{version}"
    remote = _run(
        "git",
        "ls-remote",
        "--tags",
        "origin",
        f"refs/tags/{tag}",
        f"refs/tags/{tag}^{{}}",
    )
    if remote:
        raise PreflightError(
            f"Remote tag {tag} already exists; refusing to overwrite or reuse it automatically."
        )

    print(f"Source SHA: {expected_sha}")
    print(f"Remote main: {expected_sha}")
    print(f"Version: {version}")
    print(f"Changelog: {len(notes.splitlines())} non-empty release-note lines")
    print(f"Remote tag: {tag} is absent")


def main() -> int:
    version = os.environ.get("RELEASE_VERSION", "")
    expected_sha = os.environ.get("EXPECTED_SHA", "")
    try:
        validate_release_inputs(version, expected_sha)
        _run("uv", "lock", "--check")
        print(_run(sys.executable, "scripts/release_preflight.py", version))
    except (OSError, KeyError, PreflightError, tomllib.TOMLDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print("RELEASE_PREFLIGHT=ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
