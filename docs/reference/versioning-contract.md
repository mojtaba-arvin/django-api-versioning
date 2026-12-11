
# django-api-versioning: canonical routing contract

> **Release baseline:** `django-api-versioning` `1.5.0` includes isolated `UrlRegistry` instances and deterministic request-version/lifecycle precedence, in addition to the `VersionedDefaultRouter` API-root and format-suffix integration.
>
> **Feature boundary:** Version 1.4.0 includes multi-transport request-version negotiation through `VersionNegotiationMiddleware`, the `assert_schema_snapshot()` contract-test helper, both DRF router integrations, explicit endpoint removal, and endpoint-level lifecycle metadata (including `EndpointLifecycleAutoSchema`). The executable OpenAPI consumer example, its `oasdiff` CI gate, and the consumer-owned adapter example remain repository-level adoption and validation resources rather than package runtime dependencies.
>
> The configured Python/Django environments are defined in [`tox.ini`](../../tox.ini) and checked against the [compatibility workflow](../../.github/workflows/compatibility.yml). Actual outcomes are commit-specific; consult the [workflow run history](https://github.com/mojtaba-arvin/django-api-versioning/actions/workflows/compatibility.yml) rather than treating the configured matrix as proof of a passing run. The [v0.3.8 compatibility report](../reports/compatibility-0.3.8.md) is historical evidence for that release only.
>
> This document defines the package-specific contract for version identifiers, public imports, URL construction, endpoint registration, route precedence, URL reversal, and Django REST Framework integration.
>
> **Release quality contract:** The repository's release gates and evidence rules are maintained in [`docs/quality/release-gates.md`](../quality/release-gates.md). Dated results are recorded separately and never substituted for evidence from another commit.
>
> It is the canonical reference for technical claims about these behaviors. If another package document conflicts with this contract, verify the implementation and tests before changing either document.

## 1. Version identifiers

The package uses **integer API version identifiers** in Python configuration and endpoint declarations.

Use integers such as `1`, `2`, and `3` for:

- The `version` argument.
- Entries in the `versions` argument.
- `API_MIN_VERSION`.
- `API_MAX_VERSION`.

The default URL template is `api/v{version}/`.

An integer version of `2` therefore produces the URL segment `v2`. The `v` prefix belongs to the URL representation; it is not part of the Python version identifier.

Do not copy DRF examples using string identifiers such as `"v1"` or `"1.0"` into this package's integer-only `version` and `versions` arguments.

## 2. Canonical imports and public API

The package exposes `endpoint`, `remove_endpoint`, `set_endpoint_lifecycle`, `ver_range`, `api_reverse`, and `UrlRegistry` from its top-level namespace. The optional DRF integration is imported from `django_api_versioning.routers` so core Django users do not need DRF installed.

Use these public imports:

```python
from django_api_versioning import (
    UrlRegistry,
    endpoint,
    remove_endpoint,
    set_endpoint_lifecycle,
    ver_range,
    api_reverse,
)
```

The decorators are implemented in `django_api_versioning.decorators`, so importing them directly from that module also works:

```python
from django_api_versioning.decorators import endpoint, remove_endpoint, ver_range
```

For application code and documentation examples, prefer the top-level import path. It is the package's public API and avoids coupling consumers to the internal module structure.

The optional DRF integration is deliberately imported from its own module so Django-only installations do not need DRF:

```python
from django_api_versioning.routers import (
    VersionedDefaultRouter,
    VersionedRouter,
    VersionedRouterVersioning,
)
```

`VersionedDefaultRouter` is included in package version 1.4.0 and later.

Import the generated URL patterns from:

```python
from django_api_versioning.urls import urlpatterns as api_urlpatterns
```

The public decorator signature is:

```python
endpoint(
    postfix: str,
    version: int | None = None,
    versions: list[int] | None = None,
    app_name: str | None = None,
    view_name: str | None = None,
    registry: UrlRegistry | None = None,
)
```

Arguments:

- `postfix`: Resource path appended to the generated version prefix.
- `version`: Starting version for a forward segment.
- `versions`: Explicit list of versions for which the endpoint is registered.
- `app_name`: Optional path segment prepended to `postfix`.
- `view_name`: Optional Django URL pattern name used by `api_reverse()`.
- `registry`: Optional `UrlRegistry` instance; defaults to the module-level compatibility registry.

The decorator does not accept `path`, `forward`, or `backward` keyword arguments.

## 3. URL construction

For a versioned declaration, the registry constructs the route from:

1. `API_BASE_PATH` formatted with the integer version.
2. The optional `app_name` segment followed by `/`.
3. `postfix`.

With the default `API_BASE_PATH = "api/v{version}/"`:

```python
@endpoint(
    "users/<int:user_id>/",
    app_name="accounts",
    version=2,
    view_name="accounts-user-detail",
)
def user_detail(request, user_id):
    ...
```

The generated route is:

```text
api/v2/accounts/users/<int:user_id>/
```

With the package URL patterns included at the project root, a request for user ID `42` resolves at:

```text
/api/v2/accounts/users/42/
```

`app_name` is a path prefix, not a Django URL namespace.

### API_BASE_PATH

`API_BASE_PATH` must contain exactly one plain `{version}` field. Other format fields, conversions, and format specifications are rejected during settings validation.

The default is:

```python
API_BASE_PATH = "api/v{version}/"
```

The package formats this template with each registered integer version. It also normalizes the setting to end with `/` when necessary.

The setting is the versioned route prefix. It is not a separate mount prefix that should be duplicated in the project's URL configuration.

### Unversioned routes

An endpoint with neither `version` nor `versions` is registered without `API_BASE_PATH`.

For example:

```python
@endpoint("health/")
def health_check(request):
    ...
```

Its final URL depends on the prefix where the generated URL patterns are included.

If the patterns are included at the project root, the route is:

```text
/health/
```

If they are included under `/api/`, the route is:

```text
/api/health/
```

### Path converters

The package passes the generated route to Django's `path()` function.

Django path converters in `postfix`, such as `<int:pk>`, `<int:user_id>`, and `<slug:slug>`, are supported by the routing layer.

## 4. Registration semantics

Exactly one of `version` or `versions` may be supplied.

### Segment registration: version=N

`version=N` registers the implementation for every integer version from `N` through `API_MAX_VERSION`, inclusive.

For example, with:

```python
API_MIN_VERSION = 1
API_MAX_VERSION = 4
```

this declaration:

```python
@endpoint("orders/", version=2)
def orders_v2(request):
    ...
```

registers the implementation for:

- v2
- v3
- v4

It does not register the endpoint for v1.

A later declaration for the same route at a higher source version replaces the earlier implementation from that version onward.

For example:

```python
@endpoint("orders/", version=2)
def orders_v2(request):
    ...


@endpoint("orders/", version=3)
def orders_v3(request):
    ...
```

The resulting mapping is:

| Route version | Implementation |
| --- | --- |
| v1 | Not registered |
| v2 | `orders_v2` |
| v3 | `orders_v3` |
| v4 | `orders_v3` |

The v3 declaration takes over from v3 onward. The v2 implementation remains active for v2.

### Explicit registration: versions=[...]

`versions=[...]` registers the implementation only for the listed versions.

```python
@endpoint("reports/", versions=[1, 3, 4])
def reports(request):
    ...
```

This registers the endpoint for v1, v3, and v4, but not v2.

Use `ver_range(start, end)` when a bounded inclusive set is clearer:

```python
from django_api_versioning import endpoint, ver_range


@endpoint("legacy/", versions=ver_range(1, 3))
def legacy(request):
    ...
```

`ver_range(1, 3)` returns:

```python
[1, 2, 3]
```

### Explicit endpoint removal (available since 1.2.0)

Forward inheritance can be stopped deliberately without deleting the route
from earlier API versions. Use the top-level remove_endpoint() function:

```python
from django_api_versioning import endpoint, remove_endpoint


@endpoint("orders/", version=1, view_name="orders-list")
def orders_v1(request):
    ...


remove_endpoint("orders/", from_version=3)
```

A removal boundary suppresses source declarations at or before that version
for the matching concrete route versions. A later declaration with a strictly
higher source version reintroduces the route from that version onward. The
result is independent of whether the removal or older endpoint module is
imported first.

Removed routes are absent from Django's active URL patterns and return 404.
api_reverse() raises NoReverseMatch for a removed version; it never falls back
to an older implementation. The version-matrix snapshot records the state as
`<removed>`, which is distinct from an undeclared/missing route.

This is an endpoint-level removal, not a version retirement. It does not emit
410 or lifecycle headers; version-wide deprecation and sunset remain the
responsibility of LifecycleMiddleware.

### Unversioned registration

When neither argument is supplied, the endpoint is registered once without a version prefix:

```python
@endpoint("health/")
def health(request):
    ...
```

### Validation and boundaries

- Supplying both `version` and `versions` raises `VersionRangeError`.
- Version values must be integers.
- Boolean values are rejected, even though `bool` is a subclass of `int` in Python.
- A value greater than `API_MAX_VERSION` raises `InvalidVersionError`.
- A segment start below `API_MIN_VERSION` logs a warning and registers no routes for that declaration.
- In an explicit version list, entries below `API_MIN_VERSION` are warned about and skipped.
- `API_MIN_VERSION` and `API_MAX_VERSION` must be integers.
- `API_MIN_VERSION` cannot exceed `API_MAX_VERSION`.

## 5. Collision precedence and route ordering

The registry identifies a collision by the complete route string.

When a new registration collides with an existing route:

1. If both declarations have integer `source_version` values, the higher source version wins.
2. If the source versions are equal, the last registration wins.
3. If either source version is `None`, the last registration wins.

For segment registration, the source version is the segment's starting version.

For explicit registration, each listed route version is its own source version.

After registration, URL patterns are ordered with:

1. Unversioned routes first.
2. Versioned routes in ascending route-version order.

Do not treat this ordering as a guarantee about Django's reverse lookup behavior when multiple patterns share a name.

## 6. URLconf integration and import order

Decorators register routes when their Python modules are imported.

Django does not automatically import every application's `views.py` module just because it exists. Therefore, explicitly import all modules containing `@endpoint` declarations as part of your URL configuration setup.

A typical project URL configuration is:

```python
# project/urls.py

from django.urls import include, path

from accounts import views as account_views  # noqa: F401
from orders import views as order_views  # noqa: F401

from django_api_versioning.urls import urlpatterns as api_urlpatterns


urlpatterns = [
    path("", include(api_urlpatterns)),
]
```

The import aliases are intentionally unused. Importing the modules executes their decorators and registers their endpoints.

**Recommended order:**

1. Import modules containing endpoint declarations.
2. Import the package's generated `api_urlpatterns`.
3. Include those patterns in the project URL configuration.

The package's `urlpatterns` is a reference to the registry's shared URL pattern list, not a separate copy. Importing it before endpoint modules does not, by itself, permanently capture an empty snapshot.

However, importing endpoint modules before the generated patterns keeps URL configuration initialization explicit and predictable.

If endpoint declarations are spread across multiple modules, import each module before the URL configuration is finalized.

### Using the package URLconf as ROOT_URLCONF

The package exposes `django_api_versioning.urls` as a URL configuration module.

It can be used directly as `ROOT_URLCONF` when its generated patterns are sufficient for the project.

However, using it directly does not automatically combine the package's patterns with other application URL configurations. If the project has additional URL patterns, compose them explicitly in a project-level URLconf.

Avoid mounting the package under a prefix that unintentionally duplicates the prefix already defined by `API_BASE_PATH`.

## 7. Supported view types and the ViewSet/router boundary

The package supports:

- Django function-based views.
- Django class-based view classes whose `as_view()` method returns a Django view callable.
- Django REST Framework `APIView` classes.
- DRF generic-view classes.
- DRF `ViewSet` and `ModelViewSet` classes through the optional `VersionedRouter` integration.

For a class-based view, the registry calls `as_view()` when it receives the class. Do not pass an instantiated view object. A generic view must implement the HTTP handlers required by its registered route.

### ViewSets

A DRF `ViewSet` class still cannot be decorated directly with `@endpoint`: the decorator receives a Django view class or callable, while DRF ViewSets require an action map. Use `VersionedRouter` for full router-managed versioned routing:

```python
from django_api_versioning.routers import VersionedRouter
from orders.views import OrderViewSetV1, OrderViewSetV2

router = VersionedRouter()
router.register("orders", OrderViewSetV1, version=1, basename="order")
router.register("orders", OrderViewSetV2, version=2, basename="order")
urlpatterns = router.urls
```

The router delegates route generation to DRF's `SimpleRouter`, preserves the generated URLPattern objects, and registers each concrete route version in the package registry. It supports standard list/detail routes, custom `@action` routes, path converters, regex routes, and trailing-slash configuration. The base `VersionedRouter` does not add an API root or format-suffix patterns.

Configure `VersionedRouterVersioning` as DRF's `DEFAULT_VERSIONING_CLASS` or on the relevant ViewSet when you need `request.version`, `reverse_action()`, or version-aware hyperlinked fields. The adapter returns the numeric version as a string (for example, `"2"`) and preserves nested URL namespaces during reversal.

A manually configured callable such as `MyViewSet.as_view({"get": "list"})` remains valid for a single route, but it does not provide the complete router-generated route set.

The router uses per-route inheritance: a later ViewSet replaces matching routes while earlier custom actions that are not redeclared remain inherited. Remove one generated route/action without removing the rest of the ViewSet by using its URL name:

### VersionedDefaultRouter (available since 1.4.0)

Use `VersionedDefaultRouter` when a ViewSet API also needs a version-specific API root and DRF format suffixes:

```python
from django_api_versioning.routers import VersionedDefaultRouter

router = VersionedDefaultRouter()
router.register("orders", OrderViewSetV1, version=1, basename="order")
router.register("orders", OrderViewSetV2, version=2, basename="order")
urlpatterns = router.urls
```

The API root is mounted at each concrete `API_BASE_PATH` (for example, `/api/v1/`) and uses that version's namespace-aware reversal. Its links are derived from the effective list routes after route inheritance and explicit removals; a removed list route is not advertised by the corresponding version's root. The API root is DRF's standard `DefaultRouter.APIRootView` and remains excluded from OpenAPI schema generation.

Format suffixes are enabled by default and add forms such as `/api/v2/orders.json`; the suffixed API root is `/api/v2/.json`. Set `include_root_view=False` and/or `include_format_suffixes=False` to disable either feature independently. Suffix patterns are alternate URL forms for the same callbacks; they do not add separate logical route-matrix entries. DRF passes the resolved suffix to the ViewSet action using the `format` keyword argument. Custom actions must accept `*args, **kwargs` or an explicit `format` parameter, as with normal DRF format-suffix patterns.

This is not a full drop-in subclass of DRF `DefaultRouter` and does not reproduce every third-party router extension or schema-view hook. Use one root-owning router per API root path; disable extra roots or mount additional routers under distinct URL prefixes/namespaces.

A single Django project may use multiple `VersionedRouter` instances when their generated route patterns are distinct. The package registry is shared across router instances; registering the same internal route pattern from two different routers is rejected with `VersioningError`, even if the routers are mounted under different outer Django namespaces. Use distinct route prefixes rather than relying on outer namespaces to disambiguate identical generated paths. This prevents one router from silently replacing another router's ViewSet or sharing its lifecycle metadata.

```python
router.remove("orders", "order-archive", from_version=3)
```

The first argument is the router prefix; the second is the URL name generated from the basename and action. The removal applies from the requested version onward and can be reversed only by a later source-version registration.

## 8. Routing inheritance is not Python inheritance or contract compatibility

The package's segment behavior is **route-registration inheritance**:

- A declaration at version N supplies the route implementation for N through `API_MAX_VERSION`.
- A later declaration for the same route at a higher source version overrides it from that version onward.
- Explicit `versions=[...]` declarations register only the listed versions.

This behavior does not create a Python subclass, copy methods, merge serializers, or prove that a response remains semantically backward compatible.

Two view classes may be unrelated Python classes. The registry selects which callable is attached to each generated URL.

Automatic carry-forward has a real trade-off: if an endpoint's contract changes but its registration is not updated, the newer implementation continues to serve later versions.

Conversely, an implementation intended only for selected versions should use explicit version registration rather than a forward segment.

Teams must deliberately choose between segment registration and explicit version sets, inspect the generated version matrix when contracts change, and test each supported version's behavior.

Relevant request-level compatibility tests may need to cover:

- Response fields and types.
- Serializer selection.
- Authentication and permissions.
- Filtering and pagination.
- Error responses.
- Schema output.

The package manages routing. It does not decide whether a change is semantically backward compatible, transform serializer or response payloads, or automatically generate OpenAPI schemas. Treat routing, representation/schema, and runtime semantics as separate contracts; see [API compatibility boundaries](../design/api-compatibility-boundaries.md) for the corresponding guardrails.

## 9. Function names and URL names

The Python function or class name is not used to derive the URL path.

The URL path comes from:

- `API_BASE_PATH`, for versioned routes.
- `app_name`, when supplied.
- `postfix`.

Likewise, the registry does not infer a Django URL name from the Python function name.

Supply `view_name` explicitly when a named route is needed:

```python
@endpoint(
    "orders/",
    version=2,
    view_name="orders-list",
)
def list_orders(request):
    ...
```

A `view_name` is a Django URL pattern name. It is not a URL path segment.

## 10. Reverse registered routes with api_reverse()

The package exposes `api_reverse()` through its top-level namespace:

```python
from django_api_versioning import api_reverse
```

Its signature is:

```python
api_reverse(
    view_name: str,
    version: int | None = None,
    **kwargs,
) -> str
```

The helper searches the package registry for URL patterns whose `view_name` matches the requested name.

### Explicit version lookup

When `version` is supplied, the helper selects a registered route whose route version exactly matches that value.

```python
url = api_reverse(
    "orders-list",
    version=2,
)
```

The helper does not fall back to another version if the requested version is not registered.

### Lookup without a version

When `version` is omitted or `None`, the helper succeeds only if exactly one registered pattern matches the supplied `view_name`.

If multiple patterns match, it raises `AmbiguousVersionError`.

For versioned names shared across multiple route versions, pass an explicit version.

### Path parameters

Named path parameters are supplied as keyword arguments:

```python
@endpoint(
    "orders/<int:order_id>/",
    version=2,
    view_name="order-detail",
)
def order_detail(request, order_id):
    ...


url = api_reverse(
    "order-detail",
    version=2,
    order_id=42,
)
```

The helper substitutes the parameter values into the registered route, percent-encodes the completed path using the same path-safe character set as Django's `reverse()`, and returns it under Django's configured script prefix. Query/fragment delimiters and other characters that cannot safely appear raw in a path are encoded, so a value such as `"a?b"` remains one path parameter rather than starting a query string.

```text
/api/v2/orders/42/
```

The helper requires all named parameters used by the route and does not accept positional `args`. For path-converter routes, it calls the registered converter's `to_url()` method and validates the completed path against the compiled route pattern. For regex-backed routes (including DRF's default `SimpleRouter` patterns), it delegates reversal to Django's `URLResolver`. Both forms use Django's configured script prefix.

### Supported route patterns and limitations

`api_reverse()` supports package-registered Django `RoutePattern` and `RegexPattern` objects, including DRF router-generated patterns. It is not a general replacement for Django's `reverse()` and does not accept arbitrary URLconf names or positional `args`.

If no matching pattern exists, it raises Django's `NoReverseMatch`. If the requested name is registered more than once for an explicit version, it also raises `NoReverseMatch` rather than selecting an arbitrary route. If a name is shared across multiple versions and no version is supplied, it raises `AmbiguousVersionError`.

The helper returns the package route path under the script prefix; it does not add an outer Django URL namespace. DRF `reverse_action()` and hyperlinked serializer fields should use `VersionedRouterVersioning` for namespace-aware reversal.

## 11. DRF version identification versus package routing

Django REST Framework provides versioning schemes such as:

- `URLPathVersioning`
- `NamespaceVersioning`
- `AcceptHeaderVersioning`
- `QueryParameterVersioning`
- `HostNameVersioning`

The package does not reimplement these general parsers. Its path-based `VersionedRouter` uses `VersionedRouterVersioning`, which reads the concrete `vN` namespace emitted by the router and exposes that numeric version as `request.version`. The adapter also preserves the full resolver namespace for `reverse_action()` and hyperlinked serializers.

For request negotiation, the package's `VersionNegotiationMiddleware` supports one configured transport per deployment: path, header, query parameter, or exact hostname. It resolves the selected version before Django URL resolution and preserves the registered callback as the dispatch source of truth. `API_VERSIONING_CHANNELS` remains deprecated and inert; `API_EFFECTIVE_VERSION_RESOLVER` remains a reserved policy hook, so tenant-pinned version policy is not implemented.

Do not configure DRF's `URLPathVersioning` as a substitute for `VersionedRouterVersioning`: the former expects a version value in a URL resolver keyword argument, while this package's router uses literal version path segments and version namespaces.

## 12. Version lifecycle headers

`LifecycleMiddleware` reads `API_VERSION_LIFECYCLE` at request time and can enforce a configured sunset by returning `410 Gone`.

A deprecated version must include a `deprecated_at` ISO 8601 date or datetime to emit the `Deprecation` response header:

```python
API_VERSION_LIFECYCLE = {
    1: {
        "status": "deprecated",
        "deprecated_at": "2026-01-01T00:00:00+00:00",
        "sunset": "2027-06-30",
    },
}
```

Settings validation requires `deprecated_at` for deprecated versions and rejects missing or invalid lifecycle dates at initialization. When both dates are supplied, `sunset` must not be earlier than `deprecated_at`; values are compared as UTC instants, with timezone-naive ISO 8601 values (including date-only values at midnight) interpreted as UTC. This prevents emitting a `Sunset` date that contradicts the deprecation date, as required by RFC 9745. If a value is changed after initialization, the middleware logs a warning and omits an invalid `Deprecation` header. Valid values are serialized as an RFC 9745 Structured Field Date (`@` followed by the Unix timestamp); the middleware never emits the legacy non-standard boolean value. `Sunset` is serialized as an HTTP-date under RFC 8594. A sunset date in the past triggers `410 Gone`.

A `retired` version whose sunset date is still in the future is still served. Its responses carry the `Sunset` header, and also the `Deprecation` header when `deprecated_at` is configured; unlike for `deprecated` versions, a missing `deprecated_at` is not logged as a problem. `active` and unknown versions never receive lifecycle headers.

This is a version-wide policy. Version selection distinguishes middleware negotiation, the exact resolved route, and compatibility fallbacks:

- **Package-owned resolved route:** the exact URLPattern's owning `UrlRegistry` and route metadata are authoritative. An explicitly unversioned package route is an authoritative no-version result; it does not inherit a version from a parent include, negotiation marker, or generic `request.version`.
- **External resolved route:** use a version explicitly marked by `VersionNegotiationMiddleware` first; otherwise use one unambiguous version in Django's resolved route string; otherwise retain a valid generic `request.version` supplied by DRF or application code. A path fallback is considered only when those sources do not identify a version.
- **Unresolved request:** use the middleware-marked negotiated version, then the valid generic `request.version` compatibility fallback, then a conservative path fallback only when the configured API base path identifies exactly one distinct version.

The middleware records negotiated provenance for path, header, query, and hostname selection. A path or transport negotiation marker never overrides exact package-owned route metadata. Booleans, floats, malformed values, arbitrary resolver kwargs, and ambiguous paths are not API versions. A parent path that happens to contain another API-like version segment cannot override the version of the child endpoint that Django selected.

For an unresolved path with multiple different version segments, the version is ambiguous and the middleware does not guess; the unresolved request remains a 404 rather than receiving a potentially incorrect 410. A resolved view's own 404 response still receives the matched version's lifecycle headers.

The middleware does not generate migration links or resource-specific successor URLs; applications must provide those when needed.

## 13. Endpoint-level lifecycle and OpenAPI (available since 1.2.0)

Version-wide lifecycle policy and endpoint lifecycle metadata are separate
contracts. Keep `API_VERSION_LIFECYCLE` for version-wide deprecation,
retirement, and the existing version-wide `410 Gone` behavior. Use
`set_endpoint_lifecycle()` when one logical operation should advertise
deprecation or sunset without retiring the entire API version.

### Django decorator endpoints

Declare lifecycle metadata for one concrete endpoint version. Unlike
`@endpoint(version=N)`, which registers a forward segment, this declaration
does not inherit into later route versions:

```python
from django_api_versioning import endpoint, set_endpoint_lifecycle

@endpoint("orders/", version=1, view_name="orders-list")
def orders(request):
    ...

set_endpoint_lifecycle(
    "orders/",
    version=1,
    methods=["GET"],
    deprecated_at="2026-11-01T00:00:00Z",
    sunset="2027-06-30",
    replacement_version=2,
    migration_url="docs/migrations/orders-v2.md",
    migration_summary="Use the v2 order representation and send the new required fields.",
)
```

The optional `methods` list narrows metadata to those HTTP methods. Omitting
it applies to every method on that logical endpoint. The optional `app_name`
argument must match the corresponding `@endpoint(app_name=...)` declaration.
Dates are validated as ISO 8601 instants; `sunset` cannot precede
`deprecated_at`. Optional migration metadata is maintainer-authored:
`replacement_version` must be a greater concrete API version within the
configured range, `migration_url` must be an HTTPS URL without embedded
credentials or a safe relative documentation reference, and
`migration_summary` is limited to 500 characters. A replacement is never
inferred; a deprecated endpoint may have none.

### DRF VersionedRouter operations

Use the router's `set_lifecycle()` method with its prefix and generated route
name. An optional action scopes the declaration to one ViewSet action:

```python
router.set_lifecycle(
    "orders",
    "order-list",
    version=1,
    action="list",
    methods=["GET"],
    deprecated_at="2026-11-01T00:00:00Z",
    sunset="2027-06-30",
    replacement_version=2,
    migration_url="https://docs.example.com/orders/v2",
    migration_summary="Use the v2 order representation and send the new required fields.",
)
```

The version is concrete. Action and method scopes compose monotonically:
for each lifecycle header, the earliest applicable date wins. Migration
metadata is resolved independently per field from the most specific matching
declaration (exact method/action, method, action, then endpoint-wide). These
values are advisory manifest data; they do not alter route registration,
redirects, response status, authorization, or RFC lifecycle headers.

### HTTP response behavior

`LifecycleMiddleware` resolves the actual Django route and HTTP method. It
combines version-wide and endpoint-level dates independently, using the
earliest applicable `deprecated_at` for the RFC 9745 `Deprecation` header
and the earliest applicable `sunset` for the RFC 8594 `Sunset` header.

An endpoint-level sunset date in the past does **not** change the response
status to 410. It remains a headers-only endpoint policy. The version-wide
`API_VERSION_LIFECYCLE` sunset remains authoritative and can still return
410 for the entire version, regardless of endpoint metadata.

### Optional drf-spectacular integration

The package does not depend on drf-spectacular at runtime. If your project
already uses drf-spectacular, configure its optional schema adapter:

```python
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": (
        "django_api_versioning.spectacular.EndpointLifecycleAutoSchema"
    ),
}
```

The adapter adds the standard OpenAPI Operation Object field
`deprecated: true` when the matching operation has a `deprecated_at`
declaration. A sunset-only declaration does not mark an operation deprecated.
Existing explicit `@extend_schema(deprecated=True)` values are not cleared.

The adapter supports:

- `VersionedRouter` operations resolved from the actual `ResolverMatch`,
  HTTP method, and DRF action map.
- DRF views registered through `@endpoint` when they use
  `URLPathVersioning`; the decorator's stable logical identity and concrete
  schema version are resolved through the active registry.

Missing or ambiguous operation identity fails closed: the adapter leaves the
schema operation unchanged. It never guesses from generated paths, regexes,
callback identity, or `operationId`. Plain Django views that drf-spectacular
does not discover as DRF operations are not made schema-visible by this
adapter.

The executable [OpenAPI consumer contract](../../examples/openapi_contract/README.md)
tests action-scoped VersionedRouter deprecation and decorator endpoint
version-scoped deprecation, including sibling-operation and cross-version
isolation. The consumer example pins drf-spectacular; install and configure
the optional dependency in your own project when using this integration.

## 14. Scope and known limitations

`django-api-versioning` focuses on version-aware endpoint registration and routing.

It does not:

- Automatically make response schemas backward-compatible or transform serializers and response payloads.
- Select serializers based on a request version.
- Replace DRF authentication, permission, throttle, filter, pagination, or renderer behavior.
- Make `VersionedRouter` itself add an API root or format-suffix routes. `VersionedDefaultRouter` adds those two conveniences, but is not a full drop-in reimplementation of every DRF `DefaultRouter` extension.
- Infer endpoint removal from an omitted import or missing ViewSet action; use remove_endpoint() or VersionedRouter.remove() to declare it explicitly.
- Combine multiple request-version transports as a fallback chain. A deployment selects exactly one `API_VERSIONING_SCHEME`; `API_VERSIONING_CHANNELS` remains deprecated and inert. Tenant-pinned policy through `API_EFFECTIVE_VERSION_RESOLVER` is not implemented.
- Validate response payload compatibility through route-matrix checks.
- Automatically generate or serve versioned OpenAPI schemas. Projects using drf-spectacular can opt into the endpoint lifecycle adapter documented in Section 13; schema compatibility still requires explicit baselines, diffs, and request-level contract tests.

Your application remains responsible for API contract design, serializer selection, authentication, permissions, business logic, and request-level compatibility tests.

## 15. Primary source files

The contract above is based on the following implementation and project files:

- [decorators.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/decorators.py)
- [routers.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/routers.py)
- [registry package facade](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/registry/__init__.py)
- [registration component](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/registry/registration.py)
- [reverse.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/reverse.py)
- [lifecycle.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/lifecycle.py)
- [urls.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/urls.py)
- [settings.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/settings.py)
- [negotiation.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/negotiation.py)
- [testing.py](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/django_api_versioning/testing.py)
- [integration URLconf](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/integration_test_project/project/urls.py)
- [README and installation requirements](https://github.com/mojtaba-arvin/django-api-versioning/blob/main/README.md)
- [DRF ViewSets documentation](https://www.django-rest-framework.org/api-guide/viewsets/)
- [DRF routers documentation](https://www.django-rest-framework.org/api-guide/routers/)
- [API compatibility boundaries](../design/api-compatibility-boundaries.md)
- [DRF versioning documentation](https://www.django-rest-framework.org/api-guide/versioning/)


## 16. Request-version negotiation (available since 1.3.0)

The package supports `VersionNegotiationMiddleware` for deployments that need a
versionless public URL or a request-version transport other than the URL path.
It selects one transport for the deployment and internally rewrites the
unversioned API path to the package's existing versioned path **before Django's
URL resolver runs**. The registry and the existing `VersionedRouter` still
select the concrete registered view; this is not merely a parser that changes
`request.version`.

The supported setting is `API_VERSIONING_SCHEME`:

| Value | Wire format | Required companion configuration |
| --- | --- | --- |
| `path` (default) | `/api/v2/orders/` | Existing `API_BASE_PATH` |
| `header` | `Accept-Version: 2`, or `Accept: application/json; version=2` | Optional `API_VERSIONING_HEADER` |
| `query` | `?version=2` | Optional `API_VERSIONING_QUERY_PARAMETER` |
| `hostname` | `v2.api.example.com/api/orders/` | Exact `API_VERSIONING_HOSTS` map |

Exactly one scheme is active per deployment. This is not a precedence list or
fallback chain. The legacy `API_VERSIONING_CHANNELS` setting remains
deprecated/inert and does not enable or select a transport.

For `header`, `query`, and `hostname`, the client uses an unversioned URL
below `API_UNVERSIONED_BASE_PATH` (default `api/`). The middleware rewrites
only Django's internal `PATH_INFO`; it does not issue a redirect. Install it
before middleware that depends on the resolved path, including the lifecycle
middleware:

```python
MIDDLEWARE = [
    "django_api_versioning.negotiation.VersionNegotiationMiddleware",
    # CommonMiddleware and other path-dependent middleware
    "django_api_versioning.lifecycle.LifecycleMiddleware",
]
```

The middleware exposes the effective version as `request.api_version` and
`request.version`, while `request.requested_api_version` records the selected
transport value. For path mode, the URL version remains authoritative. For
DRF ViewSets, `VersionedRouterVersioning` continues to read the matched
namespace and uses the same version.

Non-path values are ASCII decimal integers with no `v` prefix. Duplicate
query values, malformed values, and conflicting `Accept-Version` /
`Accept` version parameters return 400. A missing version returns 400 unless
`API_DEFAULT_VERSION` is configured (for header and query modes). A version
outside the global range, or a hostname absent from the exact host map, returns
406. A valid version with no registration for that endpoint remains 404; the
package does not silently choose the newest available handler.

Header-mode responses include `Vary` for the configured version header and
`Accept`. Query-mode deployments must include the configured version
parameter in shared-cache keys. Hostname mode uses `request.get_host()` and
Django's `ALLOWED_HOSTS` validation; wildcard matching and tenant inference
from client-controlled headers are not supported. CDN/proxy cache configuration
remains a deployment responsibility.

URL reversal follows the same transport: path mode returns a versioned URL;
query mode returns an unversioned URL with a `version` query parameter; header
and hostname modes return an unversioned path, because a URL alone cannot
encode the required header or choose the caller's hostname.

This middleware does not activate `API_EFFECTIVE_VERSION_RESOLVER` or
tenant-pinned versions. It does not transform serializers or payloads and does
not replace consumer-owned contract tests. The standalone implementation
contract and deployment examples are maintained in
[request-version-negotiation.md](../design/request-version-negotiation.md).


## 17. Explicit registry instances (available since the registry-isolation follow-up)

The module-level registry remains the compatibility default. Applications that
need independent route namespaces or isolated test/application compositions can
construct a `UrlRegistry` and pass it explicitly to endpoint declarations and
DRF routers. A registry owns its URL patterns, removal boundaries, snapshots,
transactions, and endpoint lifecycle metadata; registration or removal in one
instance does not mutate another.

For decorator-managed endpoints, compose that registry's patterns into the
consumer URLconf:

```python
from django.urls import include, path

from django_api_versioning import UrlRegistry, endpoint, set_endpoint_lifecycle

orders_registry = UrlRegistry()

@endpoint("orders/", version=1, view_name="order-list", registry=orders_registry)
def order_list(request):
    ...

set_endpoint_lifecycle(
    "orders/",
    version=1,
    deprecated_at="2030-01-01T00:00:00Z",
    registry=orders_registry,
)

urlpatterns = [
    path(
        "",
        include((orders_registry.urlpatterns, "orders_api"), namespace="orders_api"),
    ),
]
```

For DRF ViewSets, inject the same instance into the router and expose its
version-namespaced URL patterns:

```python
from django_api_versioning import UrlRegistry
from django_api_versioning.routers import VersionedRouter

router_registry = UrlRegistry()
router = VersionedRouter(registry=router_registry)
router.register("admin-orders", AdminOrderViewSet, version=1, basename="admin-order")
urlpatterns = router.urls
```

Use `registry.reverse(...)` for registry-scoped reversal. The top-level
`api_reverse(...)` intentionally remains bound to the module-level
compatibility registry. Pass the same instance to
`remove_endpoint(..., registry=...)` when removing a custom-registry
decorator endpoint.

A registered `URLPattern` carries a private reference to its owning registry.
The same pattern object cannot be registered in two registries; register the
same callback independently to create distinct pattern objects. Runtime
lifecycle and DRF version resolution use the exact leaf pattern in Django's
`ResolverMatch.tried` trace to select the owner. Synthetic resolver matches
without an exact trace retain the documented compatibility fallback and are
not treated as proof of exact registry ownership.

The default singleton and its existing `urlpatterns` export remain unchanged.
DRF remains optional for Django-only registry use.
