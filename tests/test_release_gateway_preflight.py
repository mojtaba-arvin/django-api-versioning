from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from scripts import release_gateway_preflight as preflight


class ReleaseGatewayPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(
            os.environ,
            {
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_SHA": "a" * 40,
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.files = {
            "pyproject.toml": (
                '[project]\nname = "django-api-versioning"\nversion = "1.6.0"\n'
            ),
            "CHANGELOG.md": (
                "# Changelog\n\n"
                "## [1.6.0] - 2026-12-11\n\n"
                "### Added\n- Gateway-driven release preflight.\n\n"
                "## [1.5.0] - 2026-12-01\n"
            ),
        }
        self.read_text = patch(
            "scripts.release_gateway_preflight.Path.read_text",
            autospec=True,
            side_effect=lambda path, **kwargs: self.files[path.name],
        )
        self.read_text.start()
        self.addCleanup(self.read_text.stop)

    def test_accepts_exact_main_commit_and_unpublished_tag(self) -> None:
        with patch.object(
            preflight,
            "_run",
            side_effect=[
                "a" * 40,
                f'{"a" * 40}\trefs/heads/main',
                "",
            ],
        ):
            preflight.validate_release_inputs("1.6.0", "a" * 40)

    def test_rejects_non_stable_version(self) -> None:
        with self.assertRaises(preflight.PreflightError):
            preflight.validate_release_inputs("1.6.0rc1", "a" * 40)

    def test_rejects_non_full_sha(self) -> None:
        with self.assertRaises(preflight.PreflightError):
            preflight.validate_release_inputs("1.6.0", "abc123")

    def test_rejects_remote_main_moving_after_dispatch(self) -> None:
        with patch.object(
            preflight,
            "_run",
            side_effect=["a" * 40, "b" * 40],
        ):
            with self.assertRaisesRegex(preflight.PreflightError, "main moved"):
                preflight.validate_release_inputs("1.6.0", "a" * 40)

    def test_rejects_checkout_sha_mismatch(self) -> None:
        with patch.object(preflight, "_run", return_value="b" * 40):
            with self.assertRaisesRegex(preflight.PreflightError, "Source mismatch"):
                preflight.validate_release_inputs("1.6.0", "a" * 40)

    def test_rejects_existing_remote_tag(self) -> None:
        with patch.object(
            preflight,
            "_run",
            side_effect=[
                "a" * 40,
                f'{"a" * 40}\trefs/heads/main',
                "tag-object refs/tags/v1.6.0",
            ],
        ):
            with self.assertRaisesRegex(preflight.PreflightError, "already exists"):
                preflight.validate_release_inputs("1.6.0", "a" * 40)

    def test_rejects_missing_changelog_section(self) -> None:
        self.files["CHANGELOG.md"] = "# Changelog\n"
        with patch.object(
            preflight,
            "_run",
            side_effect=[
                "a" * 40,
                f'{"a" * 40}\trefs/heads/main',
            ],
        ):
            with self.assertRaisesRegex(preflight.PreflightError, "CHANGELOG"):
                preflight.validate_release_inputs("1.6.0", "a" * 40)


if __name__ == "__main__":
    unittest.main()
