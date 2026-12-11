# ADR: Agent-safe API evolution and contract intelligence

- **Status:** Accepted
- **Date:** 2026-12-06
- **Decision owners:** Project maintainers
- **Scope:** Product strategy and architecture for future 1.x/2.x evolution

## Context

Coding agents make implementation cheaper and faster, but they do not remove the cost of keeping API consumers compatible as an API evolves. A generated client, another service, a workflow agent, and a human-operated application can all depend on the same endpoint contract. A route may continue to resolve while its response shape or behavior has changed. That failure can be silent.

The package already provides substantially more than basic URL version prefixes:

- Declarative endpoint registration and forward inheritance through `@endpoint`.
- Version-specific replacement and explicit route removal.
- A shared registry for decorator endpoints and optional DRF router integrations.
- Request-version negotiation for path, header, query, and hostname transports.
- Endpoint and version lifecycle handling, including deprecation and sunset metadata.
- Route-matrix inspection and strict route-matrix snapshots.
- Deterministic schema snapshots through `assert_schema_snapshot()`.
- An executable, versioned drf-spectacular consumer example and CI validation using `oasdiff`.

The repository also explicitly defines three separate compatibility boundaries: routing, representation/schema, and runtime semantics. It does not claim that a stable route or OpenAPI document proves semantic compatibility. Those existing capabilities are important foundations and must not be reimplemented as parallel systems.

The strategic gap is not that agents cannot write Django views or URL patterns. It is that automated and human consumers need a stable, machine-readable view of the API's versioned routing and lifecycle contract, plus repeatable checks that prevent unreviewed contract drift.

## Decision

Position the product as:

> **Django-native API versioning and contract governance for reliable API evolution across human and machine consumers.**

The product's durable value is **Agent-Safe API Evolution**, not an MCP server or an agent-specific code generator.

The package will retain its existing Django API versioning core and add a contract-intelligence layer derived from the authoritative registry. Integration protocols and agent-specific delivery mechanisms will remain optional adapters around that layer.

This is an additive strategy. Existing routing behavior, defaults, public imports, compatibility guarantees, and Django-only installation must remain stable.

## Architecture

The architecture has three layers.

### 1. Versioning core — existing source of truth

The existing registry remains authoritative for:

- Concrete registered routes and their API versions.
- Logical endpoint identity and route inheritance/replacement.
- Explicitly removed routes and removal boundaries.
- Endpoint lifecycle metadata.
- Django/DRF dispatch integration and request-version negotiation.

Do not create a second endpoint registry for agents. Do not make a generated manifest a runtime source of truth.

### 2. Contract intelligence — new, protocol-neutral layer

Add a deterministic projection of the committed immutable registry snapshot into a versioned JSON contract manifest.

The first delivery is an explicit management-command/Python export, not a publicly exposed HTTP endpoint. This makes the contract reviewable, suitable for CI artifacts and repository snapshots, and usable by coding agents without requiring a live public metadata route.

The initial manifest describes **routing and lifecycle facts only**. It is not a substitute for OpenAPI and does not claim to describe serializers, request/response schemas, authorization policy, business semantics, or runtime behavior.

Proposed shape (the final schema is specified and tested in the implementation issue):

```json
{
  "manifest_format_version": 1,
  "api_version_range": {
    "minimum": 1,
    "maximum": 3
  },
  "routes": [
    {
      "logical_endpoint": "orders/",
      "route": "orders/",
      "route_kind": "path",
      "version": 1,
      "source_version": 1,
      "state": "active"
    },
    {
      "logical_endpoint": "legacy-orders/",
      "route": "legacy-orders/",
      "route_kind": "path",
      "version": 3,
      "source_version": 1,
      "state": "removed"
    }
  ],
  "lifecycle": [
    {
      "logical_endpoint": "orders/",
      "version": 1,
      "method": "GET",
      "action": null,
      "deprecated_at": "2026-01-01T00:00:00Z",
      "sunset": "2026-09-01T00:00:00Z"
    }
  ]
}
```

Manifest requirements:

- Use a separate `manifest_format_version`; do not conflate it with an API version or package release.
- Preserve integer version identifiers and represent an unversioned route explicitly as JSON `null`.
- Include enough public route identity to distinguish endpoints and concrete version entries.
- Include active and explicitly removed route records and normalized lifecycle metadata.
- Sort all arrays and object keys deterministically. Do not include generation timestamps, process-specific object identities, memory addresses, or registry generation counters.
- Do not expose Python callback names, import paths, source locations, stack traces, or internal router-owner identity by default. These are implementation details and may disclose internal application structure.
- Never infer HTTP methods, schemas, or semantic behavior from information the registry does not own.
- Support an explicit `UrlRegistry` instance in the Python projection API. The management command exports the package's default registry after loading the root URLconf.
- Keep the command read-only. It must not update snapshots automatically or mutate runtime registry state.

### 3. Consumer adapters — optional edges

OpenAPI remains the representation contract. Consumers choose and run their schema generator; the existing drf-spectacular example and `oasdiff` integration remain the reference implementation. The package will not become a competing OpenAPI generator or semantic diff engine.

The JSON manifest is protocol-neutral. MCP may later expose the manifest as a Resource or through a separately maintained adapter, but the core package must not require MCP, model SDKs, an agent framework, network access, or hosted AI services.

There will be no default public HTTP manifest endpoint in the first iteration. A future endpoint requires a separate decision covering opt-in configuration, authentication, private-route disclosure, caching, response size, and operational behavior.

## Compatibility model and ownership

Continue to treat compatibility as three independent contracts:

| Contract | Primary evidence | Ownership |
| --- | --- | --- |
| Routing and lifecycle | Registry projection, route matrix, manifest snapshot | Package |
| Representation/schema | Per-version OpenAPI, reviewed baselines, schema validation, `oasdiff` | Consumer schema tooling, with package integration guidance |
| Runtime semantics | Real request-level tests for validation, authorization, error bodies, persistence, side effects, and business rules | Consuming application |

The manifest and its snapshot guard strengthen routing/lifecycle discoverability. They do not replace `assert_version_matrix()`, `assert_schema_snapshot()`, the existing OpenAPI workflow, or application-owned runtime contract tests.

The package must never claim that a change is semantically backward-compatible merely because a route matrix or schema diff passes.

## Lifecycle and migration intelligence

Existing deprecation and sunset metadata remain the authoritative lifecycle facts. The additive lifecycle API also accepts optional maintainer-authored `replacement_version`, `migration_url`, and `migration_summary` values and projects them through manifest format v2. These values are scoped to the same endpoint/version/operation declaration as the lifecycle dates.

Migration metadata is descriptive and advisory. It is not generated by an LLM, is never executable, and does not automatically remove, redirect, or change a route. A deprecated endpoint may legitimately have no direct replacement. Consumers must verify the referenced OpenAPI and runtime behavior; the package does not claim semantic compatibility.

Existing RFC 9745 `Deprecation` and RFC 8594 `Sunset` response behavior must remain compatible. Do not add duplicate custom lifecycle headers merely to label the package as agent-friendly.

## Non-goals

This strategy does not authorize or require:

- Replacing the existing registry, router, middleware, or version negotiation model.
- Bundling an LLM, model SDK, agent framework, MCP server, telemetry exporter, or hosted service in the runtime package.
- Building a second OpenAPI generator, schema-diff engine, serializer transformer, or business-semantic compatibility engine.
- Inferring endpoint intent, authorization, tenant scope, or business rules from Python names or route structure.
- Automatically bumping API versions, migrating clients, removing deprecated routes, or changing endpoint behavior.
- Exposing private endpoint inventories through a public HTTP route by default.
- Turning every API operation into a separate MCP Tool.

## Delivery roadmap

### M0 — Record the decision

Publish this ADR and link implementation work to it. This decision is the architecture boundary for the roadmap.

### M1 — Deterministic contract manifest

Add a public, typed Python projection and a Django management command to export the protocol-neutral JSON manifest from the current registry snapshot. Cover decorator routes, DRF routes, inherited versions, explicit removals, unversioned routes, and lifecycle metadata.

### M2 — Reviewed manifest snapshots and CI gate

Add a strict snapshot assertion/check that fails on missing or changed baselines unless a maintainer deliberately updates them. Integrate it with the existing contract workflow. Keep schema generation and semantic OpenAPI comparison in the existing consumer tooling.

### M3 — Explicit migration metadata

Extend endpoint lifecycle declarations additively with optional successor/migration metadata and project it into manifest v2. Preserve existing behavior when the fields are omitted. The public fields are `replacement_version`, `migration_url`, and `migration_summary`; replacement versions are explicit, greater than the lifecycle version, and bounded by the configured API range.

### M4 — Agent-consumer adoption example

Document how an agent or automated client should combine the manifest (version/routing/lifecycle discovery) with per-version OpenAPI (request/response shape) and application contract tests (runtime semantics). Provide a small executable consumer example without model-provider dependencies.

### M5 — Optional MCP adapter evaluation

Completed as a documented **no-go** on 2026-12-11. The merged manifest v2 and M4 consumer satisfy the repository-local agent workflow through direct JSON/OpenAPI artifacts. No concrete remote-discovery use case justifies an MCP server, transport/authentication lifecycle, or maintenance cost. See [the MCP adapter evaluation](mcp-adapter-evaluation.md). Reopen only when a consumer demonstrates a material remote-discovery or permission-filtering need.

## Decision constraints

- The core package remains Django-first and usable without DRF.
- Existing Django and Python compatibility requirements remain unchanged unless a separate compatibility decision is approved.
- No new runtime dependency is introduced for the manifest, snapshot comparison, or agent integration.
- Public APIs are additive and typed; all new behavior is covered by tests and documentation.
- Manifest changes require an explicit format-versioning policy and deterministic fixture review.
- Security-sensitive metadata exposure is opt-in and consumer-controlled.
- New CI checks fail closed in CI but never rewrite baselines automatically.

## Success criteria

The strategy is successful when a consuming project can:

1. Export a deterministic manifest from its actual registered routes and lifecycle declarations.
2. Commit and review that manifest as a contract artifact.
3. Fail CI when route/lifecycle metadata drifts without an explicit baseline update.
4. Give a coding agent the manifest and version-specific OpenAPI documents without requiring a model SDK or MCP.
5. Explain the boundary between routing, schema compatibility, and runtime semantics accurately.
6. Retain the package's existing lightweight runtime and stable Django/DRF integration boundaries.

## Related implementation work

The roadmap issues are tracked in the GitHub Issues list under the **Agent-Safe API Evolution** epic. Each implementation issue must remain within this ADR's boundaries. Amend this ADR before expanding scope into runtime HTTP discovery, mandatory MCP support, semantic compatibility claims, or additional runtime dependencies.
