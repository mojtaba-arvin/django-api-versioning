"""Fail-closed example consumer for the manifest and versioned OpenAPI files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml


class ContractError(ValueError):
    """Raised when contract artifacts cannot safely support a consumer choice."""


def validate_manifest(manifest: Any) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ContractError("API contract manifest must be a JSON object.")
    if type(manifest.get("manifest_format_version")) is not int:
        raise ContractError("Manifest format version is missing or invalid.")
    if manifest["manifest_format_version"] != 2:
        raise ContractError(
            "Unsupported manifest format; this consumer requires format version 2."
        )
    version_range = manifest.get("api_version_range")
    if not isinstance(version_range, dict):
        raise ContractError("Manifest API version range is missing.")
    minimum, maximum = version_range.get("minimum"), version_range.get("maximum")
    if (
        type(minimum) is not int
        or type(maximum) is not int
        or minimum < 0
        or maximum < minimum
    ):
        raise ContractError("Manifest API version range is invalid.")
    if not isinstance(manifest.get("routes"), list) or not isinstance(
        manifest.get("lifecycle"), list
    ):
        raise ContractError("Manifest routes and lifecycle must be arrays.")
    for record in manifest["lifecycle"]:
        if not isinstance(record, dict) or not {
            "logical_endpoint",
            "version",
            "method",
            "action",
            "replacement_version",
            "migration_url",
            "migration_summary",
        }.issubset(record):
            raise ContractError("Manifest contains an incomplete lifecycle record.")
        version = record["version"]
        replacement = record["replacement_version"]
        if type(version) is not int or not minimum <= version <= maximum:
            raise ContractError("Manifest contains an invalid lifecycle version.")
        if replacement is not None and (
            type(replacement) is not int
            or replacement <= version
            or not minimum <= replacement <= maximum
        ):
            raise ContractError("Manifest contains an invalid replacement version.")
    for route in manifest["routes"]:
        if not isinstance(route, dict) or not {
            "logical_endpoint",
            "version",
            "state",
        }.issubset(route):
            raise ContractError("Manifest contains an incomplete route record.")
    return manifest


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ContractError(f"Cannot load API contract manifest: {exc}") from exc
    return validate_manifest(manifest)

def _inspect_order_schema(schema_path: Path, version: int) -> dict[str, Any]:
    try:
        document = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ContractError(f"Cannot load V{version} OpenAPI schema: {exc}") from exc
    if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
        raise ContractError(f"V{version} OpenAPI document has no paths object.")

    path = f"/api/v{version}/orders/"
    operation = document["paths"].get(path, {}).get("get")
    if not isinstance(operation, dict):
        raise ContractError(f"V{version} OpenAPI schema is missing GET {path}.")
    response = operation.get("responses", {}).get("200", {})
    content = response.get("content", {}).get("application/json", {})
    response_schema = content.get("schema", {})
    if response_schema.get("type") == "array":
        response_schema = response_schema.get("items", {})
    reference = response_schema.get("$ref")
    if reference:
        prefix = "#/components/schemas/"
        if not reference.startswith(prefix):
            raise ContractError(f"V{version} response uses an unsupported schema ref.")
        components = document.get("components", {}).get("schemas", {})
        response_schema = components.get(reference[len(prefix) :], {})
    properties = response_schema.get("properties")
    if not isinstance(properties, dict):
        raise ContractError(f"V{version} order response has no object properties.")

    required_by_version = {
        1: {"id", "sku", "total"},
        2: {"id", "sku", "total", "currency"},
        3: {"id", "sku", "total", "currency", "fulfillment_state"},
    }
    expected = required_by_version.get(version)
    if expected is None or not expected.issubset(properties):
        raise ContractError(f"V{version} order schema does not match this consumer.")
    if properties["total"].get("type") != "string":
        raise ContractError(
            f"V{version} total must retain its OpenAPI string encoding."
        )
    return {
        "path": path,
        "method": "GET",
        "operation_id": operation.get("operationId"),
        "properties": sorted(properties),
    }


def evaluate_contract(
    manifest: dict[str, Any],
    schema_dir: Path,
    *,
    requested_version: int,
    logical_endpoint: str = "orders:order-list",
    method: str = "GET",
    action: str = "list",
) -> dict[str, Any]:
    """Evaluate one explicitly requested API version; never guess a successor."""
    manifest = validate_manifest(manifest)
    if type(requested_version) is not int:
        raise ContractError("Requested API version must be an integer.")
    version_range = manifest["api_version_range"]
    if not version_range["minimum"] <= requested_version <= version_range["maximum"]:
        raise ContractError(
            f"Requested API version {requested_version} is unsupported."
        )

    active = any(
        route.get("logical_endpoint") == logical_endpoint
        and route.get("version") == requested_version
        and route.get("state") == "active"
        for route in manifest["routes"]
    )
    if not active:
        raise ContractError(
            f"{logical_endpoint} has no active route in API version "
            f"{requested_version}."
        )

    schema = _inspect_order_schema(
        schema_dir / f"v{requested_version}" / "openapi.yaml", requested_version
    )
    records = [
        item
        for item in manifest["lifecycle"]
        if item.get("logical_endpoint") == logical_endpoint
        and item.get("version") == requested_version
        and item.get("method") == method
        and item.get("action") == action
    ]
    if len(records) > 1:
        raise ContractError(
            "Manifest has conflicting lifecycle records for this operation."
        )
    lifecycle = records[0] if records else None
    replacement = lifecycle.get("replacement_version") if lifecycle else None
    if replacement is not None:
        replacement_active = any(
            route.get("logical_endpoint") == logical_endpoint
            and route.get("version") == replacement
            and route.get("state") == "active"
            for route in manifest["routes"]
        )
        if not replacement_active:
            raise ContractError(
                "Declared replacement has no active route in the manifest."
            )
        replacement_schema = schema_dir / f"v{replacement}" / "openapi.yaml"
        _inspect_order_schema(replacement_schema, replacement)

    return {
        "requested_version": requested_version,
        "operation": schema,
        "deprecated": bool(
            lifecycle and (lifecycle.get("deprecated_at") or lifecycle.get("sunset"))
        ),
        "replacement_version": replacement,
        "migration_url": lifecycle.get("migration_url") if lifecycle else None,
        "migration_summary": lifecycle.get("migration_summary") if lifecycle else None,
        "migration_decision": (
            "explicit-replacement"
            if replacement is not None
            else "no-replacement-declared"
            if lifecycle
            else "no-lifecycle-record"
        ),
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Evaluate one explicit API version against manifest and OpenAPI."
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--schema-dir", type=Path, required=True)
    parser.add_argument("--version", type=int, required=True)
    args = parser.parse_args()
    result = evaluate_contract(
        load_manifest(args.manifest),
        args.schema_dir,
        requested_version=args.version,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
