"""Deterministic, protocol-neutral projection of the API versioning registry."""

from datetime import datetime, timezone
from typing import Any

from .registry import UrlRegistry
from .registry import registry as default_registry
from .settings import api_settings


def _format_datetime(value: datetime | None) -> str | None:
    """Serialize a normalized lifecycle instant as a stable UTC ISO 8601 value."""
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _version_sort_key(version: int | None) -> tuple[bool, int]:
    return (version is None, -1 if version is None else version)


def build_api_contract_manifest(
    registry: UrlRegistry | None = None,
) -> dict[str, Any]:
    """Build manifest format v1 from one committed immutable registry snapshot.

    The manifest intentionally contains only route identity/version/state and
    explicitly registered lifecycle metadata. It does not expose callbacks,
    Python names, source locations, router-owner identity, or runtime semantics.
    """
    selected_registry = default_registry if registry is None else registry
    if not isinstance(selected_registry, UrlRegistry):
        raise TypeError("registry must be a UrlRegistry instance or None.")

    snapshot = selected_registry.current_snapshot

    routes = []
    for state, records in (
        ("active", snapshot.active_routes),
        ("removed", snapshot.removed_routes),
    ):
        for record in records:
            routes.append(
                {
                    "logical_endpoint": record.logical_endpoint,
                    "route": record.route,
                    "route_kind": "regex" if record.is_regex else "path",
                    "version": record.route_version,
                    "source_version": record.source_version,
                    "state": state,
                }
            )

    routes.sort(
        key=lambda item: (
            item["logical_endpoint"] or "",
            item["route"],
            item["route_kind"],
            _version_sort_key(item["version"]),
            _version_sort_key(item["source_version"]),
            item["state"],
        )
    )

    lifecycle = [
        {
            "logical_endpoint": record.logical_endpoint,
            "version": record.route_version,
            "method": record.method,
            "action": record.action,
            "deprecated_at": _format_datetime(record.metadata.deprecated_at),
            "sunset": _format_datetime(record.metadata.sunset),
        }
        for record in snapshot.lifecycle
    ]
    lifecycle.sort(
        key=lambda item: (
            item["logical_endpoint"],
            _version_sort_key(item["version"]),
            item["method"] or "",
            item["action"] or "",
            item["deprecated_at"] or "",
            item["sunset"] or "",
        )
    )

    removal_boundaries = [
        {
            "logical_endpoint": record.logical_endpoint,
            "from_version": record.from_version,
        }
        for record in snapshot.removal_boundaries
    ]
    removal_boundaries.sort(
        key=lambda item: (item["logical_endpoint"], item["from_version"])
    )

    return {
        "manifest_format_version": 1,
        "api_version_range": {
            "minimum": api_settings.API_MIN_VERSION,
            "maximum": api_settings.API_MAX_VERSION,
        },
        "routes": routes,
        "lifecycle": lifecycle,
        "removal_boundaries": removal_boundaries,
    }
