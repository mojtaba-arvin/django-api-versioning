"""Mutation contracts for registry module initialization metadata."""

import importlib
import inspect
import os
import subprocess
import sys
from pathlib import Path


def _execute_checkout_registry_source(module):
    """Compile the mutated checkout source, not a possibly installed package copy."""
    repository_root = Path(__file__).resolve().parents[1]
    source_path = (
        repository_root / "django_api_versioning" / "registry" / "__init__.py"
    )
    source = source_path.read_text(encoding="utf-8")
    exec(compile(source, str(source_path), "exec"), module.__dict__)
    return repository_root


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise import-time metadata and singleton initialization in test context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        # Mutmut patches the checkout source after pytest collection. Reload may
        # reuse a timestamp-valid pyc or an installed package path; compile the
        # exact checkout source so the mutated initializer executes in coverage.
        _execute_checkout_registry_source(module)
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

        module.registry = None
        module._initialize_default_registry()
        assert isinstance(module.registry, module.UrlRegistry)
    finally:
        module.__dict__.clear()
        module.__dict__.update(original_module_state)


def test_default_registry_initializer_recreates_missing_singleton():
    """Execute the checkout initializer itself in this test's mutation context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        repository_root = _execute_checkout_registry_source(module)
        module.registry = None
        module._initialize_default_registry()
        assert isinstance(module.registry, module.UrlRegistry)
        assert module.registry is not None

        # A fresh interpreter independently proves that import-time source and
        # the explicit initializer both recreate the compatibility singleton.
        script = """
import django_api_versioning.registry as module
module.registry = None
module._initialize_default_registry()
assert isinstance(module.registry, module.UrlRegistry)
"""
        environment = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(
                [
                    str(repository_root),
                    os.environ.get("PYTHONPATH", ""),
                ]
            ),
        }
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=repository_root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
    finally:
        module.__dict__.clear()
        module.__dict__.update(original_module_state)
