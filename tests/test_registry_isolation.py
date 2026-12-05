"""Contract tests for explicitly isolated UrlRegistry instances."""

import importlib
import inspect
import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import NoReverseMatch, clear_url_caches, path, resolve

from django_api_versioning import UrlRegistry, endpoint, set_endpoint_lifecycle
from django_api_versioning.exceptions import VersioningError
from django_api_versioning.lifecycle import _get_endpoint_lifecycle_state
from django_api_versioning.reverse import api_reverse
from django_api_versioning.routers import VersionedRouter, VersionedRouterVersioning

registry_module = importlib.import_module("django_api_versioning.registry")


def test_endpoint_registration_and_reversal_are_registry_scoped():
    first = UrlRegistry()
    second = UrlRegistry()

    @endpoint("shared/", versions=[1], view_name="shared", registry=first)
    def shared_view(request):
        return HttpResponse("shared")

    # The same callback can be registered independently in another registry.
    endpoint("shared/", versions=[1], view_name="shared", registry=second)(shared_view)

    assert len(first.urlpatterns) == 1
    assert len(second.urlpatterns) == 1
    assert first.urlpatterns[0] is not second.urlpatterns[0]
    assert first.urlpatterns[0]._django_api_versioning_registry_owner is first
    assert second.urlpatterns[0]._django_api_versioning_registry_owner is second
    assert first.reverse("shared", version=1) == "/api/v1/shared/"
    assert second.reverse("shared", version=1) == "/api/v1/shared/"
    with pytest.raises(NoReverseMatch):
        api_reverse("shared", version=1)


def test_resolver_trace_selects_exact_pattern_owner_and_lifecycle_registry():
    first = UrlRegistry()
    second = UrlRegistry()

    def shared_view(request):
        return HttpResponse("shared")

    endpoint("shared/", versions=[1], view_name="shared", registry=first)(shared_view)
    endpoint("other/", versions=[1], view_name="other", registry=second)(shared_view)
    set_endpoint_lifecycle(
        "shared/",
        version=1,
        deprecated_at="2030-01-01T00:00:00Z",
        registry=first,
    )

    clear_url_caches()
    match_first = resolve("/api/v1/shared/", urlconf=tuple(first.urlpatterns))
    match_second = resolve("/api/v1/other/", urlconf=tuple(second.urlpatterns))
    assert first.for_resolver_match(match_first) is first
    assert second.for_resolver_match(match_first) is first
    assert first.for_resolver_match(match_second) is second
    assert second.for_resolver_match(match_second) is second

    request = RequestFactory().get("/api/v1/shared/")
    request.resolver_match = match_first
    lifecycle = _get_endpoint_lifecycle_state(request)
    assert lifecycle is not None
    assert lifecycle.deprecated_at is not None

    first_snapshot = first.current_snapshot
    second_snapshot = second.current_snapshot
    from django_api_versioning import remove_endpoint

    remove_endpoint("shared/", from_version=1, registry=first)
    assert first.urlpatterns == []
    assert len(second.urlpatterns) == 1
    assert second.urlpatterns[0]._django_api_versioning_registry_owner is second
    assert first.current_snapshot.generation > first_snapshot.generation
    assert second.current_snapshot == second_snapshot
    assert second.reverse("other", version=1) == "/api/v1/other/"


def test_urlpattern_cannot_be_owned_by_two_registries():
    first = UrlRegistry()
    second = UrlRegistry()

    def view(request):
        return HttpResponse("ok")

    pattern = path("shared/", view, name="shared")
    first.register_urlpattern(pattern, route_version=1, logical_endpoint="shared")

    with pytest.raises(VersioningError, match="more than one UrlRegistry"):
        second.register_urlpattern(pattern, route_version=1, logical_endpoint="shared")


def test_registry_owner_attribute_is_rolled_back_with_failed_transaction():
    custom = UrlRegistry()

    def view(request):
        return HttpResponse("ok")

    pattern = path("rollback/", view, name="rollback")
    with pytest.raises(RuntimeError, match="rollback"):
        with custom.transaction():
            custom.register_urlpattern(pattern, route_version=1)
            raise RuntimeError("rollback")

    assert custom.urlpatterns == []
    assert not hasattr(pattern, "_django_api_versioning_registry_owner")


def test_versioned_router_uses_its_explicit_registry(monkeypatch):
    from rest_framework.response import Response
    from rest_framework.viewsets import ViewSet

    class WidgetViewSet(ViewSet):
        def list(self, request):
            return Response({"ok": True})

    custom = UrlRegistry()
    transaction_entries = []
    original_transaction = custom.transaction

    def track_custom_transaction():
        transaction_entries.append("custom")
        return original_transaction()

    monkeypatch.setattr(custom, "transaction", track_custom_transaction)
    router = VersionedRouter(registry=custom, use_regex_path=False)
    router.register("widgets", WidgetViewSet, versions=[1], basename="widget")

    # The router decorator must acquire the injected registry's transaction,
    # not silently fall back to the module-level singleton.
    assert transaction_entries == ["custom"]
    assert custom.urlpatterns
    assert registry_module.registry.urlpatterns == []
    patterns = router.urls
    clear_url_caches()
    match = resolve("/api/v1/widgets/", urlconf=tuple(patterns))

    assert custom.for_resolver_match(match) is custom

    # Force the namespace/prefix compatibility heuristic not to match. A real
    # resolver trace must still recover the version from the URLPattern owner.
    import django_api_versioning.routers as router_module

    monkeypatch.setattr(
        router_module.api_settings, "API_BASE_PATH", "elsewhere/v{version}/"
    )
    assert (
        VersionedRouterVersioning().determine_version(
            type("Request", (), {"resolver_match": match})()
        )
        == "1"
    )


def test_registry_snapshot_captures_router_pattern_metadata():
    custom = UrlRegistry()

    def view(request):
        return HttpResponse("ok")

    pattern = path("snapshot/", view, name="snapshot")
    expected = {
        "_django_api_versioning_router_owner": object(),
        "_django_api_versioning_router_prefix": "widgets",
        "_django_api_versioning_router_trailing_slash": True,
    }
    for attribute, value in expected.items():
        setattr(pattern, attribute, value)
    custom.register_urlpattern(pattern, route_version=1)

    saved_patterns = custom._capture_state()[-1]
    captured = next(
        attributes for saved, attributes in saved_patterns if saved is pattern
    )
    for attribute, value in expected.items():
        assert captured[attribute] is value


def test_pattern_snapshot_attribute_names_are_explicit_and_stable():
    """Exercise the loaded module initializer directly in the mutation context."""
    assert isinstance(registry_module.registry, UrlRegistry)
    original_registry = registry_module.registry
    try:
        registry_module.registry = None
        registry_module._initialize_default_registry()
        assert isinstance(registry_module.registry, UrlRegistry)
        assert registry_module.registry is not None
    finally:
        registry_module.registry = original_registry

    assert registry_module._pattern_state_attributes() == (
        "_django_api_versioning_source_version",
        "_django_api_versioning_route_version",
        "_django_api_versioning_logical_endpoint",
        "_django_api_versioning_router_owner",
        "_django_api_versioning_router_prefix",
        "_django_api_versioning_router_trailing_slash",
        "_django_api_versioning_registry_owner",
    )
    assert isinstance(
        inspect.getattr_static(registry_module.UrlRegistry, "current_snapshot"),
        property,
    )


def test_default_registry_is_initialized_in_a_fresh_interpreter():
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from django_api_versioning.registry import UrlRegistry, registry; "
                "assert isinstance(registry, UrlRegistry); "
                "assert registry.urlpatterns == []"
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parents[1],
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(
                [
                    str(Path(__file__).resolve().parents[1]),
                    os.environ.get("PYTHONPATH", ""),
                ]
            ),
        },
    )


def test_router_snapshot_metadata_names_are_runtime_contract():
    """Exercise each router metadata key through the snapshot helper at runtime."""
    expected = (
        "_django_api_versioning_source_version",
        "_django_api_versioning_route_version",
        "_django_api_versioning_logical_endpoint",
        "_django_api_versioning_router_owner",
        "_django_api_versioning_router_prefix",
        "_django_api_versioning_router_trailing_slash",
        "_django_api_versioning_registry_owner",
    )
    actual = registry_module._pattern_state_attributes()
    assert actual == expected
    assert len(actual) == len(set(actual))
    assert registry_module._PATTERN_STATE_ATTRIBUTES == expected


def test_urlconf_reimport_and_autoreload_rebuild_one_custom_registry_pattern(
    tmp_path, monkeypatch
):
    module_name = "django_api_versioning_urlconf_reload_probe"
    module_path = tmp_path / f"{module_name}.py"
    module_path.write_text(
        "from django.http import HttpResponse\\n"
        "from django.urls import path\\n"
        "from django_api_versioning import UrlRegistry\\n"
        "registry = UrlRegistry()\\n"
        "def widget(request):\\n"
        "    return HttpResponse('ok')\\n"
        "registry.register_urlpattern(\\n"
        "    path('api/v1/widgets/', widget, name='widget'),\\n"
        "    route_version=1,\\n"
        "    logical_endpoint='widget',\\n"
        ")\\n"
        "urlpatterns = tuple(registry.urlpatterns)\\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    sys.modules.pop(module_name, None)

    previous_registries = []
    try:
        module = importlib.import_module(module_name)
        assert len(module.urlpatterns) == 1
        assert module.urlpatterns[0]._django_api_versioning_registry_owner is module.registry

        # A normal repeated import is served from sys.modules, not registered again.
        assert importlib.import_module(module_name) is module
        assert len(module.registry.urlpatterns) == 1

        # Django autoreload re-executes URLconf code in a new module/process.
        # Each reload must rebuild exactly one pattern in a fresh registry.
        for _ in range(2):
            previous_registry = module.registry
            previous_registries.append(previous_registry)
            module = importlib.reload(module)
            assert len(module.urlpatterns) == 1
            assert len(module.registry.urlpatterns) == 1
            assert module.registry is not previous_registry
            assert previous_registry.urlpatterns == [
                previous_registry.urlpatterns[0]
            ]
            assert (
                module.urlpatterns[0]._django_api_versioning_registry_owner
                is module.registry
            )

        clear_url_caches()
        match = resolve("/api/v1/widgets/", urlconf=module.urlpatterns)
        assert module.registry.for_resolver_match(match) is module.registry
        assert registry_module.registry.urlpatterns == []

        # A fresh interpreter is the process-restart boundary used by Django
        # autoreload; it must import the URLconf with one isolated pattern too.
        repository_root = Path(__file__).resolve().parents[1]
        probe = (
            "import importlib; "
            f"module = importlib.import_module({module_name!r}); "
            "assert len(module.urlpatterns) == 1; "
            "assert len(module.registry.urlpatterns) == 1; "
            "assert module.urlpatterns[0]._django_api_versioning_registry_owner "
            "is module.registry; "
            "from django_api_versioning.registry import registry; "
            "assert registry.urlpatterns == []"
        )
        subprocess.run(
            [sys.executable, "-c", probe],
            cwd=repository_root,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    [
                        str(tmp_path),
                        str(repository_root),
                        os.environ.get("PYTHONPATH", ""),
                    ]
                ),
            },
            check=True,
            capture_output=True,
            text=True,
        )
        assert all(len(registry.urlpatterns) == 1 for registry in previous_registries)
    finally:
        sys.modules.pop(module_name, None)
        importlib.invalidate_caches()
        clear_url_caches()
