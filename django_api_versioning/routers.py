"""Version-aware integration for Django REST Framework ViewSets.

This module is optional: importing the core package does not require DRF.
"""

import logging
from collections import defaultdict
from collections.abc import Mapping
from functools import wraps
from typing import Any

from django.urls import URLPattern, URLResolver, include, path

from .exceptions import (
    InvalidVersionError,
    VersioningError,
    VersionRangeError,
    VersionTypeError,
)
from .registry import UrlRegistry
from .registry import registry as default_registry
from .registry.resolution import OPERATION_ACTION_RESOLVER_ATTR
from .registry.router import resolve_drf_operation_action
from .reverse import format_negotiated_url
from .settings import api_settings
from .version_expansion import expand_version_declarations

# Backwards-compatible module attribute used by existing integrations and tests.
registry = default_registry

try:
    from rest_framework.exceptions import NotFound
    from rest_framework.versioning import NamespaceVersioning
except ImportError as exc:  # pragma: no cover - exercised without optional DRF
    raise ImportError(
        "VersionedRouter requires Django REST Framework. Install a DRF release "
        "compatible with your Django version; see the package compatibility "
        "matrix."
    ) from exc

RoutePattern = URLPattern | URLResolver
VersionRange = int | None
VersionDeclaration = tuple[VersionRange, VersionRange]


logger = logging.getLogger(__name__)


def _registry_transaction(function):
    """Serialize multi-route router mutations against other registrations."""

    @wraps(function)
    def wrapper(*args, **kwargs):
        instance = args[0] if args else None
        selected_registry = getattr(instance, "registry", default_registry)
        with selected_registry.transaction():
            return function(*args, **kwargs)

    return wrapper


_ROUTE_VERSION_ATTR = default_registry._ROUTE_VERSION_ATTR


class VersionedRouter:
    """Register DRF ViewSets as versioned, independently inherited route sets.

    Each declaration is expanded into the concrete versions it covers. The
    package registry resolves collisions per generated URLPattern, so a custom
    action that is absent from a newer ViewSet remains inherited from the
    earlier declaration.
    """

    def __init__(
        self,
        trailing_slash: bool = True,
        use_regex_path: bool = True,
        app_name: str = "django_api_versioning",
        *,
        registry: UrlRegistry | None = None,
    ) -> None:
        if not isinstance(app_name, str) or not app_name.strip():
            raise VersioningError("app_name must be a non-empty string.")
        if not isinstance(trailing_slash, bool):
            raise TypeError("trailing_slash must be a bool.")
        if not isinstance(use_regex_path, bool):
            raise TypeError("use_regex_path must be a bool.")
        if registry is not None and not isinstance(registry, UrlRegistry):
            raise TypeError("registry must be a UrlRegistry instance or None.")

        self.registry = registry or default_registry
        self.trailing_slash = trailing_slash
        self.use_regex_path = use_regex_path
        self.app_name = app_name
        self._registry_owner = object()
        self._route_keys: set[str] = set()
        self._basenames: dict[str, str] = {}
        self._basename_prefixes: dict[str, str] = {}

    @_registry_transaction
    def register(
        self,
        prefix: str,
        viewset: type,
        basename: str | None = None,
        *,
        version: int | None = None,
        versions: list[int] | None = None,
    ) -> None:
        """Register a ViewSet for a version segment or an explicit version set.

        version=N registers the ViewSet from N through API_MAX_VERSION.
        versions=[...] registers only the listed concrete versions.
        Omitting both creates an unversioned route set.
        """
        if not isinstance(prefix, str):
            raise TypeError("prefix must be a string.")
        if not prefix or prefix.startswith("/") or prefix.endswith("/"):
            raise VersioningError(
                "prefix must be a non-empty relative path without leading "
                "or trailing '/'."
            )
        if not self.use_regex_path:
            api_settings._validate_url_prefix(prefix, "prefix")
        if version is not None and versions is not None:
            raise VersionRangeError("Use either 'version' or 'versions', not both.")
        if versions is not None and not isinstance(versions, list):
            raise VersionTypeError("'versions' must be a list of integers.")

        if version is not None:
            self._validate_version(version)
        if versions is not None:
            for declared_version in versions:
                self._validate_version(declared_version)
            if len(set(versions)) != len(versions):
                raise VersionRangeError("'versions' must not contain duplicates.")

        declarations, below_minimum = expand_version_declarations(
            version,
            versions,
            api_settings.API_MIN_VERSION,
            api_settings.API_MAX_VERSION,
        )
        if version is not None and below_minimum:
            logger.warning(
                "ViewSet prefix %r starts at version %d, below "
                "API_MIN_VERSION %d. No routes will be registered.",
                prefix,
                version,
                api_settings.API_MIN_VERSION,
            )
            return
        for skipped_version in below_minimum:
            logger.warning(
                "ViewSet prefix %r includes version %d, below "
                "API_MIN_VERSION %d. Skipping this version.",
                prefix,
                skipped_version,
                api_settings.API_MIN_VERSION,
            )

        # A logical registration may expand into several concrete versions.
        # Treat the expansion as one transaction: a collision in a later
        # version must not leave earlier routes or router bookkeeping behind.
        route_keys = set(self._route_keys)
        basenames = dict(self._basenames)
        basename_prefixes = dict(self._basename_prefixes)

        try:
            for route_version, source_version in declarations:
                self._register_version(
                    prefix=prefix,
                    viewset=viewset,
                    basename=basename,
                    source_version=source_version,
                    route_version=route_version,
                )
        except Exception:
            self._route_keys.clear()
            self._route_keys.update(route_keys)
            self._basenames.clear()
            self._basenames.update(basenames)
            self._basename_prefixes.clear()
            self._basename_prefixes.update(basename_prefixes)
            raise

    @_registry_transaction
    def remove(self, prefix: str, route_name: str, *, from_version: int) -> None:
        """Remove one logical DRF route from a concrete version onward.

        route_name is the URL name generated from the registration basename
        and action (for example, "order-archive"), not a regex pattern.
        """
        if not isinstance(prefix, str):
            raise TypeError("prefix must be a string.")
        if not prefix or prefix.startswith("/") or prefix.endswith("/"):
            raise VersioningError(
                "prefix must be a non-empty relative path without leading "
                "or trailing '/'."
            )
        if not isinstance(route_name, str):
            raise TypeError("route_name must be a string.")
        if not route_name:
            raise VersioningError("route_name must be a non-empty string.")
        # Validate before comparing against registered route versions. Otherwise
        # malformed values can raise incidental TypeError or mask the intended
        # VersionTypeError with an ownership error.
        self._validate_version(from_version)
        if from_version < api_settings.API_MIN_VERSION:
            raise VersionRangeError(
                f"Removal version {from_version} is below API_MIN_VERSION "
                f"{api_settings.API_MIN_VERSION}."
            )
        logical_endpoint = f"{prefix}:{route_name}"

        def _matches_generated_prefix(pattern: URLPattern) -> bool:
            route_version = getattr(pattern, self.registry._ROUTE_VERSION_ATTR, None)
            expected_prefix = (
                f"{api_settings.API_BASE_PATH.format(version=route_version)}{prefix}"
                if route_version is not None
                else prefix
            )
            registered_prefix = getattr(
                pattern, self.registry._ROUTER_PREFIX_ATTR, None
            )
            return registered_prefix == expected_prefix

        affected_foreign_routes = [
            pattern
            for pattern in self.registry.urlpatterns
            if getattr(pattern, self.registry._LOGICAL_ENDPOINT_ATTR, None)
            == logical_endpoint
            and getattr(pattern, self.registry._ROUTE_VERSION_ATTR, None) is not None
            and getattr(pattern, self.registry._ROUTE_VERSION_ATTR) >= from_version
            and getattr(pattern, self.registry._SOURCE_VERSION_ATTR, None) is not None
            and getattr(pattern, self.registry._SOURCE_VERSION_ATTR) <= from_version
            # A router removal only affects its own generated route identity.
            # Other routers may intentionally expose the same logical endpoint
            # with a different trailing-slash policy.
            and _matches_generated_prefix(pattern)
            and getattr(pattern, self.registry._ROUTER_TRAILING_SLASH_ATTR, None)
            == bool(self.trailing_slash)
            and getattr(pattern, self.registry._ROUTER_OWNER_ATTR, None)
            is not self._registry_owner
        ]
        if affected_foreign_routes:
            raise VersioningError(
                f"Cannot remove {logical_endpoint!r} from version {from_version}: "
                "matching routes are owned by another VersionedRouter instance."
            )

        owned_routes = [
            pattern
            for pattern in self.registry.urlpatterns
            if getattr(pattern, self.registry._LOGICAL_ENDPOINT_ATTR, None)
            == logical_endpoint
            and getattr(pattern, self.registry._ROUTER_OWNER_ATTR, None)
            is self._registry_owner
        ]
        has_owned_tombstone = self.registry._has_removed_route(
            logical_endpoint,
            owner=self._registry_owner,
        )
        if not owned_routes and not has_owned_tombstone:
            raise VersioningError(
                f"Router does not own an active route for {logical_endpoint!r}."
            )

        self.registry.remove(logical_endpoint, from_version, owner=self._registry_owner)

    @_registry_transaction
    def set_lifecycle(
        self,
        prefix: str,
        route_name: str,
        *,
        version: int,
        action: str | None = None,
        methods: list[str] | None = None,
        deprecated_at: str | None = None,
        sunset: str | None = None,
        replacement_version: int | None = None,
        migration_url: str | None = None,
        migration_summary: str | None = None,
    ) -> None:
        """Declare lifecycle and optional migration metadata for one DRF route version.

        ``action`` scopes the declaration to a ViewSet action. ``methods``
        optionally narrows it to HTTP methods; each method is resolved through
        the router's action map before the declaration is stored.
        """
        if (
            not isinstance(prefix, str)
            or not prefix
            or prefix.startswith("/")
            or prefix.endswith("/")
        ):
            raise VersioningError(
                "prefix must be a non-empty relative path without leading or "
                "trailing '/'."
            )
        if not isinstance(route_name, str) or not route_name:
            raise VersioningError("route_name must be a non-empty string.")
        self._validate_version(version)
        if version < api_settings.API_MIN_VERSION:
            raise VersionRangeError(
                f"Lifecycle version {version} is below API_MIN_VERSION "
                f"{api_settings.API_MIN_VERSION}."
            )

        logical_endpoint = f"{prefix}:{route_name}"
        matches = [
            pattern
            for pattern in self.registry.urlpatterns
            if str(pattern.pattern) in self._route_keys
            and getattr(pattern, self.registry._ROUTER_OWNER_ATTR, None)
            is self._registry_owner
            and getattr(pattern, self.registry._LOGICAL_ENDPOINT_ATTR, None)
            == logical_endpoint
            and getattr(pattern, _ROUTE_VERSION_ATTR, None) == version
        ]
        if len(matches) != 1:
            raise VersioningError(
                f"Expected one registered route for {logical_endpoint!r} "
                f"in version {version}; found {len(matches)}."
            )

        actions = getattr(matches[0].callback, "actions", None)
        if not isinstance(actions, Mapping):
            raise VersioningError(
                f"Route {logical_endpoint!r} does not expose a DRF action map."
            )

        normalized_action = None
        if action is not None:
            if not isinstance(action, str) or not action.strip():
                raise VersioningError("action must be a non-empty string.")
            normalized_action = action.strip()
            if normalized_action not in actions.values():
                raise VersioningError(
                    f"Action {normalized_action!r} is not registered for "
                    f"{logical_endpoint!r}."
                )

        if methods is None:
            self.registry.register_endpoint_lifecycle(
                logical_endpoint,
                version,
                action=normalized_action,
                deprecated_at=deprecated_at,
                sunset=sunset,
                replacement_version=replacement_version,
                migration_url=migration_url,
                migration_summary=migration_summary,
                owner=self._registry_owner,
            )
            return

        registrations = self._resolve_lifecycle_methods(
            methods,
            actions,
            normalized_action,
            logical_endpoint,
        )
        self._register_lifecycle_methods(
            logical_endpoint,
            version,
            registrations,
            deprecated_at,
            sunset,
            replacement_version,
            migration_url,
            migration_summary,
            self._registry_owner,
        )

    @staticmethod
    def _resolve_lifecycle_methods(
        methods: list[str],
        actions: Mapping,
        normalized_action: str | None,
        logical_endpoint: str,
    ) -> list[tuple[str, str]]:
        if not isinstance(methods, list) or not methods:
            raise VersioningError("methods must be a non-empty list of HTTP methods.")
        normalized_methods = [
            method.strip().upper() if isinstance(method, str) else method
            for method in methods
        ]
        if any(
            not isinstance(method, str) or not method for method in normalized_methods
        ):
            raise VersioningError("methods must contain non-empty HTTP method strings.")
        if len(set(normalized_methods)) != len(normalized_methods):
            raise VersioningError("methods must not contain duplicates.")

        registrations = []
        for method in normalized_methods:
            mapped_action = actions.get(method.lower())
            if mapped_action is None and method == "HEAD":
                mapped_action = actions.get("get")
            if not isinstance(mapped_action, str) or not mapped_action:
                raise VersioningError(
                    f"HTTP method {method!r} is not registered for "
                    f"{logical_endpoint!r}."
                )
            if normalized_action is not None and mapped_action != normalized_action:
                raise VersioningError(
                    f"HTTP method {method!r} maps to action {mapped_action!r}, "
                    f"not {normalized_action!r}."
                )
            registrations.append((method, mapped_action))
        return registrations

    def _register_lifecycle_methods(
        self,
        logical_endpoint: str,
        version: int,
        registrations: list[tuple[str, str]],
        deprecated_at: str | None,
        sunset: str | None,
        replacement_version: int | None = None,
        migration_url: str | None = None,
        migration_summary: str | None = None,
        owner: object | None = None,
    ) -> None:
        # The enclosing registry transaction makes the whole declaration atomic.
        for method, mapped_action in registrations:
            self.registry.register_endpoint_lifecycle(
                logical_endpoint,
                version,
                method=method,
                action=mapped_action,
                deprecated_at=deprecated_at,
                sunset=sunset,
                replacement_version=replacement_version,
                migration_url=migration_url,
                migration_summary=migration_summary,
                owner=owner,
            )

    @staticmethod
    def _validate_version(version: int) -> None:
        if isinstance(version, bool) or not isinstance(version, int):
            raise VersionTypeError("Version must be an integer.")
        if version < 0:
            raise VersionRangeError("Version must be a non-negative API version.")
        if version > api_settings.API_MAX_VERSION:
            raise InvalidVersionError(
                f"Version {version} is above the maximum allowed version "
                f"{api_settings.API_MAX_VERSION}."
            )

    def _register_version(
        self,
        prefix: str,
        viewset: type,
        basename: str | None,
        source_version: int | None,
        route_version: int | None,
    ) -> None:
        # Import lazily: DRF's SimpleRouter imports APIView, which resolves
        # DEFAULT_VERSIONING_CLASS. Importing it at module load time would
        # recurse while DRF is trying to import VersionedRouterVersioning.
        from rest_framework.routers import SimpleRouter

        route_prefix = prefix
        if route_version is not None:
            route_prefix = (
                f"{api_settings.API_BASE_PATH.format(version=route_version)}{prefix}"
            )

        router = SimpleRouter(
            trailing_slash=self.trailing_slash,
            use_regex_path=self.use_regex_path,
        )
        router.register(route_prefix, viewset, basename=basename)
        registered_basename = router.registry[-1][2]

        previous_basename = self._basenames.get(prefix)
        if previous_basename is not None and previous_basename != registered_basename:
            raise VersioningError(
                f"ViewSets registered for prefix {prefix!r} must use the same "
                f"basename across versions; got {previous_basename!r} and "
                f"{registered_basename!r}. Pass an explicit basename."
            )
        previous_prefix = self._basename_prefixes.get(registered_basename)
        if previous_prefix is not None and previous_prefix != prefix:
            raise VersioningError(
                f"Basename {registered_basename!r} is already registered for "
                f"prefix {previous_prefix!r}; use a unique basename for "
                f"prefix {prefix!r}."
            )
        self._basenames[prefix] = registered_basename
        self._basename_prefixes[registered_basename] = prefix

        for pattern in router.urls:
            logical_endpoint = f"{prefix}:{pattern.name}"
            route_key = str(pattern.pattern)
            setattr(
                pattern.callback,
                OPERATION_ACTION_RESOLVER_ATTR,
                resolve_drf_operation_action,
            )
            setattr(pattern, self.registry._ROUTER_OWNER_ATTR, self._registry_owner)
            setattr(pattern, self.registry._ROUTER_PREFIX_ATTR, route_prefix)
            setattr(
                pattern,
                self.registry._ROUTER_TRAILING_SLASH_ATTR,
                bool(self.trailing_slash),
            )
            self.registry.register_urlpattern(
                pattern,
                source_version=source_version,
                route_version=route_version,
                logical_endpoint=logical_endpoint,
            )
            self._route_keys.add(route_key)

    def _collect_registered_patterns(
        self,
    ) -> tuple[dict[int, list[URLPattern]], list[URLPattern]]:
        """Return the effective URL patterns owned by this router instance."""
        versioned: dict[int, list[URLPattern]] = defaultdict(list)
        unversioned: list[URLPattern] = []

        for pattern in self.registry.urlpatterns:
            if (
                str(pattern.pattern) not in self._route_keys
                or getattr(pattern, self.registry._ROUTER_OWNER_ATTR, None)
                is not self._registry_owner
            ):
                continue

            route_version = getattr(pattern, _ROUTE_VERSION_ATTR, None)
            if route_version is None:
                unversioned.append(pattern)
            else:
                versioned[route_version].append(pattern)

        return dict(versioned), unversioned

    def _build_namespaced_urlpatterns(
        self,
        versioned: dict[int, list[RoutePattern]],
        unversioned: list[RoutePattern],
    ) -> list[URLPattern | URLResolver]:
        """Wrap each concrete version in its namespace for DRF reversal."""
        urlpatterns: list[RoutePattern] = list(unversioned)
        for route_version in sorted(versioned):
            urlpatterns.append(
                path(
                    "",
                    include(
                        (versioned[route_version], self.app_name),
                        namespace=f"v{route_version}",
                    ),
                )
            )
        return urlpatterns

    @property
    def urls(self) -> list[URLPattern | URLResolver]:
        """Return URL patterns grouped into per-version namespaces.

        The URL path itself includes API_BASE_PATH. The namespace is used by
        DRF's version-aware reverse implementation, including nested includes.
        """
        with self.registry.transaction():
            versioned, unversioned = self._collect_registered_patterns()
            return self._build_namespaced_urlpatterns(versioned, unversioned)


class VersionedDefaultRouter(VersionedRouter):
    """VersionedRouter with a version-specific API root and format suffixes.

    The API root is built from the effective list routes for each concrete
    version, after registry inheritance and explicit removals have resolved.
    DRF remains responsible for rendering the root response and applying
    format-suffix URL patterns.
    """

    def __init__(
        self,
        trailing_slash: bool = True,
        use_regex_path: bool = True,
        app_name: str = "django_api_versioning",
        *,
        include_root_view: bool = True,
        include_format_suffixes: bool = True,
        root_view_name: str = "api-root",
        registry: UrlRegistry | None = None,
    ) -> None:
        super().__init__(
            trailing_slash=trailing_slash,
            use_regex_path=use_regex_path,
            app_name=app_name,
            registry=registry,
        )
        if not isinstance(include_root_view, bool):
            raise TypeError("include_root_view must be a bool.")
        if not isinstance(include_format_suffixes, bool):
            raise TypeError("include_format_suffixes must be a bool.")
        if not isinstance(root_view_name, str) or not root_view_name.strip():
            raise VersioningError("root_view_name must be a non-empty string.")

        self.include_root_view = include_root_view
        self.include_format_suffixes = include_format_suffixes
        self.root_view_name = root_view_name

    def _create_api_root_view(self, patterns: list[URLPattern]):
        """Create DRF's standard API root view for the effective routes."""
        from rest_framework.routers import DefaultRouter

        available_names = {pattern.name for pattern in patterns}
        api_root_dict = {
            prefix: f"{basename}-list"
            for prefix, basename in self._basenames.items()
            if f"{basename}-list" in available_names
        }
        return DefaultRouter.APIRootView.as_view(api_root_dict=api_root_dict)

    @property
    def urls(self) -> list[URLPattern | URLResolver]:
        """Return versioned URL patterns with optional roots and suffixes."""
        with self.registry.transaction():
            return self._build_default_urls()

    def _build_default_urls(self) -> list[URLPattern | URLResolver]:
        registered_versioned, registered_unversioned = (
            self._collect_registered_patterns()
        )
        versioned: dict[int, list[RoutePattern]] = {
            route_version: list(patterns)
            for route_version, patterns in registered_versioned.items()
        }
        unversioned: list[RoutePattern] = list(registered_unversioned)

        if self.include_root_view:
            for route_version, registered_patterns in registered_versioned.items():
                root_path = api_settings.API_BASE_PATH.format(version=route_version)
                versioned[route_version].append(
                    path(
                        root_path,
                        include(
                            [
                                path(
                                    "",
                                    self._create_api_root_view(registered_patterns),
                                    name=self.root_view_name,
                                )
                            ]
                        ),
                    )
                )

            if registered_unversioned:
                unversioned.append(
                    path(
                        "",
                        include(
                            [
                                path(
                                    "",
                                    self._create_api_root_view(registered_unversioned),
                                    name=self.root_view_name,
                                )
                            ]
                        ),
                    )
                )

        if self.include_format_suffixes:
            from rest_framework.urlpatterns import format_suffix_patterns

            versioned = {
                route_version: format_suffix_patterns(patterns)
                for route_version, patterns in versioned.items()
            }
            unversioned = format_suffix_patterns(unversioned)

        return self._build_namespaced_urlpatterns(versioned, unversioned)


class VersionedRouterVersioning(NamespaceVersioning):
    """Expose the router-selected version through DRF's request.version.

    The router namespaces each concrete version as vN. This adapter reads
    that namespace and uses the full resolver namespace for reverse(), so
    nested application namespaces and DRF hyperlink fields remain versioned.
    """

    invalid_version_message = (
        "The URL namespace does not identify an allowed API version."
    )

    def determine_version(self, request: Any, *args: Any, **kwargs: Any) -> str | None:
        resolver_match = getattr(request, "resolver_match", None)
        route = getattr(resolver_match, "route", None)
        namespace = getattr(resolver_match, "namespace", "") or ""  # pragma: no mutate
        namespace_version = None

        for component in reversed(namespace.split(":")):
            if component.startswith("v") and component[1:].isdigit():
                namespace_version = component[1:]
                break

        if isinstance(route, str):
            namespace_matches_route = bool(0)  # pragma: no mutate
            if namespace_version is not None:
                configured_prefix = api_settings.API_BASE_PATH.format(
                    version=namespace_version
                ).strip("/")
                route_path = route.strip("^$").strip("/")
                namespace_matches_route = (  # pragma: no mutate
                    f"/{configured_prefix}/" in f"/{route_path}/"  # pragma: no mutate
                )

            tried = getattr(resolver_match, "tried", None)
            if isinstance(tried, (list, tuple)):
                # A real Django ResolverMatch carries the URLPatterns considered
                # by the resolver. Prefer a registered route whose callback,
                # name, route and trace identify this request. In particular,
                # do not infer a version from a matching suffix on another view.
                matched_registry = default_registry.for_resolver_match(resolver_match)
                matched, route_version = (
                    matched_registry.get_resolved_route_version_for_match(
                        resolver_match
                    )
                    if matched_registry is not None
                    else (False, None)
                )
                if matched:
                    version = (
                        str(route_version)
                        if isinstance(route_version, int)
                        and not isinstance(route_version, bool)
                        else None
                    )
                else:
                    # drf-spectacular creates synthetic resolver matches while
                    # walking a versioned schema. It preserves the version
                    # namespace and route prefix but may not preserve the
                    # registered callback identity.
                    version = namespace_version if namespace_matches_route else None
            else:
                # Keep compatibility for lightweight resolver-like objects used
                # by integrations that do not expose Django's resolver trace.
                route_version = default_registry.get_resolved_route_version(route)
                if namespace_matches_route:
                    version = namespace_version
                elif isinstance(route_version, int) and not isinstance(
                    route_version, bool
                ):
                    version = str(route_version)
                else:
                    version = None

            if version is not None:
                if not self.is_allowed_version(version):
                    raise NotFound(self.invalid_version_message)
                return version

        elif namespace_version is not None:
            # Preserve compatibility for direct adapter use with lightweight
            # resolver-match objects that expose only a namespace.
            if not self.is_allowed_version(namespace_version):
                raise NotFound(self.invalid_version_message)
            return namespace_version

        default_version = self.default_version
        if default_version is not None:
            default_version = str(default_version)
        if not self.is_allowed_version(default_version):
            raise NotFound(self.invalid_version_message)
        return default_version

    def is_allowed_version(self, version: str | None) -> bool:
        if not self.allowed_versions:
            return True
        allowed = {str(value) for value in self.allowed_versions}
        default = (
            str(self.default_version) if self.default_version is not None else None
        )
        return (version is not None and version == default) or version in allowed

    def get_versioned_viewname(self, viewname: str, request: Any) -> str:
        """Return the URL name qualified by the full active namespace.

        DRF's hyperlinked fields call this method when validating incoming
        hyperlinks, so it must match the same namespace used by reverse().
        """
        resolver_match = getattr(request, "resolver_match", None)
        namespace = getattr(resolver_match, "namespace", "") or ""
        if not namespace:
            return viewname
        # ViewSet.reverse_action() already prefixes the active namespace
        # before calling rest_framework.reverse.reverse(). NamespaceVersioning
        # calls this method again, so avoid producing "v2:v2:post-list".
        if viewname == namespace or viewname.startswith(f"{namespace}:"):
            return viewname
        return f"{namespace}:{viewname}"

    def reverse(
        self,
        viewname: str,
        args: Any = None,
        kwargs: Any = None,
        request: Any = None,
        format: str | None = None,
        **extra: Any,
    ) -> str:
        # NamespaceVersioning.reverse() calls our get_versioned_viewname().
        # Do not pre-qualify the name here or the namespace would be applied twice.
        url = super().reverse(
            viewname,
            args=args,
            kwargs=kwargs,
            request=request,
            format=format,
            **extra,
        )
        if request is None:
            return url
        django_request = getattr(request, "_request", request)
        version = getattr(request, "version", None)
        if version is None:
            version = getattr(django_request, "api_version", None)
        scheme = getattr(django_request, "api_versioning_scheme", None)
        return format_negotiated_url(url, version, scheme=scheme)
