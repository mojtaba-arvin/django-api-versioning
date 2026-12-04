"""Mutation contracts for registry module initialization metadata."""

import importlib
import inspect


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise the loaded initializer directly so mutmut's patch remains active."""
    module = importlib.import_module("django_api_versioning.registry")
    expected_attributes = (
        "_django_api_versioning_source_version",
        "_django_api_versioning_route_version",
        "_django_api_versioning_logical_endpoint",
        "_django_api_versioning_router_owner",
        "_django_api_versioning_router_prefix",
        "_django_api_versioning_router_trailing_slash",
        "_django_api_versioning_registry_owner",
    )
    assert module._PATTERN_STATE_ATTRIBUTES == expected_attributes
    assert isinstance(module.registry, module.UrlRegistry)
    assert module.InvalidVersionError is module._exceptions.InvalidVersionError
    assert module.VersionRangeError is module._exceptions.VersionRangeError
    assert module.VersionTypeError is module._exceptions.VersionTypeError
    assert module._MISSING_ATTRIBUTE is not None
    assert module._MISSING_ATTRIBUTE is not module._registry_owner_attribute_name()
    assert (
        inspect.signature(module._optional_operation_action)
        .parameters["allow_unmapped_method"]
        .default
        is False
    )
    assert isinstance(
        inspect.getattr_static(module.UrlRegistry, "current_snapshot"),
        property,
    )

    original_registry = module.registry
    try:
        module.registry = None
        module._initialize_default_registry()
        assert isinstance(module.registry, module.UrlRegistry)
    finally:
        module.registry = original_registry


def test_default_registry_initializer_recreates_missing_singleton():
    """A missing compatibility singleton is recreated by the loaded initializer."""
    module = importlib.import_module("django_api_versioning.registry")
    original_registry = module.registry
    try:
        module.registry = None
        module._initialize_default_registry()
        assert isinstance(module.registry, module.UrlRegistry)
        assert module.registry is not None
    finally:
        module.registry = original_registry


def test_module_reload_recreates_default_registry_and_pattern_alias():
    """Execute module-level initialization under mutation coverage."""
    module = importlib.import_module("django_api_versioning.registry")
    original_namespace = module.__dict__.copy()
    try:
        importlib.reload(module)
        assert isinstance(module.registry, module.UrlRegistry)
        assert module._PATTERN_STATE_ATTRIBUTES == module._pattern_state_attributes()
        assert module.InvalidVersionError is module._exceptions.InvalidVersionError
        assert module.VersionRangeError is module._exceptions.VersionRangeError
        assert module.VersionTypeError is module._exceptions.VersionTypeError
        assert module._MISSING_ATTRIBUTE is not None
        assert module._MISSING_ATTRIBUTE is not module._registry_owner_attribute_name()
        assert (
            inspect.signature(module._optional_operation_action)
            .parameters["allow_unmapped_method"]
            .default
            is False
        )
        assert isinstance(
            inspect.getattr_static(module.UrlRegistry, "current_snapshot"),
            property,
        )
    finally:
        module.__dict__.clear()
        module.__dict__.update(original_namespace)
