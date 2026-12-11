"""Normalized metadata and validation for endpoint lifecycle declarations."""

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .exceptions import VersioningError


@dataclass(frozen=True, slots=True)
class EndpointLifecycle:
    """Deprecation, Sunset, and maintainer-authored migration metadata."""

    deprecated_at: datetime | None
    sunset: datetime | None
    replacement_version: int | None = None
    migration_url: str | None = None
    migration_summary: str | None = None


def _parse_date(value: str | None, field_name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise VersioningError(
            f"Endpoint lifecycle {field_name} must be an ISO 8601 string."
        )

    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (OverflowError, ValueError) as exc:
        raise VersioningError(
            f"Endpoint lifecycle {field_name} must be a valid ISO 8601 date."
        ) from exc


def _parse_migration_url(value: str | None) -> str | None:
    if value is None:
        return None
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or any(ord(character) < 32 or character.isspace() for character in value)
        or "\\" in value
    ):
        raise VersioningError(
            "Endpoint lifecycle migration_url must be an HTTPS URL or safe "
            "relative reference."
        )

    if value.startswith("//"):
        raise VersioningError(
            "Endpoint lifecycle migration_url must be a safe relative reference."
        )
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise VersioningError(
            "Endpoint lifecycle migration_url must be a valid HTTPS URL or "
            "safe relative reference."
        ) from exc
    if parsed.scheme or parsed.netloc:
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise VersioningError(
                "Endpoint lifecycle migration_url must use HTTPS without "
                "embedded credentials."
            )
        try:
            parsed.port
        except ValueError as exc:
            raise VersioningError(
                "Endpoint lifecycle migration_url must contain a valid port."
            ) from exc
    elif value.startswith("//") or any(
        segment == ".." for segment in parsed.path.split("/")
    ):
        raise VersioningError(
            "Endpoint lifecycle migration_url must be a safe relative reference."
        )
    return value


def parse_endpoint_lifecycle(
    deprecated_at: str | None,
    sunset: str | None,
    *,
    route_version: int | None = None,
    replacement_version: int | None = None,
    migration_url: str | None = None,
    migration_summary: str | None = None,
) -> EndpointLifecycle:
    """Parse lifecycle dates and optional, descriptive migration metadata."""
    if deprecated_at is None and sunset is None:
        raise VersioningError(
            "An endpoint lifecycle declaration requires deprecated_at or sunset."
        )

    deprecated_date = _parse_date(deprecated_at, "deprecated_at")
    sunset_date = _parse_date(sunset, "sunset")
    if (
        deprecated_date is not None
        and sunset_date is not None
        and sunset_date < deprecated_date
    ):
        raise VersioningError(
            "Endpoint lifecycle sunset must not be earlier than deprecated_at."
        )

    if replacement_version is not None:
        if isinstance(replacement_version, bool) or not isinstance(
            replacement_version, int
        ):
            raise VersioningError(
                "Endpoint lifecycle replacement_version must be an integer."
            )
        if route_version is not None and replacement_version <= route_version:
            raise VersioningError(
                "Endpoint lifecycle replacement_version must be greater "
                "than its deprecated version."
            )

    normalized_url = _parse_migration_url(migration_url)
    if migration_summary is not None:
        if (
            not isinstance(migration_summary, str)
            or not migration_summary.strip()
            or len(migration_summary.strip()) > 500
            or any(
                ord(character) < 32 and character not in "\t"
                for character in migration_summary
            )
        ):
            raise VersioningError(
                "Endpoint lifecycle migration_summary must be a non-empty "
                "string of at most 500 characters."
            )
        migration_summary = migration_summary.strip()

    return EndpointLifecycle(
        deprecated_at=deprecated_date,
        sunset=sunset_date,
        replacement_version=replacement_version,
        migration_url=normalized_url,
        migration_summary=migration_summary,
    )
