import logging
from functools import wraps
from typing import Callable, TypeVar

from .exceptions import (
    InvalidVersionError,
    VersioningError,
    VersionRangeError,
    VersionTypeError,
)
from .registry import UrlRegistry
from .registry import registry as default_registry
from .settings import api_settings as settings
from .version_expansion import expand_version_declarations

registry = default_registry

logger = logging.getLogger(__name__)
ViewT = TypeVar("ViewT", bound=Callable)


def _select_registry(value: UrlRegistry | None) -> UrlRegistry:
    if value is None:
        return default_registry
    if not isinstance(value, UrlRegistry):
        raise TypeError("registry must be a UrlRegistry instance or None.")
    return value


def _registry_transaction(function):
    """Keep multi-route decorator registration atomic across threads."""

    @wraps(function)
    def wrapper(*args, **kwargs):
        selected_registry = _select_registry(
            kwargs.get("registry_instance", kwargs.get("registry"))
        )
        with selected_registry.transaction():
            return function(*args, **kwargs)

    return wrapper


def _app_name_prefix(app_name: str | None) -> str:
    """Validate and format the optional relative application path prefix."""
    if app_name is None:
        return ""
    if not isinstance(app_name, str):
        raise TypeError("app_name must be a string or None.")
    if app_name == "":
        return ""
    if app_name != app_name.strip():
        raise VersioningError("app_name must not have leading or trailing whitespace.")
    segments = app_name.split("/")
    if any(not segment or segment in {".", ".."} for segment in segments):
        raise VersioningError(
            "app_name must be a relative path without empty, '.' or '..' segments."
        )
    settings._validate_url_prefix(app_name, "app_name")
    return f"{app_name}/"


def ver_range(start: int, end: int) -> list[int]:
    """Inclusive range of API versions, e.g. ver_range(1, 3) -> [1, 2, 3]."""
    if isinstance(start, bool) or not isinstance(start, int):
        raise VersionTypeError("ver_range start must be an integer.")
    if isinstance(end, bool) or not isinstance(end, int):
        raise VersionTypeError("ver_range end must be an integer.")
    if start > end:
        raise VersionRangeError(f"ver_range start ({start}) must be <= end ({end}).")
    if start < 0:
        raise VersionRangeError("ver_range start must be a non-negative API version.")
    if end > settings.API_MAX_VERSION:
        raise InvalidVersionError(
            f"Version {end} is above the maximum allowed version "
            f"{settings.API_MAX_VERSION}."
        )
    return list(range(start, end + 1))


def _register_endpoint_route(
    postfix: str,
    app_name_part: str,
    view: Callable,
    view_name: str | None,
    version: int | None,
    source_version: int | None,
    registry_instance: UrlRegistry = default_registry,
) -> None:
    """Register one concrete route for an endpoint declaration."""
    base_path = (
        settings.API_BASE_PATH.format(version=version) if version is not None else ""
    )
    route = f"{base_path}{app_name_part}{postfix}"
    registry_instance.register(
        route,
        view,
        view_name,
        source_version=source_version,
        route_version=version,
        logical_endpoint=f"{app_name_part}{postfix}",
    )


def _register_endpoint_routes(
    postfix: str,
    app_name_part: str,
    view: Callable,
    view_name: str | None,
    version: int | None,
    versions: list[int] | None,
    min_version: int,
    max_version: int,
    registry_instance: UrlRegistry = default_registry,
) -> None:
    """Register all concrete versions selected by one endpoint declaration."""
    declarations, below_minimum = expand_version_declarations(
        version, versions, min_version, max_version
    )
    if version is not None and below_minimum:
        logger.warning(
            "Endpoint %r is declared for version %d, but API_MIN_VERSION is %d. "
            "No routes will be registered.",
            postfix,
            version,
            min_version,
        )
        return
    for skipped_version in below_minimum:
        logger.warning(
            "Endpoint %r is declared for version %d, but API_MIN_VERSION is %d. "
            "Skipping this version.",
            postfix,
            skipped_version,
            min_version,
        )
    for route_version, source_version in declarations:
        _register_endpoint_route(
            postfix,
            app_name_part,
            view,
            view_name,
            route_version,
            source_version=source_version,
            registry_instance=registry_instance,
        )


@_registry_transaction
def _register_endpoint_view(
    view: Callable,
    postfix: str,
    version: int | None,
    versions: list[int] | None,
    app_name: str | None,
    view_name: str | None,
    registry_instance: UrlRegistry = default_registry,
) -> None:
    """Register an endpoint view atomically and attach schema identity."""
    min_version: int = settings.API_MIN_VERSION
    max_version: int = settings.API_MAX_VERSION

    if version is not None:
        _validate_version(version, max_version)
    if versions is not None:
        for concrete_version in versions:
            _validate_version(concrete_version, max_version)
        if len(set(versions)) != len(versions):
            raise VersionRangeError("'versions' must not contain duplicates.")

    app_name_part = _app_name_prefix(app_name)
    logical_endpoint = f"{app_name_part}{postfix}"
    attribute_name = registry_instance._LOGICAL_ENDPOINT_ATTR
    view_class = getattr(view, "cls", None)
    attribute_targets = [view]
    if isinstance(view_class, type) and view_class is not view:
        attribute_targets.append(view_class)

    missing = object()
    previous_attributes = [
        (
            target,
            getattr(target, attribute_name, missing),
            attribute_name in getattr(target, "__dict__", {}),
        )
        for target in attribute_targets
    ]
    previous_urlpatterns = list(registry_instance.urlpatterns)
    previous_removed_patterns = dict(registry_instance._removed_patterns)

    try:
        for target in attribute_targets:
            setattr(target, attribute_name, logical_endpoint)
        _register_endpoint_routes(
            postfix,
            app_name_part,
            view,
            view_name,
            version,
            versions,
            min_version,
            max_version,
            registry_instance,
        )
    except Exception:
        previous_pattern_ids = {id(pattern) for pattern in previous_urlpatterns}
        previous_removed_ids = {
            id(pattern) for pattern in previous_removed_patterns.values()
        }
        for pattern in [
            *registry_instance.urlpatterns,
            *registry_instance._removed_patterns.values(),
        ]:
            if (
                id(pattern) not in previous_pattern_ids | previous_removed_ids
                and getattr(pattern, registry_instance._owner_attribute_name(), None)
                is registry_instance
            ):
                delattr(pattern, registry_instance._owner_attribute_name())
        registry_instance.urlpatterns[:] = previous_urlpatterns
        registry_instance._removed_patterns.clear()
        registry_instance._removed_patterns.update(previous_removed_patterns)
        for target, previous_value, had_own_attribute in previous_attributes:
            if had_own_attribute:
                setattr(target, attribute_name, previous_value)
            elif previous_value is missing or hasattr(target, "__dict__"):
                try:
                    delattr(target, attribute_name)
                except AttributeError:
                    pass
            else:
                setattr(target, attribute_name, previous_value)
        raise


def endpoint(
    postfix: str,
    version: int | None = None,
    versions: list[int] | None = None,
    app_name: str | None = None,
    view_name: str | None = None,
    *,
    registry: UrlRegistry | None = None,
) -> Callable[[ViewT], ViewT]:
    """
    Register an API view.

    - ``version=N``: segment from N to ``API_MAX_VERSION`` (default, ~80% of cases).
    - ``versions=[...]``: explicit versions, e.g. ``[2, 4, 6]`` or ``ver_range(1, 3)``.
    - Neither: unversioned route.

    Repeated decorators on the same function are allowed for revert scenarios::

        @endpoint("x", version=2)
        @endpoint("x", version=4)
        def x_b(request): ...

    Args:
        postfix: Resource path, e.g. ``"users"`` or ``"users/"``.
        version: Segment start version. Mutually exclusive with ``versions``.
        versions: Explicit versions. Mutually exclusive with ``version``.
        app_name: Optional path segment for grouping.
        view_name: Stable name for ``api_reverse()``.

    Raises:
        VersionRangeError: If both ``version`` and ``versions`` are given, or
            settings are invalid, or ``ver_range`` receives an invalid range.
        VersionTypeError: If a version is not an integer.
        VersioningError: If the route postfix is absolute.
        InvalidVersionError: If a version exceeds ``API_MAX_VERSION``.
    """
    if not isinstance(postfix, str):
        raise TypeError("postfix must be a string.")
    if postfix.startswith("/"):
        raise VersioningError("postfix must be relative and must not start with '/'.")
    if postfix:
        settings._validate_url_prefix(postfix, "postfix")
    _app_name_prefix(app_name)
    if version is not None and versions is not None:
        raise VersionRangeError("Use either 'version' or 'versions', not both.")
    if versions is not None and not isinstance(versions, list):
        raise VersionTypeError("'versions' must be a list of integers.")

    def decorator(view: Callable) -> Callable:
        _register_endpoint_view(
            view,
            postfix,
            version,
            versions,
            app_name,
            view_name,
            registry_instance=_select_registry(registry),
        )
        return view

    return decorator


@_registry_transaction
def set_endpoint_lifecycle(
    postfix: str,
    *,
    version: int,
    app_name: str | None = None,
    methods: list[str] | None = None,
    deprecated_at: str | None = None,
    sunset: str | None = None,
    replacement_version: int | None = None,
    migration_url: str | None = None,
    migration_summary: str | None = None,
    registry: UrlRegistry | None = None,
) -> None:
    """Declare lifecycle and optional migration metadata for one endpoint version.

    Unlike ``endpoint(version=N)``, this declaration applies only to the
    explicit concrete ``version``. Omitting ``methods`` applies to every
    HTTP method on the logical endpoint; providing methods narrows the scope.
    """
    if not isinstance(postfix, str):
        raise TypeError("postfix must be a string.")
    if postfix.startswith("/"):
        raise VersioningError("postfix must be relative and must not start with '/'.")
    app_name_part = _app_name_prefix(app_name)
    logical_endpoint = f"{app_name_part}{postfix}"
    registry_instance = _select_registry(registry)

    if methods is None:
        registry_instance.register_endpoint_lifecycle(
            logical_endpoint,
            version,
            deprecated_at=deprecated_at,
            sunset=sunset,
            replacement_version=replacement_version,
            migration_url=migration_url,
            migration_summary=migration_summary,
        )
        return

    if not isinstance(methods, list) or not methods:
        raise VersioningError("methods must be a non-empty list of HTTP methods.")
    normalized_methods = [
        method.strip().upper() if isinstance(method, str) else method
        for method in methods
    ]
    if any(not isinstance(method, str) or not method for method in normalized_methods):
        raise VersioningError("methods must contain non-empty HTTP method strings.")
    if len(set(normalized_methods)) != len(normalized_methods):
        raise VersioningError("methods must not contain duplicates.")

    # The enclosing registry transaction makes the whole declaration atomic.
    for method in normalized_methods:
        registry_instance.register_endpoint_lifecycle(
            logical_endpoint,
            version,
            method=method,
            deprecated_at=deprecated_at,
            sunset=sunset,
            replacement_version=replacement_version,
            migration_url=migration_url,
            migration_summary=migration_summary,
        )


def _validate_version(version: int, max_version: int) -> None:
    if isinstance(version, bool) or not isinstance(version, int):
        raise VersionTypeError("Version must be an integer.")
    if version < 0:
        raise VersionRangeError("Version must be a non-negative API version.")
    if version > max_version:
        raise InvalidVersionError(
            f"Version {version} is above the maximum allowed version {max_version}."
        )


@_registry_transaction
def remove_endpoint(
    postfix: str,
    *,
    from_version: int,
    app_name: str | None = None,
    registry: UrlRegistry | None = None,
) -> None:
    """Remove a logical endpoint from a version onward.

    A later declaration with a higher source version can reintroduce it.
    """
    if not isinstance(postfix, str):
        raise TypeError("postfix must be a string.")
    if postfix.startswith("/"):
        raise VersioningError("postfix must be relative and must not start with '/'.")
    app_name_part = _app_name_prefix(app_name)
    logical_endpoint = f"{app_name_part}{postfix}"
    registry_instance = registry or default_registry

    # The decorator removal API owns only decorator-registered routes. The
    # registry is shared with VersionedRouter, so reject matching router-owned
    # active routes and tombstones before creating a cross-owner boundary.
    def _matches_router_endpoint(endpoint: object) -> bool:
        if not isinstance(endpoint, str):
            return False
        router_prefix = logical_endpoint.rstrip("/")
        return endpoint == logical_endpoint or endpoint.startswith(f"{router_prefix}:")

    router_owned = any(
        _matches_router_endpoint(
            getattr(pattern, registry_instance._LOGICAL_ENDPOINT_ATTR, None)
        )
        and getattr(pattern, registry_instance._ROUTER_OWNER_ATTR, None) is not None
        for pattern in registry_instance.urlpatterns
    ) or any(
        _matches_router_endpoint(key[0])
        and getattr(pattern, registry_instance._ROUTER_OWNER_ATTR, None) is not None
        for key, pattern in registry_instance._removed_patterns.items()
    )
    if router_owned:
        raise VersioningError(
            f"Endpoint {logical_endpoint!r} is owned by a VersionedRouter; "
            "use router.remove() instead."
        )

    registry_instance.remove(logical_endpoint, from_version)
