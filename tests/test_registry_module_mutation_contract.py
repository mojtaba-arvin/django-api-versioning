"""Mutation contracts for registry module initialization metadata."""

import importlib
import inspect
import subprocess
import sys
from pathlib import Path


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise import-time metadata and singleton initialization in test context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        # Reload executes the source while this test's coverage context is active.
        # This makes import-time compatibility assignments observable to mutmut,
        # unlike assertions against values initialized during test collection.
        # Execute the checked-out source bytes directly in the existing module
        # namespace. importlib.reload() may accept timestamp-valid bytecode after
        # Mutmut rewrites a same-path source file, leaving this import-time mutant
        # unobserved by the test process.
        source_path = Path(module.__file__).resolve()
        source_code = source_path.read_text(encoding="utf-8")
        exec(compile(source_code, str(source_path), "exec"), module.__dict__)
        reloaded = module
        expected_attributes = (
            "_django_api_versioning_source_version",
            "_django_api_versioning_route_version",
            "_django_api_versioning_logical_endpoint",
            "_django_api_versioning_router_owner",
            "_django_api_versioning_router_prefix",
            "_django_api_versioning_router_trailing_slash",
            "_django_api_versioning_registry_owner",
        )
        expected_mutating_methods = frozenset(
            {
                "clear",
                "remove",
                "register",
                "register_urlpattern",
                "register_endpoint_lifecycle",
            }
        )
        assert reloaded._PATTERN_STATE_ATTRIBUTES == expected_attributes
        assert reloaded._pattern_state_attributes() == expected_attributes
        assert reloaded._MUTATING_METHODS == expected_mutating_methods
        assert reloaded._registry_owner_attribute_name() == (
            "_django_api_versioning_registry_owner"
        )
        assert isinstance(reloaded.registry, reloaded.UrlRegistry)

        # A fresh interpreter is required for import-time mutations: reload can
        # retain loader/module state that does not faithfully exercise the
        # mutated checkout source. Run from the repository root so the child
        # resolves the checkout before any installed-package fallback.
        repository_root = Path(__file__).resolve().parents[1]
        probe = """
import importlib
from pathlib import Path

module = importlib.import_module("django_api_versioning.registry")
checkout = Path.cwd().resolve()
source = Path(module.__file__).resolve()
assert source.is_relative_to(checkout), (
    f"Expected checkout source under {checkout}, imported {source}"
)
expected_attributes = (
    "_django_api_versioning_source_version",
    "_django_api_versioning_route_version",
    "_django_api_versioning_logical_endpoint",
    "_django_api_versioning_router_owner",
    "_django_api_versioning_router_prefix",
    "_django_api_versioning_router_trailing_slash",
    "_django_api_versioning_registry_owner",
)
expected_mutating_methods = frozenset({
    "clear",
    "remove",
    "register",
    "register_urlpattern",
    "register_endpoint_lifecycle",
})
assert module._PATTERN_STATE_ATTRIBUTES == expected_attributes, (
    "Import-time pattern metadata must retain every transaction attribute"
)
assert module._MUTATING_METHODS == expected_mutating_methods, (
    "Every registry mutator must publish a committed snapshot"
)
assert isinstance(module.registry, module.UrlRegistry), (
    "Import-time initialization must create the default UrlRegistry singleton"
)
"""
        result = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=repository_root,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr or result.stdout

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
