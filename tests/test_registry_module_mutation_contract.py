"""Mutation contracts for registry module initialization metadata."""

import importlib
import inspect
import subprocess
import sys
from pathlib import Path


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

    # Import-time mutations must be exercised in a fresh interpreter. A reload
    # can retain module/loader state and does not prove that the mutated checkout
    # source creates the default singleton during its first import.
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
