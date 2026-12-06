"""Regression tests for the fail-closed PyPI release-version guard."""

import unittest

from scripts.release_preflight import (
    ReleasePreflightError,
    validate_release_candidate,
)


class ValidateReleaseCandidateTests(unittest.TestCase):
    def test_newer_unpublished_version_is_allowed(self):
        message = validate_release_candidate(
            "1.5.0", "1.4.2", {"1.4.2": [object()]}
        )
        self.assertIn("candidate 1.5.0 is newer and unpublished", message)

    def test_same_as_latest_is_rejected(self):
        with self.assertRaisesRegex(ReleasePreflightError, "already the latest"):
            validate_release_candidate(
                "1.4.2", "1.4.2", {"1.4.2": [object()]}
            )

    def test_any_existing_release_record_is_rejected(self):
        message = "already has a PyPI release record"
        with self.assertRaisesRegex(ReleasePreflightError, message):
            validate_release_candidate("1.4.2", "1.5.0", {"1.4.2": []})

    def test_older_version_is_rejected(self):
        with self.assertRaisesRegex(ReleasePreflightError, "older than the latest"):
            validate_release_candidate(
                "1.4.1", "1.4.2", {"1.4.2": [object()]}
            )

    def test_non_semver_candidate_is_rejected(self):
        with self.assertRaisesRegex(ReleasePreflightError, "stable X.Y.Z"):
            validate_release_candidate("1.5.0rc1", "1.4.2", {})

    def test_non_semver_latest_version_fails_closed(self):
        with self.assertRaisesRegex(ReleasePreflightError, "stable X.Y.Z"):
            validate_release_candidate("1.5.0", "1.5.0rc1", {})


if __name__ == "__main__":
    unittest.main()
