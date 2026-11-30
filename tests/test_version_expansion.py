import ast
from pathlib import Path

import pytest
from django.http import HttpResponse
from rest_framework import viewsets
from rest_framework.response import Response

from django_api_versioning.decorators import endpoint
from django_api_versioning.exceptions import VersionRangeError, VersionTypeError
from django_api_versioning.registry import registry
from django_api_versioning.routers import VersionedRouter
from django_api_versioning.settings import api_settings
from django_api_versioning.version_expansion import expand_version_declarations


@pytest.mark.parametrize(
    ("version", "versions", "expected", "skipped"),
    [
        (2, None, [(2, 2), (3, 2), (4, 2)], []),
        (None, [1, 3], [(3, 3)], [1]),
        (None, None, [(None, None)], []),
        (1, None, [], [1]),
        (4, None, [(4, 4)], []),
    ],
)
def test_pure_expansion_contract(version, versions, expected, skipped):
    assert expand_version_declarations(version, versions, 2, 4) == (
        expected,
        skipped,
    )


def test_expansion_module_has_no_framework_or_adapter_imports():
    source = Path("django_api_versioning/version_expansion.py").read_text()
    tree = ast.parse(source)
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported.update(
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    )
    assert imported <= {"collections.abc"}


@pytest.mark.parametrize(
    ("version", "versions", "expected"),
    [
        (2, None, {(2, 2), (3, 2), (4, 2)}),
        (None, [1, 3], {(3, 3)}),
        (None, None, {(None, None)}),
        (1, None, set()),
        (4, None, {(4, 4)}),
    ],
)
@pytest.mark.parametrize("adapter", ["decorator", "router"])
def test_both_adapters_follow_the_same_expansion_contract(
    monkeypatch, version, versions, expected, adapter
):
    monkeypatch.setattr(api_settings, "API_MIN_VERSION", 2)
    monkeypatch.setattr(api_settings, "API_MAX_VERSION", 4)

    class SampleViewSet(viewsets.ViewSet):
        def list(self, request):
            return Response([])

    if adapter == "decorator":

        def sample(request):
            return HttpResponse()

        endpoint("sample", version=version, versions=versions)(sample)
    else:
        router = VersionedRouter()
        router.register(
            "sample",
            SampleViewSet,
            basename="sample",
            version=version,
            versions=versions,
        )

    actual = {
        (
            getattr(pattern, registry._ROUTE_VERSION_ATTR, None),
            getattr(pattern, registry._SOURCE_VERSION_ATTR, None),
        )
        for pattern in registry.urlpatterns
    }
    assert actual == expected


@pytest.mark.parametrize("adapter", ["decorator", "router"])
@pytest.mark.parametrize(
    ("version", "versions", "error", "message"),
    [
        (True, None, VersionTypeError, "Version must be an integer"),
        ("2", None, VersionTypeError, "Version must be an integer"),
        (None, [2, True], VersionTypeError, "Version must be an integer"),
        (None, [2, 2], VersionRangeError, "must not contain duplicates"),
        (2, [3], VersionRangeError, "Use either"),
    ],
)
def test_adapters_keep_validation_at_their_boundary(
    adapter, version, versions, error, message
):
    class SampleViewSet(viewsets.ViewSet):
        def list(self, request):
            return Response([])

    with pytest.raises(error, match=message):
        if adapter == "decorator":

            def sample(request):
                return HttpResponse()

            endpoint("sample", version=version, versions=versions)(sample)
        else:
            VersionedRouter().register(
                "sample",
                SampleViewSet,
                basename="sample",
                version=version,
                versions=versions,
            )
