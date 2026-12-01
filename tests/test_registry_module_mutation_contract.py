"""Mutation contracts for registry module initialization metadata."""

import importlib


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise import-time metadata and singleton initialization in test context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        # Reload executes the source while this test's coverage context is active.
        # This makes import-time compatibility assignments observable to mutmut,
        # unlike assertions against values initialized during test collection.
        reloaded = importlib.reload(module)
        expected_attributes = (
            "_django_api_versioning_source_version",
            "_django_api_versioning_route_version",
            "_django_api_versioning_logical_endpoint",
            "_django_api_versioning_router_owner",
            "_django_api_versioning_router_prefix",
            "_django_api_versioning_router_trailing_slash",
            "_django_api_versioning_registry_owner",
        )
        assert reloaded._PATTERN_STATE_ATTRIBUTES == expected_attributes
        assert isinstance(reloaded.registry, reloaded.UrlRegistry)

        reloaded.registry = None
        reloaded._initialize_default_registry()
        assert isinstance(reloaded.registry, reloaded.UrlRegistry)
    finally:
        # Reloading a module rebinds its classes/functions. Restore the exact
        # objects seen by the rest of the test process to avoid cross-test drift.
        module.__dict__.clear()
        module.__dict__.update(original_module_state)
