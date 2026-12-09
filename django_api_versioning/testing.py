import difflib
import json
from collections.abc import Mapping
from pathlib import Path

from django.urls import get_resolver
from django.urls.resolvers import URLResolver

from .contract_manifest import build_api_contract_manifest
from .exceptions import ContractSnapshotError, VersionMatrixError
from .registry import REMOVED_ROUTE, UrlRegistry, registry


def _load_root_urlconf() -> None:
    """Import the root URLconf and recursively resolve included URLconfs."""
    seen: set[int] = set()

    def visit(resolver: URLResolver) -> None:
        resolver_id = id(resolver)
        if resolver_id in seen:
            return
        seen.add(resolver_id)

        for pattern in resolver.url_patterns:
            if isinstance(pattern, URLResolver):
                visit(pattern)

    visit(get_resolver())


def build_version_matrix() -> dict:
    """
    Build a serializable matrix of ``{route: {version: callback_name}}``.

    ``version`` is the string ``"unversioned"`` for routes without a version.

    Note:
        This reads the live registry, which is populated by ``@endpoint``
        decorators at module import time. Call this only after all endpoint
        modules have been imported (e.g., after ``django.setup()`` in a test
        context). If called earlier, the returned matrix will be empty.
    """
    matrix = {}
    for route, versions in registry.get_version_matrix().items():
        matrix[route] = {
            str(v) if v is not None else "unversioned": _callback_name(callback)
            for v, callback in versions.items()
        }
    return matrix


def _callback_name(callback: object) -> str:
    """Return a stable display name for function, class-based, or callable views."""
    if callback is REMOVED_ROUTE:
        return "<removed>"
    view_class = getattr(callback, "view_class", None)
    if view_class is not None:
        return view_class.__name__

    viewset_class = getattr(callback, "cls", None)
    if viewset_class is not None:
        return viewset_class.__name__

    name = getattr(callback, "__name__", None)
    if isinstance(name, str) and name:
        return name
    return type(callback).__name__


def assert_version_matrix(
    snapshot: str | None = None,
    *,
    update: bool = False,
    strict: bool = False,
) -> None:
    """
    Compare the current route matrix with a JSON snapshot.

    Omitting snapshot keeps the historical no-op behavior. By default, a
    missing snapshot is created for backward compatibility. Set strict=True
    in CI to require an existing, non-empty baseline. Pass update=True
    explicitly to create or refresh a snapshot.

    Bootstrap once with update=True, review and commit the file, then run
    with strict=True and without update=True in CI.
    """
    if snapshot is None:
        if strict:
            raise VersionMatrixError("A snapshot path is required when strict=True.")
        return

    current = build_version_matrix()
    path = Path(snapshot)

    if strict and not current:
        raise VersionMatrixError(
            "No endpoints are registered. Check that endpoint modules are "
            "imported before building the version matrix."
        )

    if update:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(current, indent=2, sort_keys=True), encoding="utf-8")
        return

    if not path.exists():
        if strict:
            raise VersionMatrixError(
                f"Version matrix snapshot {str(path)!r} does not exist. "
                "Create it explicitly with update=True, then commit the file."
            )
        path.write_text(json.dumps(current, indent=2, sort_keys=True))
        return

    expected = json.loads(path.read_text())
    if current != expected:
        diff = _diff(expected, current)
        raise VersionMatrixError(
            f"Version matrix changed. Diff:\n{diff}\n"
            f"Run with update=True to accept the new matrix."
        )


def _diff(expected: dict, current: dict) -> str:
    lines = []
    all_routes = sorted(set(expected) | set(current))
    for route in all_routes:
        exp = expected.get(route, {})
        cur = current.get(route, {})
        if exp == cur:
            continue
        lines.append(f"  {route}:")
        for version in sorted(
            set(exp) | set(cur), key=lambda v: (v == "unversioned", v)
        ):
            e = exp.get(version, "<missing>")
            c = cur.get(version, "<missing>")
            if e != c:
                label = version if version == "unversioned" else f"v{version}"
                lines.append(f"    {label}: {e} -> {c}")
    return "\n".join(lines)


def assert_schema_snapshot(
    schema: Mapping[str, object],
    snapshot: str | Path,
    *,
    update: bool = False,
    strict: bool = True,
) -> None:
    """Compare a generated OpenAPI document with a reviewed JSON snapshot.

    The helper has no OpenAPI, YAML, DRF, or schema-validation dependency:
    generate and validate the schema with the consumer's chosen tool, then
    pass its Python mapping here. Use one snapshot per API version.

    Bootstrap or deliberately accept a reviewed contract change with
    update=True. In CI, use strict=True without update=True so missing
    snapshots and unreviewed changes fail closed.
    """
    if not isinstance(schema, Mapping):
        raise ContractSnapshotError("schema must be a mapping/object.")
    path = Path(snapshot)
    try:
        rendered = (
            json.dumps(
                schema,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
    except (TypeError, ValueError) as exc:
        raise ContractSnapshotError(
            f"Schema cannot be serialized as deterministic JSON: {exc}"
        ) from exc

    if update:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8")
        return

    if not path.is_file():
        if strict:
            raise ContractSnapshotError(
                f"Contract snapshot {str(path)!r} does not exist. "
                "Review the generated schema and create it explicitly with "
                "update=True."
            )
        return

    expected = path.read_text(encoding="utf-8")
    if rendered != expected:
        diff = "".join(
            difflib.unified_diff(
                expected.splitlines(keepends=True),
                rendered.splitlines(keepends=True),
                fromfile=str(path),
                tofile="generated OpenAPI schema",
            )
        )
        raise ContractSnapshotError(
            "Generated API schema differs from its reviewed contract snapshot. "
            "Review the API change before refreshing the baseline.\n" + diff
        )


def _manifest_version_label(version: int | None) -> str:
    return "unversioned" if version is None else f"v{version}"


def _manifest_diff(expected: dict, current: dict) -> str:
    """Describe manifest drift using only public route and lifecycle facts."""
    lines: list[str] = []
    if expected.get("manifest_format_version") != current.get(
        "manifest_format_version"
    ):
        lines.append(
            "manifest format: "
            f"{expected.get('manifest_format_version')} -> "
            f"{current.get('manifest_format_version')}"
        )
    if expected.get("api_version_range") != current.get("api_version_range"):
        lines.append(
            "api version range: "
            f"{expected.get('api_version_range')} -> "
            f"{current.get('api_version_range')}"
        )

    route_fields = ("logical_endpoint", "route", "route_kind", "version")
    expected_routes = {
        tuple(record.get(field) for field in route_fields): record
        for record in expected.get("routes", [])
    }
    current_routes = {
        tuple(record.get(field) for field in route_fields): record
        for record in current.get("routes", [])
    }
    for key in sorted(set(expected_routes) | set(current_routes), key=repr):
        before = expected_routes.get(key)
        after = current_routes.get(key)
        endpoint, route, kind, version = key
        label = (
            f"route {route!r} ({_manifest_version_label(version)}, "
            f"endpoint={endpoint!r}, kind={kind})"
        )
        if before is None:
            lines.append(f"+ {label}: state={after.get('state')}")
        elif after is None:
            lines.append(f"- {label}: state={before.get('state')}")
        elif before != after:
            for field in ("state", "source_version"):
                if before.get(field) != after.get(field):
                    lines.append(
                        f"~ {label}: {field} "
                        f"{before.get(field)!r} -> {after.get(field)!r}"
                    )

    lifecycle_fields = ("logical_endpoint", "version", "method", "action")
    expected_lifecycle = {
        tuple(record.get(field) for field in lifecycle_fields): record
        for record in expected.get("lifecycle", [])
    }
    current_lifecycle = {
        tuple(record.get(field) for field in lifecycle_fields): record
        for record in current.get("lifecycle", [])
    }
    for key in sorted(set(expected_lifecycle) | set(current_lifecycle), key=repr):
        before = expected_lifecycle.get(key)
        after = current_lifecycle.get(key)
        endpoint, version, method, action = key
        label = (
            f"lifecycle endpoint={endpoint!r} "
            f"{_manifest_version_label(version)} method={method!r} action={action!r}"
        )
        if before is None:
            lines.append(f"+ {label}")
        elif after is None:
            lines.append(f"- {label}")
        else:
            for field in ("deprecated_at", "sunset"):
                if before.get(field) != after.get(field):
                    lines.append(
                        f"~ {label}: {field} "
                        f"{before.get(field)!r} -> {after.get(field)!r}"
                    )

    expected_boundaries = {
        (item.get("logical_endpoint"), item.get("from_version"))
        for item in expected.get("removal_boundaries", [])
    }
    current_boundaries = {
        (item.get("logical_endpoint"), item.get("from_version"))
        for item in current.get("removal_boundaries", [])
    }
    for endpoint, version in sorted(expected_boundaries ^ current_boundaries, key=repr):
        prefix = "+" if (endpoint, version) in current_boundaries else "-"
        lines.append(
            f"{prefix} removal boundary endpoint={endpoint!r} "
            f"from={_manifest_version_label(version)}"
        )

    return "\n".join(lines) or "manifest content changed"


def assert_api_contract_manifest_snapshot(
    snapshot: str | Path,
    *,
    registry: UrlRegistry | None = None,
    strict: bool = True,
    update: bool = False,
) -> None:
    """Compare the routing/lifecycle manifest with a reviewed JSON baseline.

    Strict check mode is fail-closed: it requires registered contract data, an
    existing valid JSON object, and an exact match. Baseline creation or
    refresh is a separate explicit action using update=True and strict=False.
    CI must call the helper with strict=True and omit update=True.

    This proves only routing and lifecycle manifest stability. It does not
    establish OpenAPI compatibility, runtime response conformance,
    authorization, tenant isolation, persistence, or business invariants.
    """
    if update and strict:
        raise ContractSnapshotError(
            "update=True and strict=True are mutually exclusive. "
            "Use update=True, strict=False only for an explicit reviewed baseline refresh."
        )

    try:
        current = build_api_contract_manifest(registry)
    except TypeError as exc:
        raise ContractSnapshotError(
            f"Cannot build API contract manifest: {exc}"
        ) from exc

    if strict and not (
        current["routes"] or current["lifecycle"] or current["removal_boundaries"]
    ):
        raise ContractSnapshotError(
            "API contract manifest is empty; expected registered routes or lifecycle data."
        )

    path = Path(snapshot)
    if update:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(current, ensure_ascii=False, indent=2, sort_keys=True)
                + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            raise ContractSnapshotError(
                f"Could not write API contract manifest snapshot {str(path)!r}: {exc}"
            ) from exc
        return

    if not path.is_file():
        if strict:
            raise ContractSnapshotError(
                f"API contract manifest snapshot {str(path)!r} does not exist. "
                "Review the generated manifest and refresh it explicitly with "
                "update=True, strict=False."
            )
        return

    try:
        expected = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractSnapshotError(
            f"API contract manifest snapshot {str(path)!r} is not valid readable JSON: {exc}"
        ) from exc

    required = {
        "manifest_format_version",
        "api_version_range",
        "routes",
        "lifecycle",
        "removal_boundaries",
    }
    if (
        not isinstance(expected, dict)
        or not required.issubset(expected)
        or not isinstance(expected.get("api_version_range"), dict)
        or any(
            not isinstance(expected.get(field), list)
            for field in ("routes", "lifecycle", "removal_boundaries")
        )
        or any(
            not isinstance(record, dict)
            for field in ("routes", "lifecycle", "removal_boundaries")
            for record in expected.get(field, [])
        )
    ):
        raise ContractSnapshotError(
            "API contract manifest snapshot must be a JSON object containing "
            "manifest_format_version, an api_version_range object, and routes, "
            "lifecycle, and removal_boundaries arrays of objects."
        )

    if current != expected:
        diff = _manifest_diff(expected, current)
        raise ContractSnapshotError(
            "Generated API contract manifest differs from its reviewed baseline. "
            "Review route/version/state and lifecycle changes before refreshing it.\n"
            + diff
        )
