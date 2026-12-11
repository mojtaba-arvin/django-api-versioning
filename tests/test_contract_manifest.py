import json
from datetime import datetime
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import re_path

from django_api_versioning import (
    build_api_contract_manifest,
    endpoint,
    set_endpoint_lifecycle,
)
from django_api_versioning.contract_manifest import _format_datetime
from django_api_versioning.management.commands import export_api_manifest
from django_api_versioning.registry import UrlRegistry, registry
from django_api_versioning.settings import api_settings

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "api-contract-manifest-v2.json"


def _view(request):
    return None


@pytest.fixture
def version_range(monkeypatch):
    monkeypatch.setattr(api_settings, "API_MIN_VERSION", 1)
    monkeypatch.setattr(api_settings, "API_MAX_VERSION", 3)


def test_manifest_matches_reviewed_v2_fixture_and_hides_implementation_details(
    version_range,
):
    target = UrlRegistry()
    setattr(_view, "unserializable_private_attribute", object())
    target.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    target.register(
        "api/v2/orders/",
        _view,
        source_version=1,
        route_version=2,
        logical_endpoint="orders",
    )
    target.remove("orders", 2)
    target.register("health/", _view, logical_endpoint="health")
    target.register_urlpattern(
        re_path(r"^regex/(?P<pk>[0-9]+)/$", _view),
        logical_endpoint="regex-items",
    )
    target.register_endpoint_lifecycle(
        "orders",
        1,
        method=" get ",
        deprecated_at="2026-01-02T03:04:05+03:30",
        sunset="2026-12-01T00:00:00Z",
        replacement_version=2,
        migration_url="guides/orders-v2.md#consumer-changes",
        migration_summary=(
            "Use the v2 order representation and confirm the new required fields."
        ),
    )
    target.remove("never-registered", 3)

    manifest = build_api_contract_manifest(target)
    expected = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    assert manifest == expected
    rendered = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)
    expected_rendered = json.dumps(
        expected, ensure_ascii=False, indent=2, sort_keys=True
    )
    assert rendered + "\n" == expected_rendered + "\n"

    serialized = json.dumps(manifest, sort_keys=True)
    for forbidden in (
        "_view",
        "tests.",
        "source_location",
        "implementation",
        "owner",
        "generation",
        "timestamp",
    ):
        assert forbidden not in serialized


def test_manifest_v2_schema_declares_migration_fields():
    schema_path = (
        Path(__file__).parent.parent
        / "docs"
        / "schemas"
        / "api-contract-manifest-v2.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    lifecycle = schema["properties"]["lifecycle"]["items"]

    assert schema["properties"]["manifest_format_version"]["const"] == 2
    assert {
        "replacement_version",
        "migration_url",
        "migration_summary",
    }.issubset(lifecycle["required"])
    assert lifecycle["properties"]["migration_summary"]["maxLength"] == 500


def test_manifest_normalizes_naive_datetimes_as_utc():
    value = datetime(2026, 1, 2, 3, 4, 5)

    assert _format_datetime(value) == "2026-01-02T03:04:05Z"


def test_manifest_is_deterministic_and_does_not_mutate_registry_snapshot(
    version_range,
):
    target = UrlRegistry()
    target.register(
        "api/v1/items/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="items",
    )
    snapshot = target.current_snapshot

    first = build_api_contract_manifest(target)
    second = build_api_contract_manifest(target)

    assert first == second
    assert target.current_snapshot is snapshot


def test_manifest_accepts_isolated_registry_instances(version_range):
    first = UrlRegistry()
    second = UrlRegistry()
    first.register(
        "api/v1/first/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="first",
    )
    second.register(
        "api/v1/second/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="second",
    )

    assert {
        item["logical_endpoint"]
        for item in build_api_contract_manifest(first)["routes"]
    } == {"first"}
    assert {
        item["logical_endpoint"]
        for item in build_api_contract_manifest(second)["routes"]
    } == {"second"}


def test_manifest_defaults_to_the_package_registry(version_range):
    registry.clear()
    try:
        registry.register(
            "api/v1/default/",
            _view,
            source_version=1,
            route_version=1,
            logical_endpoint="default",
        )
        assert (
            build_api_contract_manifest()["routes"][0]["logical_endpoint"] == "default"
        )
    finally:
        registry.clear()


def test_manifest_rejects_non_registry_argument():
    with pytest.raises(TypeError, match="UrlRegistry instance"):
        build_api_contract_manifest(object())


def test_removed_endpoint_reintroduction_does_not_inherit_migration_metadata(
    version_range,
):
    target = UrlRegistry()
    target.register(
        "api/v2/orders/",
        _view,
        source_version=2,
        route_version=2,
        logical_endpoint="orders",
    )
    target.register_endpoint_lifecycle(
        "orders",
        2,
        deprecated_at="2026-02-01T00:00:00Z",
        replacement_version=3,
        migration_url="docs/orders-v3.md",
        migration_summary="Use the v3 order endpoint.",
    )

    target.remove("orders", 2)
    target.register(
        "api/v3/orders/",
        _view,
        source_version=3,
        route_version=3,
        logical_endpoint="orders",
    )

    manifest = build_api_contract_manifest(target)
    active_versions = [
        route["version"] for route in manifest["routes"] if route["state"] == "active"
    ]
    assert active_versions == [3]
    assert manifest["lifecycle"] == []


def test_manifest_includes_decorator_inherited_versions(version_range):
    target = UrlRegistry()

    @endpoint("inherited/", version=1, registry=target)
    def inherited_view(request):
        return None

    routes = build_api_contract_manifest(target)["routes"]

    assert {route["version"] for route in routes} == {1, 2, 3}
    assert {route["source_version"] for route in routes} == {1}
    assert {route["logical_endpoint"] for route in routes} == {"inherited/"}


def test_migration_metadata_isolated_between_registries(version_range):
    first = UrlRegistry()
    second = UrlRegistry()
    for target in (first, second):
        target.register(
            "api/v1/orders/",
            _view,
            source_version=1,
            route_version=1,
            logical_endpoint="orders",
        )

    first.register_endpoint_lifecycle(
        "orders",
        1,
        deprecated_at="2026-02-01T00:00:00Z",
        replacement_version=2,
        migration_summary="First registry guidance.",
    )
    second.register_endpoint_lifecycle(
        "orders",
        1,
        deprecated_at="2026-02-01T00:00:00Z",
        replacement_version=3,
        migration_summary="Second registry guidance.",
    )

    first_record = build_api_contract_manifest(first)["lifecycle"][0]
    second_record = build_api_contract_manifest(second)["lifecycle"][0]

    assert first_record["replacement_version"] == 2
    assert first_record["migration_summary"] == "First registry guidance."
    assert second_record["replacement_version"] == 3
    assert second_record["migration_summary"] == "Second registry guidance."


def test_decorator_lifecycle_api_accepts_migration_metadata(version_range):
    target = UrlRegistry()

    @endpoint("decorated-orders/", versions=[1], registry=target)
    def orders(request):
        return None

    set_endpoint_lifecycle(
        "decorated-orders/",
        version=1,
        methods=["GET"],
        deprecated_at="2026-02-01T00:00:00Z",
        replacement_version=2,
        migration_url="docs/orders-v2.md",
        migration_summary="Adopt the v2 order endpoint.",
        registry=target,
    )

    lifecycle = build_api_contract_manifest(target)["lifecycle"]
    assert lifecycle == [
        {
            "logical_endpoint": "decorated-orders/",
            "version": 1,
            "method": "GET",
            "action": None,
            "deprecated_at": "2026-02-01T00:00:00Z",
            "sunset": None,
            "replacement_version": 2,
            "migration_url": "docs/orders-v2.md",
            "migration_summary": "Adopt the v2 order endpoint.",
        }
    ]


def test_manifest_includes_versioned_drf_router_and_action_lifecycle(version_range):
    from rest_framework import viewsets

    from django_api_versioning.routers import VersionedRouter

    class OrdersViewSet(viewsets.ViewSet):
        def list(self, request):
            return None

    target = UrlRegistry()
    router = VersionedRouter(registry=target)
    router.register("orders", OrdersViewSet, version=1, basename="order")
    router.set_lifecycle(
        "orders",
        "order-list",
        version=1,
        action="list",
        methods=["GET"],
        deprecated_at="2026-02-01T00:00:00Z",
        replacement_version=3,
        migration_url="https://docs.example.com/orders/v3",
        migration_summary="Move consumers to the v3 order contract.",
    )

    manifest = build_api_contract_manifest(target)

    assert manifest["routes"]
    assert all(
        route["logical_endpoint"] == "orders:order-list" for route in manifest["routes"]
    )
    assert {route["route_kind"] for route in manifest["routes"]} == {"regex"}
    assert {route["version"] for route in manifest["routes"]} == {1, 2, 3}
    assert {route["source_version"] for route in manifest["routes"]} == {1}
    assert manifest["lifecycle"] == [
        {
            "logical_endpoint": "orders:order-list",
            "version": 1,
            "method": "GET",
            "action": "list",
            "deprecated_at": "2026-02-01T00:00:00Z",
            "sunset": None,
            "replacement_version": 3,
            "migration_url": "https://docs.example.com/orders/v3",
            "migration_summary": "Move consumers to the v3 order contract.",
        }
    ]
    assert "owner" not in json.dumps(manifest, sort_keys=True)


def test_manifest_preserves_distinct_router_routes_without_owner_identity(
    version_range,
):
    from rest_framework import viewsets

    from django_api_versioning.routers import VersionedRouter

    class OrdersViewSet(viewsets.ViewSet):
        def list(self, request):
            return None

    target = UrlRegistry()
    slash_router = VersionedRouter(
        trailing_slash=True,
        use_regex_path=False,
        registry=target,
    )
    no_slash_router = VersionedRouter(
        trailing_slash=False,
        use_regex_path=False,
        registry=target,
    )
    slash_router.register(
        "shared-orders", OrdersViewSet, versions=[2], basename="shared"
    )
    no_slash_router.register(
        "shared-orders", OrdersViewSet, versions=[2], basename="shared"
    )

    manifest = build_api_contract_manifest(target)
    routes = manifest["routes"]

    assert len(routes) == 2
    assert len({route["route"] for route in routes}) == 2
    assert {route["logical_endpoint"] for route in routes} == {
        "shared-orders:shared-list"
    }
    assert "owner" not in json.dumps(manifest, sort_keys=True)


class TestExportAPIManifestCommand:
    def setup_method(self):
        registry.clear()

    def teardown_method(self):
        registry.clear()

    def test_command_fails_on_empty_registry_by_default(self, monkeypatch):
        loaded = []
        monkeypatch.setattr(
            export_api_manifest,
            "_load_root_urlconf",
            lambda: loaded.append(True),
        )
        output = StringIO()

        with pytest.raises(CommandError, match="No API contract data registered"):
            call_command("export_api_manifest", stdout=output)

        assert loaded == [True]

    def test_command_allows_explicit_empty_manifest(self, monkeypatch):
        monkeypatch.setattr(export_api_manifest, "_load_root_urlconf", lambda: None)
        output = StringIO()

        call_command(
            "export_api_manifest",
            allow_empty=True,
            stdout=output,
        )

        manifest = json.loads(output.getvalue())
        assert manifest["manifest_format_version"] == 2
        assert manifest["routes"] == []
        assert manifest["lifecycle"] == []
        assert manifest["removal_boundaries"] == []

    def test_command_exports_json_to_stdout_after_loading_urlconf(self, monkeypatch):
        registry.register(
            "api/v1/command/",
            _view,
            source_version=1,
            route_version=1,
            logical_endpoint="command",
        )
        loaded = []
        monkeypatch.setattr(
            export_api_manifest,
            "_load_root_urlconf",
            lambda: loaded.append(True),
        )
        output = StringIO()

        call_command("export_api_manifest", stdout=output)

        assert loaded == [True]
        assert (
            json.loads(output.getvalue())["routes"][0]["logical_endpoint"] == "command"
        )

    def test_command_reports_output_path_errors(self, tmp_path, monkeypatch):
        registry.register(
            "api/v1/file-error/",
            _view,
            source_version=1,
            route_version=1,
            logical_endpoint="file-error",
        )
        monkeypatch.setattr(export_api_manifest, "_load_root_urlconf", lambda: None)
        destination = tmp_path / "missing-parent" / "manifest.json"

        with pytest.raises(CommandError, match="Could not write API contract manifest"):
            call_command(
                "export_api_manifest",
                output=str(destination),
                stdout=StringIO(),
            )

    def test_command_writes_to_explicit_output_path(self, tmp_path, monkeypatch):
        registry.register(
            "api/v1/file/",
            _view,
            source_version=1,
            route_version=1,
            logical_endpoint="file",
        )
        monkeypatch.setattr(export_api_manifest, "_load_root_urlconf", lambda: None)
        destination = tmp_path / "manifest.json"
        output = StringIO()

        call_command(
            "export_api_manifest",
            output=str(destination),
            stdout=output,
        )

        assert (
            json.loads(destination.read_text(encoding="utf-8"))["routes"][0][
                "logical_endpoint"
            ]
            == "file"
        )
        assert "written to" in output.getvalue()
        assert destination.read_text(encoding="utf-8").endswith("\n")
