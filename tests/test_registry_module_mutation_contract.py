"""Mutation contracts for registry module initialization metadata."""

import ast
import dis
import importlib
import inspect
import sys
from pathlib import Path


def test_registry_module_initialization_contract_is_executable_under_coverage():
    """Exercise import-time metadata and singleton initialization in test context."""
    module = importlib.import_module("django_api_versioning.registry")
    original_module_state = module.__dict__.copy()
    try:
        # Mutmut can preserve a timestamp-valid .pyc after changing source. Compile
        # the checked-out source directly so import-time mutations are observable.
        # mutmut 2.x may expose its active source through the imported
        # module, the checkout, or a temporary overlay. Inspect every
        # repository-local candidate and prefer the one whose initializer
        # actually reflects the active mutation, rather than relying on path
        # ordering (which can select an untouched checkout copy).
        test_root = Path(__file__).resolve().parents[1]
        search_roots = (Path.cwd(), test_root, *test_root.parents)
        candidates = []
        module_source = Path(module.__file__).resolve()
        if module_source.is_file():
            candidates.append(module_source)
        for root in search_roots:
            candidates.extend(
                (
                    root
                    / "mutants"
                    / "django_api_versioning"
                    / "registry"
                    / "__init__.py",
                    root / "django_api_versioning" / "registry" / "__init__.py",
                )
            )
        unique_candidates = tuple(
            dict.fromkeys(
                candidate.resolve() for candidate in candidates if candidate.is_file()
            )
        )
        checkout_source_path = (
            test_root / "django_api_versioning" / "registry" / "__init__.py"
        )

        def initializer_constructs_registry(candidate):
            candidate_tree = ast.parse(
                candidate.read_text(encoding="utf-8"), filename=str(candidate)
            )
            candidate_initializer = next(
                node
                for node in candidate_tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == "_initialize_default_registry"
            )
            return any(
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
                for statement in candidate_initializer.body
            )

        mutated_candidates = tuple(
            candidate
            for candidate in unique_candidates
            if not initializer_constructs_registry(candidate)
        )
        source_path = (
            mutated_candidates[0]
            if mutated_candidates
            else (
                module_source
                if module_source in unique_candidates
                else checkout_source_path
            )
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

        # The test suite may have imported the registry before mutmut applies
        # an import-time mutation. Evict the package and all its submodules,
        # then import it afresh through the active import path so the mutated
        # initializer is executed rather than reusing a cached module object.
        registry_module_name = "django_api_versioning.registry"
        package_module = sys.modules.get("django_api_versioning")
        had_package_attribute = package_module is not None and hasattr(
            package_module, "registry"
        )
        original_package_attribute = (
            getattr(package_module, "registry") if had_package_attribute else None
        )
        original_registry_module = sys.modules.pop(registry_module_name, None)
        try:
            # Keep the package and its sibling modules cached. Evicting the
            # entire package tree re-imports decorators and resolution while
            # this one test context is active, falsely attributing unrelated
            # import-time lines to this registry-only contract test. That
            # polluted mutmut's test selection for every downstream shard.
            fresh_module = importlib.import_module(registry_module_name)
            assert isinstance(fresh_module.registry, fresh_module.UrlRegistry)
        finally:
            sys.modules.pop(registry_module_name, None)
            if original_registry_module is not None:
                sys.modules[registry_module_name] = original_registry_module
            if package_module is not None:
                if had_package_attribute:
                    package_module.registry = original_package_attribute
                else:
                    package_module.__dict__.pop("registry", None)

    finally:
        # Restore exact objects seen by the rest of the test process without
        # re-importing the module and replacing the mutation-selected function.
        module.__dict__.clear()
        module.__dict__.update(original_module_state)
