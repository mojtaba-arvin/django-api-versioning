"""Mutation contracts for registry module initialization metadata."""

import importlib
import inspect
import subprocess
import sys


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

        # Keep every compatibility and runtime contract in this single test's
        # coverage context: mutmut selects this test for import-time mutants.
        assert reloaded.InvalidVersionError is reloaded._exceptions.InvalidVersionError
        assert reloaded.VersionRangeError is reloaded._exceptions.VersionRangeError
        assert reloaded.VersionTypeError is reloaded._exceptions.VersionTypeError
        assert reloaded._MISSING_ATTRIBUTE is not None
        assert (
            reloaded._MISSING_ATTRIBUTE is not reloaded._registry_owner_attribute_name()
        )
        assert (
            inspect.signature(reloaded._optional_operation_action)
            .parameters["allow_unmapped_method"]
            .default
            is False
        )
        assert isinstance(
            inspect.getattr_static(reloaded.UrlRegistry, "current_snapshot"),
            property,
        )

        reloaded.registry = None
        reloaded._initialize_default_registry()
        assert isinstance(reloaded.registry, reloaded.UrlRegistry)
    finally:
        # Reloading a module rebinds its classes/functions. Restore the exact
        # objects seen by the rest of the test process to avoid cross-test drift.
        module.__dict__.clear()
        module.__dict__.update(original_module_state)


def test_default_registry_initializer_recreates_missing_singleton():
    """Execute the initializer itself in this test's mutation coverage context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_registry = module.registry
    try:
        module.registry = None
        module._initialize_default_registry()
        assert isinstance(module.registry, module.UrlRegistry)
        assert module.registry is not None

        # Mutmut can keep the test process's pre-imported module object alive
        # while applying a source mutant. A fresh interpreter proves the
        # initializer loaded from the mutated source is exercised as well.
        script = (
            "import django_api_versioning.registry as module\\n"
            "module.registry = None\\n"
            "module._initialize_default_registry()\\n"
            "assert isinstance(module.registry, module.UrlRegistry)\\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=".",
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
    finally:
        module.registry = original_registry
