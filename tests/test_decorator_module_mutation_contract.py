"""Mutation contracts for decorator module initialization and transactions."""

import importlib
from typing import Callable


def test_decorator_module_contract_is_executable_under_coverage():
    """Exercise import-time aliases, type metadata, and transactional wrappers."""
    module = importlib.import_module("django_api_versioning.decorators")
    original_module_state = module.__dict__.copy()
    try:
        # Reload only decorators while its dependencies remain cached. This
        # attributes decorator-definition lines to this focused test without
        # re-importing the package tree or polluting unrelated mutation shards.
        reloaded = importlib.reload(module)

        assert reloaded.registry is reloaded.default_registry
        assert reloaded.ViewT.__name__ == "ViewT"
        assert reloaded.ViewT.__bound__ is Callable

        for function_name in (
            "_register_endpoint_view",
            "set_endpoint_lifecycle",
            "remove_endpoint",
        ):
            function = getattr(reloaded, function_name)
            assert callable(function)
            assert callable(function.__wrapped__)

    finally:
        # Restore the module namespace for tests that imported its public
        # functions before this isolated mutation contract ran.
        module.__dict__.clear()
        module.__dict__.update(original_module_state)
