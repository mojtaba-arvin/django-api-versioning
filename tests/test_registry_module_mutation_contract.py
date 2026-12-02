"""Mutation contracts for registry module initialization metadata."""

import ast
import dis
import importlib
import inspect
from pathlib import Path


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise import-time metadata and singleton initialization in test context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        # Mutmut can preserve a timestamp-valid .pyc after changing source. Compile
        # the checked-out source directly so import-time mutations are observable.
        # Mutmut operates on the repository checkout. The imported package can
        # resolve from an installed wheel/site-packages copy, which would hide
        # source mutations if module.__file__ were used here.
        # Resolve the source relative to this checked-out test file, never the
        # import location: CI may have an older installed wheel on sys.path.
        checkout_source_path = (
            Path(__file__).resolve().parents[1]
            / "django_api_versioning"
            / "registry"
            / "__init__.py"
        )
        # mutmut 2.x executes selected mutants from its overlay tree. The
        # checkout source remains unmodified while the campaign is running, so
        # compiling it would silently test the original implementation and let
        # an initializer mutant survive. Prefer the active overlay when present.
        repository_root = Path(__file__).resolve().parents[1]
        mutant_source_path = (
            repository_root
            / "mutants"
            / "django_api_versioning"
            / "registry"
            / "__init__.py"
        )
        source_path = (
            mutant_source_path if mutant_source_path.is_file() else checkout_source_path
        )
        source = source_path.read_text(encoding="utf-8")
        syntax_tree = ast.parse(source, filename=str(source_path))
        initializer = next(
            node
            for node in syntax_tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_initialize_default_registry"
        )
        assert any(
            isinstance(statement, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "registry"
                for target in statement.targets
            )
            and isinstance(statement.value, ast.Call)
            and isinstance(statement.value.func, ast.Name)
            and statement.value.func.id == "UrlRegistry"
            and not statement.value.args
            and not statement.value.keywords
            for statement in initializer.body
        ), "default registry initializer must assign a new UrlRegistry"

        namespace = {
            "__name__": module.__name__,
            "__package__": module.__package__,
            "__file__": str(source_path),
        }
        exec(compile(source, str(source_path), "exec"), namespace)
        assert isinstance(namespace["registry"], namespace["UrlRegistry"])

        # Execute the initializer compiled from the mutation-selected source in
        # this same namespace. Calling the already-imported module function can
        # accidentally exercise its pre-mutation object and let an initializer
        # mutant survive this test's coverage selection.
        namespace["registry"] = None
        initialized_from_source = namespace["_initialize_default_registry"]()
        assert initialized_from_source is namespace["registry"]
        assert isinstance(initialized_from_source, namespace["UrlRegistry"])

        # Do not reload this module: mutmut replaces the initializer in the
        # already-imported module object. Reloading here would restore the
        # unmutated source implementation and mask the mutation from the
        # coverage-selected test. Keep the existing function object and exercise
        # it directly below, in this test's own coverage context.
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
        assert reloaded._PATTERN_STATE_ATTRIBUTES == expected_attributes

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

        initializer_instructions = tuple(
            dis.get_instructions(reloaded._initialize_default_registry)
        )
        assert any(
            instruction.opname in {"LOAD_GLOBAL", "LOAD_NAME"}
            and instruction.argval == "UrlRegistry"
            for instruction in initializer_instructions
        ), "default registry initializer must construct UrlRegistry at runtime"

        reloaded.registry = None
        initialized = reloaded._initialize_default_registry()
        assert initialized is reloaded.registry
        assert isinstance(initialized, reloaded.UrlRegistry)
    finally:
        # Restore exact objects seen by the rest of the test process without
        # re-importing the module and replacing the mutation-selected function.
        module.__dict__.clear()
        module.__dict__.update(original_module_state)
