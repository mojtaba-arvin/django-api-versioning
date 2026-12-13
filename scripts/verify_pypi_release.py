#!/usr/bin/env python3
"""Verify a published PyPI release against its immutable release manifest."""

from __future__ import annotations

import argparse
import email
import hashlib
import json
import os
import re
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class VerificationError(RuntimeError):
    """The published release does not match its recorded evidence."""


_MAX_ARTIFACT_BYTES = 25 * 1024 * 1024


def _normalized_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _require_manifest_text(manifest: dict, key: str) -> str:
    value = manifest.get(key)
    if not isinstance(value, str) or not value:
        raise VerificationError(f"Manifest is missing {key}.")
    return value


def _validate_artifacts(artifacts: object) -> None:
    if not isinstance(artifacts, list) or len(artifacts) != 2:
        raise VerificationError("Manifest must record exactly one wheel and one sdist.")
    kinds = set()
    filenames = set()
    for artifact in artifacts:
        if not isinstance(artifact, dict):
            raise VerificationError("Artifact records must be objects.")
        kind = artifact.get("kind")
        filename = artifact.get("filename")
        digest = artifact.get("sha256")
        if kind not in {"wheel", "sdist"} or kind in kinds:
            raise VerificationError(
                "Manifest must contain one unique wheel and one unique sdist."
            )
        if (
            not isinstance(filename, str)
            or not filename
            or filename in filenames
            or Path(filename).name != filename
        ):
            raise VerificationError(
                "Artifact filenames must be safe, non-empty, and unique."
            )
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise VerificationError(f"Artifact {filename} has an invalid SHA-256.")
        if kind == "wheel" and not filename.endswith(".whl"):
            raise VerificationError("Wheel artifact filename must end in .whl.")
        if kind == "sdist" and not filename.endswith(".tar.gz"):
            raise VerificationError("Source distribution filename must end in .tar.gz.")
        kinds.add(kind)
        filenames.add(filename)
    if kinds != {"wheel", "sdist"}:
        raise VerificationError("Manifest must contain one wheel and one sdist.")


def _validate_smoke_record(smoke: object) -> None:
    if not isinstance(smoke, dict) or not isinstance(smoke.get("django_version"), str):
        raise VerificationError("Manifest is missing the clean-install Django version.")
    if smoke.get("drf_absent") is not True:
        raise VerificationError(
            "Manifest must require DRF to remain absent in the smoke environment."
        )


def _validate_release_record(release: object, tag: str) -> None:
    if not isinstance(release, dict) or not isinstance(release.get("id"), int):
        raise VerificationError("Manifest is missing the GitHub Release identity.")
    if not isinstance(release.get("published_at"), str) or not release["published_at"]:
        raise VerificationError(
            "Manifest is missing the GitHub Release publication timestamp."
        )
    if "name" in release:
        name = release["name"]
        legacy_exception = release.get("legacy_title_exception", False)
        if not isinstance(name, str) or not name.strip():
            raise VerificationError("GitHub Release name must be a non-empty string.")
        if type(legacy_exception) is not bool:
            raise VerificationError("legacy_title_exception must be a boolean.")
        if name != tag and legacy_exception is not True:
            raise VerificationError(
                "GitHub Release title must match its tag unless a legacy exception is recorded."
            )
        if name == tag and legacy_exception is True:
            raise VerificationError(
                "A legacy title exception is only valid when the historical title differs from its tag."
            )
    elif "legacy_title_exception" in release:
        raise VerificationError(
            "legacy_title_exception requires an explicit GitHub Release name."
        )
    if "immutable" in release and type(release["immutable"]) is not bool:
        raise VerificationError("GitHub Release immutable flag must be a boolean.")


def _validate_workflow_record(run: object) -> None:
    if not isinstance(run, dict) or not isinstance(run.get("id"), int):
        raise VerificationError(
            "Manifest is missing the publication workflow run identity."
        )
    if not isinstance(run.get("workflow_id"), int) or run.get("event") != "push":
        raise VerificationError(
            "Manifest is missing the publication workflow identity."
        )
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise VerificationError(
            "Manifest must record a successful completed publication run."
        )
    if not isinstance(run.get("head_branch"), str) or not isinstance(
        run.get("head_sha"), str
    ):
        raise VerificationError(
            "Manifest is missing the publication workflow source identity."
        )


def validate_manifest(manifest: object) -> dict:
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("schema_version")) is not int
        or manifest["schema_version"] != 1
    ):
        raise VerificationError("Unsupported or malformed release manifest.")
    for key in (
        "package",
        "version",
        "repository",
        "tag",
        "source_commit",
        "tag_object_sha",
    ):
        _require_manifest_text(manifest, key)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", manifest["package"]):
        raise VerificationError("Manifest package name contains unsafe characters.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+!-]*", manifest["version"]):
        raise VerificationError("Manifest version contains unsafe characters.")
    if not re.fullmatch(r"[0-9a-f]{40}", manifest["source_commit"]):
        raise VerificationError(
            "Manifest source_commit must be a full lowercase Git SHA."
        )
    if not re.fullmatch(r"[0-9a-f]{40}", manifest["tag_object_sha"]):
        raise VerificationError(
            "Manifest tag_object_sha must be a full lowercase Git SHA."
        )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", manifest["repository"]):
        raise VerificationError("Manifest repository must be owner/name.")
    _validate_artifacts(manifest.get("artifacts"))
    _validate_smoke_record(manifest.get("smoke"))
    _validate_release_record(manifest.get("github_release"), manifest["tag"])
    _validate_workflow_record(manifest.get("publish_workflow_run"))
    return manifest


def _validate_download_url(value: object) -> str:
    if not isinstance(value, str):
        raise VerificationError("PyPI artifact URL is missing.")
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "files.pythonhosted.org":
        raise VerificationError(f"Refusing unexpected PyPI artifact host: {value!r}.")
    return value


def validate_pypi_payload(manifest: dict, payload: object) -> dict[str, str]:
    if not isinstance(payload, dict):
        raise VerificationError("PyPI returned a malformed JSON document.")
    info = payload.get("info")
    if not isinstance(info, dict) or info.get("version") != manifest["version"]:
        raise VerificationError(
            "PyPI version metadata does not match the release manifest."
        )
    if _normalized_name(str(info.get("name", ""))) != _normalized_name(
        manifest["package"]
    ):
        raise VerificationError(
            "PyPI project name does not match the release manifest."
        )
    urls = payload.get("urls")
    if not isinstance(urls, list):
        raise VerificationError("PyPI response is missing its distribution file list.")
    expected = {item["filename"]: item for item in manifest["artifacts"]}
    if len(urls) != len(expected):
        raise VerificationError(
            "PyPI distribution file count differs from the release manifest."
        )
    found = {}
    for item in urls:
        if not isinstance(item, dict):
            raise VerificationError("PyPI returned a malformed distribution record.")
        filename = item.get("filename")
        if filename not in expected or filename in found:
            raise VerificationError(
                f"Unexpected or duplicate PyPI distribution: {filename!r}."
            )
        artifact = expected[filename]
        expected_type = "bdist_wheel" if artifact["kind"] == "wheel" else "sdist"
        if item.get("packagetype") != expected_type:
            raise VerificationError(f"PyPI package type mismatch for {filename}.")
        digests = item.get("digests")
        if not isinstance(digests, dict):
            raise VerificationError(f"PyPI digest metadata is missing for {filename}.")
        digest = digests.get("sha256")
        if digest != artifact["sha256"]:
            raise VerificationError(f"PyPI metadata SHA-256 mismatch for {filename}.")
        found[filename] = _validate_download_url(item.get("url"))
    if set(found) != set(expected):
        raise VerificationError("PyPI is missing one or more expected release files.")
    return found


def validate_github_release(manifest: dict, release: object) -> None:
    expected = manifest["github_release"]
    if not isinstance(release, dict):
        raise VerificationError("GitHub Release API returned a malformed response.")
    if (
        release.get("id") != expected["id"]
        or release.get("tag_name") != manifest["tag"]
    ):
        raise VerificationError("GitHub Release identity does not match the manifest.")
    if "name" in expected and release.get("name") != expected["name"]:
        raise VerificationError("GitHub Release title does not match the manifest.")
    if "immutable" in expected and release.get("immutable") != expected["immutable"]:
        raise VerificationError(
            "GitHub Release immutable state does not match the manifest."
        )
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise VerificationError("GitHub Release is still a draft or prerelease.")
    if release.get("published_at") != expected.get("published_at"):
        raise VerificationError(
            "GitHub Release publication timestamp does not match the manifest."
        )


def validate_tag(manifest: dict, ref: object, tag_object: object) -> None:
    if not isinstance(ref, dict) or not isinstance(ref.get("object"), dict):
        raise VerificationError("Git tag reference is malformed.")
    if ref["object"].get("type") != "tag":
        raise VerificationError("Release tag must be annotated, not lightweight.")
    if ref["object"].get("sha") != manifest["tag_object_sha"]:
        raise VerificationError("Annotated tag object SHA does not match the manifest.")
    if not isinstance(tag_object, dict) or tag_object.get("tag") != manifest["tag"]:
        raise VerificationError(
            "Annotated tag object name does not match the manifest."
        )
    target = tag_object.get("object")
    if not isinstance(target, dict) or target.get("type") != "commit":
        raise VerificationError(
            "Annotated release tag does not point directly to a commit."
        )
    if target.get("sha") != manifest["source_commit"]:
        raise VerificationError(
            "Release tag target commit does not match the manifest."
        )


def validate_workflow_run(manifest: dict, run: object) -> None:
    expected = manifest["publish_workflow_run"]
    if not isinstance(run, dict):
        raise VerificationError(
            "Publication workflow run API returned a malformed response."
        )
    checks = {
        "id": expected["id"],
        "workflow_id": expected.get("workflow_id"),
        "event": expected.get("event"),
        "status": "completed",
        "conclusion": "success",
        "head_branch": manifest["tag"],
        "head_sha": manifest["source_commit"],
    }
    for key, value in checks.items():
        if value is not None and run.get(key) != value:
            raise VerificationError(
                f"Publication workflow run {key} does not match the manifest."
            )


def validate_distribution_metadata(
    path: Path, kind: str, package: str, version: str
) -> None:
    try:
        if kind == "wheel":
            with zipfile.ZipFile(path) as archive:
                names = [
                    name
                    for name in archive.namelist()
                    if name.endswith(".dist-info/METADATA")
                ]
                if len(names) != 1:
                    raise VerificationError(
                        "Wheel must contain exactly one dist-info/METADATA file."
                    )
                metadata_bytes = archive.read(names[0])
        elif kind == "sdist":
            with tarfile.open(path, mode="r:gz") as archive:
                members = [
                    member
                    for member in archive.getmembers()
                    if (
                        member.isfile()
                        and not PurePosixPath(member.name).is_absolute()
                        and len(PurePosixPath(member.name).parts) == 2
                        and PurePosixPath(member.name).parts[0] not in {".", ".."}
                        and PurePosixPath(member.name).parts[1] == "PKG-INFO"
                    )
                ]
                if len(members) != 1:
                    raise VerificationError(
                        "Sdist must contain exactly one root-level PKG-INFO file."
                    )
                stream = archive.extractfile(members[0])
                if stream is None:
                    raise VerificationError("Could not read PKG-INFO from the sdist.")
                metadata_bytes = stream.read()
        else:
            raise VerificationError(f"Unsupported distribution kind: {kind!r}.")
    except (OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
        raise VerificationError(f"Could not inspect {kind} metadata: {exc}") from exc

    metadata = email.message_from_bytes(metadata_bytes)
    if _normalized_name(metadata.get("Name", "")) != _normalized_name(package):
        raise VerificationError(
            f"{kind} metadata package name does not match the manifest."
        )
    if metadata.get("Version") != version:
        raise VerificationError(f"{kind} metadata version does not match the manifest.")


def _fetch_json(url: str, token: str | None = None) -> dict:
    headers = {
        "Accept": "application/json",
        "User-Agent": "django-api-versioning-post-publication-verifier",
    }
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise VerificationError(f"JSON response is unexpectedly large: {url}")
        payload = json.loads(raw.decode("utf-8"))
    except (
        OSError,
        URLError,
        TimeoutError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise VerificationError(f"Could not retrieve {url}: {exc}") from exc
    if not isinstance(payload, dict):
        raise VerificationError(f"Expected a JSON object from {url}.")
    return payload


def _download_artifact(url: str, destination: Path, expected_sha256: str) -> None:
    request = Request(
        _validate_download_url(url),
        headers={"User-Agent": "django-api-versioning-post-publication-verifier"},
    )
    try:
        with urlopen(request, timeout=60) as response:
            content = response.read(_MAX_ARTIFACT_BYTES + 1)
    except (OSError, URLError, TimeoutError) as exc:
        raise VerificationError(
            f"Could not download published artifact: {exc}"
        ) from exc
    if len(content) > _MAX_ARTIFACT_BYTES:
        raise VerificationError("Published artifact exceeds the configured size limit.")
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected_sha256:
        raise VerificationError(
            f"Downloaded artifact SHA-256 mismatch: expected {expected_sha256}, got {actual}."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)


def verify_release(manifest_path: Path, output_dir: Path) -> dict[str, str]:
    try:
        raw_manifest = manifest_path.read_text(encoding="utf-8")
        manifest = validate_manifest(json.loads(raw_manifest))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(
            f"Could not read release manifest {manifest_path}: {exc}"
        ) from exc

    repository = manifest["repository"]
    package = manifest["package"]
    version = manifest["version"]
    tag = manifest["tag"]
    token = os.environ.get("GITHUB_TOKEN")
    api = f"https://api.github.com/repos/{repository}"

    pypi = _fetch_json(f"https://pypi.org/pypi/{package}/{version}/json")
    urls = validate_pypi_payload(manifest, pypi)
    release = _fetch_json(f"{api}/releases/tags/{tag}", token)
    validate_github_release(manifest, release)
    tag_ref = _fetch_json(f"{api}/git/ref/tags/{tag}", token)
    tag_object = _fetch_json(f"{api}/git/tags/{manifest['tag_object_sha']}", token)
    validate_tag(manifest, tag_ref, tag_object)
    workflow_run = _fetch_json(
        f"{api}/actions/runs/{manifest['publish_workflow_run']['id']}", token
    )
    validate_workflow_run(manifest, workflow_run)

    output_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "version": version,
        "tag": tag,
        "source_commit": manifest["source_commit"],
        "django_version": manifest["smoke"]["django_version"],
    }
    for artifact in manifest["artifacts"]:
        destination = output_dir / artifact["filename"]
        _download_artifact(urls[artifact["filename"]], destination, artifact["sha256"])
        validate_distribution_metadata(destination, artifact["kind"], package, version)
        result[f"{artifact['kind']}_path"] = str(destination.resolve())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args()
    try:
        result = verify_release(args.manifest, args.output_dir)
    except VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as stream:
            for key in (
                "wheel_path",
                "sdist_path",
                "source_commit",
                "django_version",
                "tag",
            ):
                stream.write(f"{key}={result[key]}\n")
    print(
        f"PASS PyPI {result['version']}: GitHub Release, annotated tag, publication run, "
        "file metadata, downloaded SHA-256 values, wheel, and sdist verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
