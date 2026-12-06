#!/usr/bin/env python3
"""Fail-closed preflight for duplicate or stale PyPI release versions."""

from __future__ import annotations

import json
import re
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen


class ReleasePreflightError(RuntimeError):
    """The candidate version is not safe to publish."""


def _version_key(value: str) -> tuple[int, int, int]:
    pattern = (
        r"(?:0|[1-9][0-9]*)\."
        r"(?:0|[1-9][0-9]*)\."
        r"(?:0|[1-9][0-9]*)"
    )
    if not re.fullmatch(pattern, value):
        raise ReleasePreflightError(
            f"Expected a stable X.Y.Z release version, got {value!r}."
        )
    parts = tuple(int(part) for part in value.split("."))
    return parts[0], parts[1], parts[2]


def validate_release_candidate(
    candidate: str, latest: str, releases: dict[str, object]
) -> str:
    """Require a new stable version strictly newer than the latest PyPI version."""
    candidate_key = _version_key(candidate)
    latest_key = _version_key(latest)

    if candidate_key == latest_key:
        raise ReleasePreflightError(
            f"Version {candidate} is already the latest published PyPI version; "
            "refusing to publish it again. Bump pyproject.toml and uv.lock first."
        )
    if candidate in releases:
        raise ReleasePreflightError(
            f"Version {candidate} already has a PyPI release record; "
            "refusing to offer a duplicate publication."
        )
    if candidate_key < latest_key:
        raise ReleasePreflightError(
            f"Version {candidate} is older than the latest PyPI version {latest}; "
            "refusing a downgrade."
        )
    return f"PyPI latest: {latest}; candidate {candidate} is newer and unpublished."


def fetch_pypi_state() -> tuple[str, dict[str, object]]:
    request = Request(
        "https://pypi.org/pypi/django-api-versioning/json",
        headers={
            "Accept": "application/json",
            "User-Agent": "django-api-versioning-release-preflight",
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ReleasePreflightError(
            f"Could not verify the current PyPI release state ({exc}); "
            "failing closed without a release prompt."
        ) from exc

    info = payload.get("info")
    releases = payload.get("releases")
    if not isinstance(info, dict) or not isinstance(info.get("version"), str):
        raise ReleasePreflightError("PyPI response is missing info.version.")
    if not isinstance(releases, dict):
        raise ReleasePreflightError("PyPI response is missing its releases map.")
    return info["version"], releases


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: release_preflight.py <candidate-version>", file=sys.stderr)
        return 2
    try:
        latest, releases = fetch_pypi_state()
        print(validate_release_candidate(sys.argv[1], latest, releases))
    except ReleasePreflightError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
