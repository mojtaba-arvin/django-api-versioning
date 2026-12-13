"""Offline tests for post-publication PyPI and GitHub release verification."""

import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.verify_pypi_release import (
    VerificationError,
    validate_distribution_metadata,
    validate_github_release,
    validate_manifest,
    validate_pypi_payload,
    validate_tag,
    validate_workflow_run,
)


def sample_manifest():
    return {
        "schema_version": 1,
        "package": "django-api-versioning",
        "version": "1.5.0",
        "repository": "mojtaba-arvin/django-api-versioning",
        "tag": "v1.5.0",
        "tag_object_sha": "d" * 40,
        "source_commit": "c" * 40,
        "github_release": {
            "id": 123,
            "published_at": "2026-12-06T12:41:11Z",
            "draft": False,
            "prerelease": False,
        },
        "publish_workflow_run": {
            "id": 456,
            "workflow_id": 789,
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "v1.5.0",
            "head_sha": "c" * 40,
        },
        "smoke": {"django_version": "6.1.4", "drf_absent": True},
        "artifacts": [
            {
                "kind": "wheel",
                "filename": "django_api_versioning-1.5.0-py3-none-any.whl",
                "sha256": "a" * 64,
            },
            {
                "kind": "sdist",
                "filename": "django_api_versioning-1.5.0.tar.gz",
                "sha256": "b" * 64,
            },
        ],
    }


def sample_pypi_payload(manifest=None):
    manifest = manifest or sample_manifest()
    return {
        "info": {"name": manifest["package"], "version": manifest["version"]},
        "urls": [
            {
                "filename": item["filename"],
                "packagetype": "bdist_wheel" if item["kind"] == "wheel" else "sdist",
                "digests": {"sha256": item["sha256"]},
                "url": (
                    f"https://files.pythonhosted.org/packages/example/{item['filename']}"
                ),
            }
            for item in manifest["artifacts"]
        ],
    }


class PyPIMetadataTests(unittest.TestCase):
    def test_well_formed_manifest_is_accepted(self):
        self.assertEqual(validate_manifest(sample_manifest())["version"], "1.5.0")

    def test_manifest_rejects_unsafe_artifact_path_and_missing_drf_boundary(self):
        manifest = sample_manifest()
        manifest["artifacts"][0]["filename"] = "../outside.whl"
        with self.assertRaisesRegex(VerificationError, "safe, non-empty, and unique"):
            validate_manifest(manifest)
        manifest = sample_manifest()
        manifest["smoke"]["drf_absent"] = False
        with self.assertRaisesRegex(VerificationError, "DRF to remain absent"):
            validate_manifest(manifest)

    def test_legacy_release_title_mismatch_requires_explicit_exception(self):
        manifest = sample_manifest()
        manifest["github_release"]["name"] = "django-api-versioning 1.5.0"
        with self.assertRaisesRegex(VerificationError, "must match its tag"):
            validate_manifest(manifest)
        manifest["github_release"]["legacy_title_exception"] = True
        self.assertEqual(
            validate_manifest(manifest)["github_release"]["name"],
            "django-api-versioning 1.5.0",
        )
        manifest["github_release"]["name"] = "v1.5.0"
        with self.assertRaisesRegex(VerificationError, "only valid when"):
            validate_manifest(manifest)

    def test_exact_pypi_version_files_and_digests_are_accepted(self):
        manifest = sample_manifest()
        urls = validate_pypi_payload(manifest, sample_pypi_payload(manifest))
        self.assertEqual(
            set(urls), {item["filename"] for item in manifest["artifacts"]}
        )

    def test_wrong_pypi_version_is_rejected(self):
        payload = sample_pypi_payload()
        payload["info"]["version"] = "1.4.2"
        with self.assertRaisesRegex(VerificationError, "version metadata"):
            validate_pypi_payload(sample_manifest(), payload)

    def test_missing_or_extra_distribution_is_rejected(self):
        payload = sample_pypi_payload()
        payload["urls"].pop()
        with self.assertRaisesRegex(VerificationError, "file count"):
            validate_pypi_payload(sample_manifest(), payload)
        payload = sample_pypi_payload()
        payload["urls"].append(dict(payload["urls"][0]))
        with self.assertRaisesRegex(VerificationError, "file count"):
            validate_pypi_payload(sample_manifest(), payload)

    def test_digest_mismatch_is_rejected(self):
        payload = sample_pypi_payload()
        payload["urls"][0]["digests"]["sha256"] = "f" * 64
        with self.assertRaisesRegex(VerificationError, "SHA-256 mismatch"):
            validate_pypi_payload(sample_manifest(), payload)

    def test_untrusted_download_host_is_rejected(self):
        payload = sample_pypi_payload()
        payload["urls"][0]["url"] = "https://example.com/package.whl"
        with self.assertRaisesRegex(VerificationError, "unexpected PyPI artifact host"):
            validate_pypi_payload(sample_manifest(), payload)


class GitHubReleaseEvidenceTests(unittest.TestCase):
    def test_published_release_metadata_is_accepted(self):
        manifest = sample_manifest()
        release = {
            "id": 123,
            "tag_name": "v1.5.0",
            "draft": False,
            "prerelease": False,
            "published_at": "2026-12-06T12:41:11Z",
        }
        validate_github_release(manifest, release)

    def test_draft_release_is_rejected(self):
        manifest = sample_manifest()
        release = {
            "id": 123,
            "tag_name": "v1.5.0",
            "draft": True,
            "prerelease": False,
            "published_at": "2026-12-06T12:41:11Z",
        }
        with self.assertRaisesRegex(VerificationError, "draft or prerelease"):
            validate_github_release(manifest, release)

    def test_recorded_release_title_must_match_github(self):
        manifest = sample_manifest()
        manifest["github_release"]["name"] = "v1.5.0"
        release = {
            "id": 123,
            "tag_name": "v1.5.0",
            "name": "v1.5.0",
            "draft": False,
            "prerelease": False,
            "published_at": "2026-12-06T12:41:11Z",
        }
        validate_github_release(manifest, release)
        release["name"] = "django-api-versioning 1.5.0"
        with self.assertRaisesRegex(VerificationError, "title does not match"):
            validate_github_release(manifest, release)

    def test_recorded_release_immutability_must_match_github(self):
        manifest = sample_manifest()
        manifest["github_release"]["immutable"] = True
        release = {
            "id": 123,
            "tag_name": "v1.5.0",
            "draft": False,
            "prerelease": False,
            "published_at": "2026-12-06T12:41:11Z",
            "immutable": False,
        }
        with self.assertRaisesRegex(
            VerificationError, "immutable state does not match"
        ):
            validate_github_release(manifest, release)

    def test_annotated_tag_must_point_to_the_recorded_commit(self):
        manifest = sample_manifest()
        ref = {"object": {"type": "tag", "sha": "d" * 40}}
        tag = {"tag": "v1.5.0", "object": {"type": "commit", "sha": "c" * 40}}
        validate_tag(manifest, ref, tag)
        with self.assertRaisesRegex(VerificationError, "lightweight"):
            validate_tag(manifest, {"object": {"type": "commit", "sha": "c" * 40}}, tag)
        wrong_tag = {"tag": "v1.5.0", "object": {"type": "commit", "sha": "e" * 40}}
        with self.assertRaisesRegex(VerificationError, "target commit"):
            validate_tag(manifest, ref, wrong_tag)

    def test_publication_run_must_match_tag_and_commit(self):
        manifest = sample_manifest()
        run = {
            "id": 456,
            "workflow_id": 789,
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "head_branch": "v1.5.0",
            "head_sha": "c" * 40,
        }
        validate_workflow_run(manifest, run)
        run["head_sha"] = "e" * 40
        with self.assertRaisesRegex(VerificationError, "head_sha"):
            validate_workflow_run(manifest, run)


class DistributionMetadataTests(unittest.TestCase):
    def test_wheel_metadata_matches_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "package.whl"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(
                    "django_api_versioning-1.5.0.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: django-api-versioning\nVersion: 1.5.0\n",
                )
            validate_distribution_metadata(
                path, "wheel", "django-api-versioning", "1.5.0"
            )

    def test_sdist_metadata_matches_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "package.tar.gz"
            metadata = (
                b"Metadata-Version: 2.1\nName: django-api-versioning\nVersion: 1.5.0\n"
            )
            with tarfile.open(path, "w:gz") as archive:
                info = tarfile.TarInfo("django_api_versioning-1.5.0/PKG-INFO")
                info.size = len(metadata)
                archive.addfile(info, io.BytesIO(metadata))
                nested_info = tarfile.TarInfo(
                    "django_api_versioning-1.5.0/docs/PKG-INFO"
                )
                nested_info.size = len(metadata)
                archive.addfile(nested_info, io.BytesIO(metadata))
            validate_distribution_metadata(
                path, "sdist", "django-api-versioning", "1.5.0"
            )

    def test_sdist_requires_one_root_level_pkg_info(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "package.tar.gz"
            metadata = (
                b"Metadata-Version: 2.1\\n"
                b"Name: django-api-versioning\\n"
                b"Version: 1.5.0\\n"
            )
            with tarfile.open(path, "w:gz") as archive:
                nested_info = tarfile.TarInfo(
                    "django_api_versioning-1.5.0/docs/PKG-INFO"
                )
                nested_info.size = len(metadata)
                archive.addfile(nested_info, io.BytesIO(metadata))
            with self.assertRaisesRegex(
                VerificationError, "exactly one root-level PKG-INFO"
            ):
                validate_distribution_metadata(
                    path, "sdist", "django-api-versioning", "1.5.0"
                )

    def test_wrong_distribution_version_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "package.whl"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(
                    "django_api_versioning-1.5.0.dist-info/METADATA",
                    "Metadata-Version: 2.1\nName: django-api-versioning\nVersion: 1.4.2\n",
                )
            with self.assertRaisesRegex(VerificationError, "version"):
                validate_distribution_metadata(
                    path, "wheel", "django-api-versioning", "1.5.0"
                )


if __name__ == "__main__":
    unittest.main()
