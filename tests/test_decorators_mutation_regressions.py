"""Mutation-sensitive rollback and validation contracts for decorators."""

from contextlib import contextmanager

import pytest

from django_api_versioning.decorators import (
    _app_name_prefix,
    _register_endpoint_view,
    _registry_transaction,
    set_endpoint_lifecycle,
)
from django_api_versioning.exceptions import VersioningError
from django_api_versioning.registry import registry


def test_registry_transaction_enters_and_exits_even_when_wrapped_function_raises(
    monkeypatch,
):
    events = []

    @contextmanager
    def transaction():
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")

    monkeypatch.setattr(registry, "transaction", transaction)

    @_registry_transaction
    def operation(value):
        events.append(("call", value))
        raise LookupError("sentinel failure")

    with pytest.raises(LookupError, match="sentinel failure"):
        operation(7)

    assert events == ["enter", ("call", 7), "exit"]


@pytest.mark.parametrize(
    ("app_name", "expected"),
    [
        (None, ""),
        ("", ""),
        ("accounts", "accounts/"),
        ("billing/internal", "billing/internal/"),
    ],
)
def test_app_name_prefix_normalizes_only_the_valid_relative_prefix(app_name, expected):
    assert _app_name_prefix(app_name) == expected


@pytest.mark.parametrize(
    "app_name", [" ", " accounts", "accounts ", "/accounts", "accounts/"]
)
def test_app_name_prefix_rejects_whitespace_and_empty_segments(app_name):
    with pytest.raises(VersioningError):
        _app_name_prefix(app_name)


@pytest.mark.parametrize(
    "app_name", [".", "..", "accounts/./users", "accounts/../users"]
)
def test_app_name_prefix_rejects_dot_segments(app_name):
    with pytest.raises(VersioningError):
        _app_name_prefix(app_name)


def test_register_endpoint_view_restores_state_after_late_failure(
    monkeypatch,
):
    def existing_view(request):
        return None

    def new_view(request):
        return None

    registry.register(
        "api/v1/previous/",
        existing_view,
        source_version=1,
        route_version=1,
        logical_endpoint="previous",
    )
    registry.remove("previous", from_version=1)

    attribute = registry._LOGICAL_ENDPOINT_ATTR
    setattr(new_view, attribute, "pre-existing-value")
    original_patterns = list(registry.urlpatterns)
    original_removed = dict(registry._removed_patterns)
    original_register = registry.register
    calls = 0

    def fail_after_first_route(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("late route registration failure")
        return original_register(*args, **kwargs)

    monkeypatch.setattr(registry, "register", fail_after_first_route)

    with pytest.raises(RuntimeError, match="late route registration failure"):
        _register_endpoint_view(
            new_view,
            "new-resource/",
            1,
            None,
            None,
            None,
        )

    assert calls == 2
    assert len(registry.urlpatterns) == len(original_patterns)
    assert all(
        actual is expected
        for actual, expected in zip(registry.urlpatterns, original_patterns)
    )
    assert registry._removed_patterns == original_removed
    assert getattr(new_view, attribute) == "pre-existing-value"


@pytest.mark.parametrize(
    "app_name", ["accounts%2Fadmin", "accounts?next=admin", "accounts%"]
)
def test_app_name_prefix_delegates_url_safety_validation(app_name):
    with pytest.raises(VersioningError):
        _app_name_prefix(app_name)


def test_register_endpoint_view_restores_replaced_tombstone_after_late_failure(
    monkeypatch,
):
    def previous_view(request):
        return None

    def replacement_view(request):
        return None

    registry.register(
        "api/v1/replaced-resource/",
        previous_view,
        source_version=1,
        route_version=1,
        logical_endpoint="replaced-resource/",
    )
    registry.remove("replaced-resource/", from_version=1)
    original_removed = dict(registry._removed_patterns)
    original_register = registry.register
    calls = 0

    def fail_on_second_route(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("late registration failure")
        return original_register(*args, **kwargs)

    monkeypatch.setattr(registry, "register", fail_on_second_route)

    with pytest.raises(RuntimeError, match="late registration failure"):
        _register_endpoint_view(
            replacement_view,
            "replaced-resource/",
            1,
            None,
            None,
            None,
        )

    assert calls == 2
    assert registry.urlpatterns == []
    assert registry._removed_patterns == original_removed


def test_register_endpoint_view_removes_attribute_it_introduced_when_registration_fails(
    monkeypatch,
):
    def view(request):
        return None

    attribute = registry._LOGICAL_ENDPOINT_ATTR
    assert attribute not in view.__dict__
    original_register = registry.register

    def fail_registration(*args, **kwargs):
        original_register(*args, **kwargs)
        raise RuntimeError("registration failed")

    monkeypatch.setattr(registry, "register", fail_registration)

    with pytest.raises(RuntimeError, match="registration failed"):
        _register_endpoint_view(view, "new-resource/", None, [1], None, None)

    assert attribute not in view.__dict__
    assert registry.urlpatterns == []


def test_set_endpoint_lifecycle_restores_all_methods_after_late_conflict(monkeypatch):
    original = registry.register_endpoint_lifecycle
    calls = []

    def fail_on_second_method(*args, **kwargs):
        calls.append(kwargs.get("method"))
        if len(calls) == 2:
            raise RuntimeError("second method rejected")
        return original(*args, **kwargs)

    monkeypatch.setattr(registry, "register_endpoint_lifecycle", fail_on_second_method)
    before = dict(registry._endpoint_lifecycle)

    with pytest.raises(RuntimeError, match="second method rejected"):
        set_endpoint_lifecycle(
            "payments",
            version=2,
            methods=["GET", "POST"],
            deprecated_at="2027-01-01T00:00:00Z",
        )

    assert calls == ["GET", "POST"]
    assert registry._endpoint_lifecycle == before


def test_register_endpoint_view_preserves_class_attribute_when_callback_has_cls(
    monkeypatch,
):
    class ViewClass:
        pass

    def callback(request):
        return None

    callback.cls = ViewClass
    attribute = registry._LOGICAL_ENDPOINT_ATTR
    setattr(ViewClass, attribute, "class-before")
    setattr(callback, attribute, "callback-before")

    original_register = registry.register

    def fail_registration(*args, **kwargs):
        original_register(*args, **kwargs)
        raise RuntimeError("forced failure")

    monkeypatch.setattr(registry, "register", fail_registration)

    with pytest.raises(RuntimeError, match="forced failure"):
        _register_endpoint_view(callback, "class-endpoint/", None, [1], None, None)

    assert getattr(callback, attribute) == "callback-before"
    assert getattr(ViewClass, attribute) == "class-before"
    assert registry.urlpatterns == []


def test_decorators_module_registry_alias_preserves_default_registry_identity():
    import django_api_versioning.decorators as decorators_module
    from django_api_versioning.registry import registry as default_registry

    assert decorators_module.registry is default_registry


def test_registry_transaction_uses_public_registry_keyword(monkeypatch):
    from django_api_versioning.registry import UrlRegistry

    custom = UrlRegistry()
    events = []
    original_transaction = custom.transaction

    @contextmanager
    def tracked_transaction():
        events.append("enter")
        try:
            with original_transaction():
                yield
        finally:
            events.append("exit")

    monkeypatch.setattr(custom, "transaction", tracked_transaction)

    set_endpoint_lifecycle(
        "custom-endpoint/",
        version=2,
        deprecated_at="2030-01-01T00:00:00Z",
        registry=custom,
    )

    assert events == ["enter", "exit"]
    assert custom._endpoint_lifecycle


def test_registry_transaction_uses_registry_instance_keyword(monkeypatch):
    from django_api_versioning.registry import UrlRegistry

    custom = UrlRegistry()
    events = []
    original_transaction = custom.transaction

    @contextmanager
    def tracked_transaction():
        events.append("enter")
        try:
            with original_transaction():
                yield
        finally:
            events.append("exit")

    monkeypatch.setattr(custom, "transaction", tracked_transaction)

    def view(request):
        return None

    _register_endpoint_view(
        view,
        "custom-resource/",
        None,
        [1],
        None,
        None,
        registry_instance=custom,
    )

    assert events == ["enter", "exit"]
    assert custom.urlpatterns


def test_registry_transaction_rolls_back_only_new_owned_pattern_metadata(
    monkeypatch,
):
    from django_api_versioning.registry import UrlRegistry

    custom = UrlRegistry()
    foreign = UrlRegistry()

    def existing_view(request):
        return None

    def removed_view(request):
        return None

    def foreign_view(request):
        return None

    def new_view(request):
        return None

    custom.register(
        "api/v1/existing/",
        existing_view,
        source_version=1,
        route_version=1,
        logical_endpoint="existing",
    )
    custom.register(
        "api/v1/removed/",
        removed_view,
        source_version=1,
        route_version=1,
        logical_endpoint="removed",
    )
    custom.remove("removed", from_version=1)
    previous_active = custom.urlpatterns[0]
    previous_removed = next(iter(custom._removed_patterns.values()))

    foreign.register(
        "foreign/",
        foreign_view,
        source_version=1,
        route_version=1,
        logical_endpoint="foreign",
    )
    foreign_pattern = foreign.urlpatterns[0]

    original_create_pattern = custom._create_pattern
    created_patterns = []
    calls = 0

    def fail_after_first_route(
        route,
        view,
        name=None,
        source_version=None,
        route_version=None,
        logical_endpoint=None,
    ):
        nonlocal calls
        calls += 1
        if calls == 2:
            custom.urlpatterns.append(foreign_pattern)
            raise RuntimeError("late custom-registry registration failure")

        pattern = original_create_pattern(route, view, name)
        setattr(pattern, custom._SOURCE_VERSION_ATTR, source_version)
        setattr(pattern, custom._ROUTE_VERSION_ATTR, route_version)
        setattr(pattern, custom._LOGICAL_ENDPOINT_ATTR, logical_endpoint)
        setattr(pattern, custom._REGISTRY_OWNER_ATTR, custom)
        custom.urlpatterns.append(pattern)
        created_patterns.append(pattern)

    monkeypatch.setattr(custom, "register", fail_after_first_route)

    with pytest.raises(
        RuntimeError, match="late custom-registry registration failure"
    ):
        _register_endpoint_view.__wrapped__(
            new_view,
            "new-resource/",
            None,
            [1, 2],
            None,
            None,
            registry_instance=custom,
        )

    owner_attribute = custom._REGISTRY_OWNER_ATTR
    assert calls == 2
    assert custom.urlpatterns == [previous_active]
    assert list(custom._removed_patterns.values()) == [previous_removed]
    assert getattr(previous_active, owner_attribute) is custom
    assert getattr(previous_removed, owner_attribute) is custom
    assert len(created_patterns) == 1
    assert not hasattr(created_patterns[0], owner_attribute)
    assert getattr(foreign_pattern, owner_attribute) is foreign
    assert foreign_pattern not in custom.urlpatterns
