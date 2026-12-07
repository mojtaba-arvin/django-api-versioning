import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import re_path
from rest_framework import viewsets
from rest_framework.response import Response

from django_api_versioning import UrlRegistry, build_api_contract_manifest
from django_api_versioning.exceptions import VersioningError
from django_api_versioning.management.commands import (
    export_api_manifest as export_module,
)
from django_api_versioning.registry import registry


def _view(request):
    return None


@pytest.fixture
def clean_default_registry(monkeypatch):
    registry.clear()
    monkeypatch.setattr(export_module, "_load_root_urlconf", lambda: None)
    yield
    registry.clear()


def test_manifest_projects_active_removed_regex_and_unversioned_routes(monkeypatch):
    from django_api_versioning.settings import api_settings

    monkeypatch.setattr(api_settings, "API_MAX_VERSION", 2)
    route_registry = UrlRegistry()
    route_registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    route_registry.register(
        "api/v2/orders/",
        _view,
        source_version=1,
        route_version=2,
        logical_endpoint="orders",
    )
    route_registry.remove("orders", from_version=2)
    route_registry.register(
        "health/",
        _view,
        logical_endpoint="health",
    )
    route_registry.register_urlpattern(
        re_path(r"^search/$", _view),
        source_version=1,
        route_version=1,
        logical_endpoint="search",
    )

    manifest = build_api_contract_manifest(route_registry)

    assert manifest["manifest_format_version"] == 1
    assert manifest["api_version_range"] == {"minimum": 1, "maximum": 2}
    assert {
        (
            item["logical_endpoint"],
            item["route"],
            item["route_kind"],
            item["version"],
            item["source_version"],
            item["state"],
        )
        for item in manifest["routes"]
    } == {
        ("orders", "api/v1/orders/", "path", 1, 1, "active"),
        ("orders", "api/v2/orders/", "path", 2, 1, "removed"),
        ("health", "health/", "path", None, None, "active"),
        ("search", "^search/$", "regex", 1, 1, "active"),
    }
    assert manifest["removal_boundaries"] == [
        {"logical_endpoint": "orders", "from_version": 2}
    ]


def test_manifest_projects_lifecycle_scope_and_normalizes_utc_dates():
    route_registry = UrlRegistry()
    route_registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    route_registry.register_endpoint_lifecycle(
        "orders",
        1,
        method="get",
        action="list",
        deprecated_at="2027-01-01T01:00:00+01:00",
        sunset="2028-01-01T00:00:00Z",
    )

    manifest = build_api_contract_manifest(route_registry)

    assert manifest["lifecycle"] == [
        {
            "logical_endpoint": "orders",
            "version": 1,
            "method": "GET",
            "action": "list",
            "deprecated_at": "2027-01-01T00:00:00Z",
            "sunset": "2028-01-01T00:00:00Z",
        }
    ]


def test_manifest_is_deterministic_and_does_not_expose_implementation_details():
    route_registry = UrlRegistry()
    route_registry.register(
        "z-route/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="z",
    )
    route_registry.register(
        "a-route/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="a",
    )

    first = json.dumps(
        build_api_contract_manifest(route_registry),
        sort_keys=True,
        ensure_ascii=False,
        indent=2,
    )
    second = json.dumps(
        build_api_contract_manifest(route_registry),
        sort_keys=True,
        ensure_ascii=False,
        indent=2,
    )

    assert first == second
    manifest = json.loads(first)
    assert [route["logical_endpoint"] for route in manifest["routes"]] == ["a", "z"]
    serialized = first.lower()
    for private_name in (
        "implementation",
        "source_location",
        "owner",
        "generation",
        "_view",
        "memory",
    ):
        assert private_name not in serialized
    assert set(manifest) == {
        "manifest_format_version",
        "api_version_range",
        "routes",
        "lifecycle",
        "removal_boundaries",
    }


def test_manifest_accepts_explicit_registry_without_leaking_default_registry(
    clean_default_registry,
):
    before = build_api_contract_manifest()
    isolated = UrlRegistry()
    isolated.register(
        "isolated/",
        _view,
        logical_endpoint="isolated",
    )

    manifest = build_api_contract_manifest(isolated)

    assert [item["logical_endpoint"] for item in manifest["routes"]] == ["isolated"]
    assert build_api_contract_manifest() == before


def test_manifest_rejects_non_registry_argument():
    with pytest.raises(TypeError, match="UrlRegistry"):
        build_api_contract_manifest(object())


def test_export_command_fails_on_empty_registry_by_default(clean_default_registry):
    output = StringIO()

    with pytest.raises(CommandError, match="No API endpoints are registered"):
        call_command("export_api_manifest", stdout=output)


def test_export_command_allows_explicit_empty_manifest(clean_default_registry):
    output = StringIO()

    call_command("export_api_manifest", allow_empty=True, stdout=output)

    manifest = json.loads(output.getvalue())
    assert manifest["routes"] == []
    assert manifest["lifecycle"] == []


def test_export_command_writes_deterministic_json_to_stdout(
    clean_default_registry,
):
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    output = StringIO()

    call_command("export_api_manifest", stdout=output)

    manifest = json.loads(output.getvalue())
    assert manifest["routes"][0]["logical_endpoint"] == "orders"
    assert output.getvalue().endswith("\n")


def test_export_command_requires_explicit_overwrite_for_existing_file(
    clean_default_registry, tmp_path
):
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    destination = tmp_path / "manifest.json"
    destination.write_text("reviewed baseline\n", encoding="utf-8")

    with pytest.raises(CommandError, match="Pass --overwrite"):
        call_command("export_api_manifest", output=str(destination))

    assert destination.read_text(encoding="utf-8") == "reviewed baseline\n"

    call_command(
        "export_api_manifest",
        output=str(destination),
        overwrite=True,
        stdout=StringIO(),
    )
    exported = json.loads(destination.read_text(encoding="utf-8"))
    assert exported["routes"][0]["logical_endpoint"] == "orders"


def test_export_command_rejects_overwrite_without_output(clean_default_registry):
    with pytest.raises(CommandError, match="--overwrite requires --output"):
        call_command("export_api_manifest", overwrite=True)


def test_manifest_v1_schema_and_fixture_define_the_same_public_shape():
    root = Path(__file__).parent
    schema = json.loads(
        (
            root.parent / "docs" / "schemas" / "api-contract-manifest-v1.schema.json"
        ).read_text(encoding="utf-8")
    )
    fixture = json.loads(
        (root / "fixtures" / "api-contract-manifest-v1.json").read_text(
            encoding="utf-8"
        )
    )

    assert schema["properties"]["manifest_format_version"] == {"const": 1}
    assert set(fixture) == set(schema["required"])
    assert set(fixture["api_version_range"]) == {"minimum", "maximum"}
    assert all(
        set(route) == set(schema["properties"]["routes"]["items"]["required"])
        for route in fixture["routes"]
    )
    assert all(
        set(record) == set(schema["properties"]["lifecycle"]["items"]["required"])
        for record in fixture["lifecycle"]
    )


def test_export_command_loads_root_urlconf_before_projecting_registry(
    clean_default_registry, monkeypatch
):
    loaded = []

    def load_urlconf():
        loaded.append(True)

    monkeypatch.setattr(export_module, "_load_root_urlconf", load_urlconf)
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )

    call_command("export_api_manifest", stdout=StringIO())

    assert loaded == [True]


def test_manifest_projects_drf_router_inheritance_without_owner_metadata(monkeypatch):
    from django_api_versioning.routers import VersionedRouter
    from django_api_versioning.settings import api_settings

    monkeypatch.setattr(api_settings, "API_MAX_VERSION", 2)
    route_registry = UrlRegistry()

    class ItemsViewSet(viewsets.ViewSet):
        def list(self, request):
            return Response([])

    router = VersionedRouter(use_regex_path=False, registry=route_registry)
    router.register("items", ItemsViewSet, version=1, basename="items")

    manifest = build_api_contract_manifest(route_registry)
    list_routes = [
        item
        for item in manifest["routes"]
        if item["logical_endpoint"] == "items:items-list"
    ]

    assert {item["version"] for item in list_routes} == {1, 2}
    assert all(item["route_kind"] == "path" for item in list_routes)
    assert all("owner" not in item for item in manifest["routes"])


def test_manifest_projection_preserves_router_state_after_owner_collision():
    from django_api_versioning.routers import VersionedRouter

    route_registry = UrlRegistry()

    class ItemsViewSet(viewsets.ViewSet):
        def list(self, request):
            return Response([])

    first = VersionedRouter(use_regex_path=False, registry=route_registry)
    first.register("shared", ItemsViewSet, version=1, basename="shared")
    before = build_api_contract_manifest(route_registry)

    second = VersionedRouter(use_regex_path=False, registry=route_registry)
    with pytest.raises(VersioningError, match="another VersionedRouter"):
        second.register("shared", ItemsViewSet, version=1, basename="shared")

    assert build_api_contract_manifest(route_registry) == before



def test_manifest_lifecycle_omits_unspecified_dates_and_operation_scope():
    route_registry = UrlRegistry()
    route_registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    route_registry.register_endpoint_lifecycle(
        "orders",
        1,
        deprecated_at="2027-01-01T00:00:00Z",
    )

    manifest = build_api_contract_manifest(route_registry)

    assert manifest["lifecycle"] == [
        {
            "logical_endpoint": "orders",
            "version": 1,
            "method": None,
            "action": None,
            "deprecated_at": "2027-01-01T00:00:00Z",
            "sunset": None,
        }
    ]


def test_export_command_wraps_root_urlconf_loading_errors(
    clean_default_registry, monkeypatch
):
    def fail_loading():
        raise RuntimeError("broken URLconf")

    monkeypatch.setattr(export_module, "_load_root_urlconf", fail_loading)

    with pytest.raises(CommandError, match="Could not load the project's root URLconf"):
        call_command("export_api_manifest", allow_empty=True)


def test_export_command_rejects_directory_as_output_path(
    clean_default_registry, tmp_path
):
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    destination = tmp_path / "manifest-directory"
    destination.mkdir()

    with pytest.raises(CommandError, match="Output path is not a regular file"):
        call_command(
            "export_api_manifest",
            output=str(destination),
            overwrite=True,
        )


def test_export_command_wraps_output_write_errors(
    clean_default_registry, monkeypatch, tmp_path
):
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )

    def fail_write(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", fail_write)

    with pytest.raises(CommandError, match="Could not write API manifest"):
        call_command(
            "export_api_manifest",
            output=str(tmp_path / "manifest.json"),
        )
