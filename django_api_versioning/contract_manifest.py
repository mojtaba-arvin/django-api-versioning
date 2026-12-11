"""Deterministic, protocol-neutral projection of the API contract registry."""

from datetime import datetime, timezone
from typing import Any

from .registry import UrlRegistry
from .registry import registry as default_registry
from .settings import api_settings

MANIFEST_FORMAT_VERSION = 2


def _format_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _version_sort_key(value: int | None) -> tuple[bool, int]:
    return (value is not None, value if value is not None else 0)


def build_api_contract_manifest(
    registry: UrlRegistry | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable manifest from one committed registry snapshot.

    The manifest intentionally contains routing and lifecycle facts only. It
    does not expose callbacks, Python import paths, source locations, router
    owner identities, or process-specific registry state.
    """
    selected_registry = default_registry if registry is None else registry
    if not isinstance(selected_registry, UrlRegistry):
        raise TypeError("registry must be a UrlRegistry instance or None.")

    snapshot = selected_registry.current_snapshot

    routes: list[dict[str, Any]] = []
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
            item["route_kind"],
            item["route"],
            _version_sort_key(item["version"]),
            item["logical_endpoint"] or "",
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
            "replacement_version": record.metadata.replacement_version,
            "migration_url": record.metadata.migration_url,
            "migration_summary": record.metadata.migration_summary,
        }
        for record in snapshot.lifecycle
    ]
    lifecycle.sort(
        key=lambda item: (
            item["logical_endpoint"],
            item["version"],
            item["method"] or "",
            item["action"] or "",
            item["deprecated_at"] or "",
            item["sunset"] or "",
            item["replacement_version"] or 0,
            item["migration_url"] or "",
            item["migration_summary"] or "",
        )
    )

    # Removal boundaries can exist before a matching physical route has ever
    # been registered. Preserve the public suppression fact without exposing
    # internal router-owner identity or implementation bookkeeping.
    removal_boundaries = sorted(
        {
            (record.logical_endpoint, record.from_version)
            for record in snapshot.removal_boundaries
        },
        key=lambda item: (item[0], item[1]),
    )

    return {
        "manifest_format_version": MANIFEST_FORMAT_VERSION,
        "api_version_range": {
            "minimum": api_settings.API_MIN_VERSION,
            "maximum": api_settings.API_MAX_VERSION,
        },
        "routes": routes,
        "lifecycle": lifecycle,
        "removal_boundaries": [
            {"logical_endpoint": logical_endpoint, "from_version": from_version}
            for logical_endpoint, from_version in removal_boundaries
        ],
    }
