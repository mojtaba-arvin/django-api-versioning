# API contract manifest v2

The API contract manifest is a deterministic JSON projection of the routing, endpoint-lifecycle, and advisory migration facts already held by a `UrlRegistry`. It is designed for review, CI artifacts, and automated consumers—including coding agents—without exposing Python implementation details or requiring a live metadata endpoint.

The manifest is **not OpenAPI** and does not describe serializers, request/response schemas, authorization, tenant scope, business rules, or runtime semantics. Use the consumer application's version-specific OpenAPI documents for representation contracts and request-level tests for runtime behavior.

## Generate a manifest

The public Python API accepts the package registry by default or an explicit isolated registry:

```python
from django_api_versioning import build_api_contract_manifest
from django_api_versioning.registry import UrlRegistry

manifest = build_api_contract_manifest()
isolated_manifest = build_api_contract_manifest(UrlRegistry())
```

The helper reads the registry's latest committed immutable snapshot. It does not mutate registration state or inspect callback implementations.

Django projects can export after the root URLconf has loaded all endpoint and router declarations:

```bash
python manage.py export_api_manifest
python manage.py export_api_manifest --output build/api-contract-manifest.json
```

The command writes JSON to stdout by default. `--output` writes to the explicitly supplied path; it does not create or refresh a reviewed snapshot implicitly. An empty registry is an error by default. Use `--allow-empty` only when an empty manifest is intentional:

```bash
python manage.py export_api_manifest --allow-empty
```

## Format and stability

The normative schema is [api-contract-manifest-v2.schema.json](../schemas/api-contract-manifest-v2.schema.json). A representative output is committed at [api-contract-manifest-v2.json](../../tests/fixtures/api-contract-manifest-v2.json).

Top-level fields:

| Field | Meaning |
| --- | --- |
| `manifest_format_version` | Manifest format version, independent of API versions and package release versions |
| `api_version_range` | Configured minimum and maximum integer API versions |
| `routes` | Active and explicitly removed physical route records |
| `lifecycle` | Explicit endpoint lifecycle declarations and operation scope |
| `removal_boundaries` | Explicit logical-endpoint removal boundaries, including boundaries declared before a route exists |

Each route record includes the optional logical endpoint, route pattern, `path` or `regex` kind, concrete version (JSON `null` for unversioned routes), source version (JSON `null` when absent), and `active` or `removed` state.

Each lifecycle record includes the logical endpoint, concrete version, explicitly declared HTTP method/action scope, and normalized UTC `deprecated_at`/`sunset` instants. Version 2 also includes `replacement_version`, `migration_url`, and `migration_summary`; all three are explicit JSON `null` when not declared. `replacement_version`, when present, is a concrete API version greater than the lifecycle record's version and within the configured API version range. `migration_url` is either an HTTPS URL without embedded credentials or a safe relative documentation reference. `migration_summary` is maintainer-authored plain text of at most 500 characters.

Removal-boundary records include only the logical endpoint and the first suppressed version. Router owner identity and other internal ownership bookkeeping are deliberately omitted.

The projection has the following stability properties:

- Arrays are sorted using public route/lifecycle values; object keys are sorted by the management command.
- No generation timestamp, process identifier, object identity, callback, Python import path, source location, or router-owner identity is exported.
- Date/time values are normalized to UTC ISO 8601 strings ending in `Z`.
- Repeated exports from an unchanged registry snapshot produce identical JSON bytes when rendered with the management command.
- `manifest_format_version` is separate from the API version range and package version. Incompatible format changes require an explicit format-version decision.

## Compatibility boundaries

Use the three evidence sources together:

1. **Routing and lifecycle:** this manifest, `check_versions`, and the existing route-matrix assertions describe registered route identity, concrete versions, removal, and lifecycle declarations.
2. **Representation/schema:** generate a separate OpenAPI document for each concrete API version using the consumer's schema tooling (for example drf-spectacular). Continue using the existing `assert_schema_snapshot()` and `oasdiff` workflow.
3. **Runtime semantics:** the consuming application must test actual requests for validation, authorization, tenant isolation, response bodies, error semantics, persistence, side effects, and business invariants.

A passing manifest comparison proves only that the reviewed routing/lifecycle/migration projection has not drifted. It does not prove schema compatibility or semantic backward compatibility.

## Guard a reviewed baseline

Use the public testing helper after all endpoint and router declarations have been registered:

```python
from django_api_versioning.testing import assert_api_contract_manifest_snapshot

assert_api_contract_manifest_snapshot(
    ".contracts/api-contract-manifest-v2.json",
    strict=True,
)
```

Strict mode fails closed when the registry has no route/lifecycle data, the baseline is missing or malformed, or any manifest field changes. The error includes a deterministic, domain-oriented diff for route additions/removals, version and active/removed state changes, lifecycle scope/date/migration-metadata changes, API version-range changes, and removal boundaries.

Baseline creation and refresh are deliberately separate from check mode:

```python
assert_api_contract_manifest_snapshot(
    ".contracts/api-contract-manifest-v2.json",
    update=True,
    strict=False,
)
```

Run that only as a maintainer-controlled operation, inspect the generated JSON, and commit it. The helper rejects `update=True` together with `strict=True`; CI must use strict mode and must not refresh files. Non-strict check mode does not silently create a missing baseline.

The manifest guard covers routing and lifecycle declarations only. It does not prove OpenAPI request/response compatibility, runtime response conformance, authorization, tenant isolation, persistence, or business invariants. Keep route-matrix checks and the existing OpenAPI/`oasdiff` workflow enabled as independent evidence.

## Security and deployment

The manifest is an explicit build/management-command artifact. It does not add a public HTTP endpoint, MCP server, model SDK, agent framework, network call, or runtime dependency. Consumers decide where to store and share the JSON file. Do not publish a manifest if its route patterns themselves disclose information that should remain private.

MCP and other agent transports remain optional adapters to evaluate only after the manifest format and concrete consumer use cases stabilize.


## Maintainer-authored migration metadata

Migration metadata is optional and is declared alongside the existing endpoint lifecycle dates. It is descriptive only: it does not change routing, request handling, response headers, authorization, redirects, or endpoint retirement.

```python
from django_api_versioning import set_endpoint_lifecycle

set_endpoint_lifecycle(
    "orders/",
    version=1,
    deprecated_at="2026-11-01T00:00:00Z",
    replacement_version=2,
    migration_url="docs/migrations/orders-v2.md",
    migration_summary="Use the v2 order representation and send the new required fields.",
)
```

For DRF operations, pass the same optional fields to `VersionedRouter.set_lifecycle()`. The replacement version is explicit and must be greater than the deprecated concrete version. A deprecated endpoint may have no replacement; consumers must never infer one from a higher API version or a similar route.

The manifest carries the values as advisory data. Treat `migration_summary` as untrusted text, verify the referenced OpenAPI document and runtime behavior, and keep application-owned authorization and semantic tests as the final migration evidence. Manifest v1 remains a historical format; v2 consumers must validate the format version and schema before use.


### Negative example: no declared successor

A deprecated endpoint may intentionally have no direct replacement. In that case, keep the lifecycle declaration limited to its actual facts:

```python
set_endpoint_lifecycle(
    "legacy-export/",
    version=1,
    deprecated_at="2026-11-01T00:00:00Z",
    sunset="2027-06-30T00:00:00Z",
)
```

The manifest emits `null` for all three migration fields. A consumer must not infer that version 2 or 3 replaces this operation merely because those versions exist. If no migration is documented, the consumer should stop and ask the API maintainer or use an independently verified application-specific migration plan.
