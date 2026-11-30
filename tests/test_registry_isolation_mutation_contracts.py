"""Mutation contracts for exact registry ownership and resolver matching."""

from types import SimpleNamespace

from django.http import HttpResponse
from django.urls import path

from django_api_versioning.exceptions import VersioningError
from django_api_versioning.registry import UrlRegistry, _registry_owner_attribute_name


def _callback(request):
    return HttpResponse("ok")


def _registered_pattern(registry, *, name="route"):
    pattern = path("api/v2/items/", _callback, name=name)
    registry.register_urlpattern(
        pattern, source_version=2, route_version=2, logical_endpoint="items"
    )
    return pattern


def test_registry_owner_marker_uses_the_stable_private_attribute_name():
    registry = UrlRegistry()
    pattern = _registered_pattern(registry)

    assert _registry_owner_attribute_name() == "_django_api_versioning_registry_owner"
    assert pattern._django_api_versioning_registry_owner is registry


def test_resolver_match_requires_a_string_route_and_callback():
    registry = UrlRegistry()
    _registered_pattern(registry)

    missing_route = SimpleNamespace(
        tried=[[_registered_pattern(UrlRegistry())]],
        route=None,
        func=_callback,
        url_name="route",
    )
    missing_callback = SimpleNamespace(
        tried=[[_registered_pattern(UrlRegistry())]],
        route="api/v2/items/",
        func=None,
        url_name="route",
    )

    assert registry.for_resolver_match(missing_route) is None
    assert registry.for_resolver_match(missing_callback) is None


def test_resolver_match_ignores_empty_trace_chains():
    registry = UrlRegistry()
    pattern = _registered_pattern(registry)
    match = SimpleNamespace(
        tried=[[], [pattern]],
        route="api/v2/items/",
        func=_callback,
        url_name="route",
    )

    assert registry.for_resolver_match(match) is registry


def test_resolver_match_rejects_a_conflicting_url_name():
    registry = UrlRegistry()
    pattern = _registered_pattern(registry)
    match = SimpleNamespace(
        tried=[[pattern]],
        route="api/v2/items/",
        func=_callback,
        url_name="different",
    )

    assert registry.for_resolver_match(match) is None


def test_resolver_match_allows_an_unset_url_name_for_a_named_pattern():
    registry = UrlRegistry()
    pattern = _registered_pattern(registry)
    match = SimpleNamespace(
        tried=[[pattern]],
        route="api/v2/items/",
        func=_callback,
        url_name=None,
    )

    assert registry.for_resolver_match(match) is registry


def test_resolver_match_requires_callback_identity_even_when_name_matches():
    registry = UrlRegistry()
    pattern = _registered_pattern(registry)

    def other_callback(request):
        return HttpResponse("other")

    match = SimpleNamespace(
        tried=[[pattern]],
        route="api/v2/items/",
        func=other_callback,
        url_name="route",
    )

    assert registry.for_resolver_match(match) is None


def test_cross_registry_pattern_error_message_is_exact():
    first = UrlRegistry()
    second = UrlRegistry()
    pattern = path("api/v2/items/", _callback, name="items")
    first.register_urlpattern(pattern, route_version=2, logical_endpoint="items")

    try:
        second.register_urlpattern(pattern, route_version=2, logical_endpoint="items")
    except VersioningError as exc:
        assert str(exc) == (
            "A URLPattern instance cannot be registered with more than one UrlRegistry."
        )
    else:
        raise AssertionError("Expected cross-registry URLPattern ownership rejection")


def test_resolver_match_ignores_same_route_and_name_owned_by_other_callback():
    registry = UrlRegistry()
    other_registry = UrlRegistry()
    registered = _registered_pattern(registry)

    def other_callback(request):
        return HttpResponse("other")

    foreign = path("api/v2/items/", other_callback, name="route")
    other_registry.register_urlpattern(
        foreign, source_version=2, route_version=2, logical_endpoint="items"
    )
    match = SimpleNamespace(
        tried=[[registered], [foreign]],
        route="api/v2/items/",
        func=_callback,
        url_name="route",
    )

    assert registry.for_resolver_match(match) is registry


def test_transaction_rollback_clears_owner_markers_from_every_new_pattern():
    registry = UrlRegistry()
    patterns = [
        path("api/v2/first/", _callback, name="first"),
        path("api/v2/second/", _callback, name="second"),
    ]

    try:
        with registry.transaction():
            for pattern in patterns:
                registry.register_urlpattern(
                    pattern,
                    source_version=2,
                    route_version=2,
                    logical_endpoint=pattern.name,
                )
            raise RuntimeError("rollback both registrations")
    except RuntimeError as exc:
        assert str(exc) == "rollback both registrations"
    else:
        raise AssertionError("Expected transaction rollback")

    assert registry.urlpatterns == []
    assert all(
        not hasattr(pattern, UrlRegistry._REGISTRY_OWNER_ATTR) for pattern in patterns
    )
