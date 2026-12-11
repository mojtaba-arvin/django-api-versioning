# Optional MCP adapter evaluation

**Decision:** no-go for an MCP server or adapter in this roadmap.  
**Decision date:** 2026-12-11.  
**Scope:** contract discovery only; this does not reject MCP for unrelated consumer applications.

## Executive decision

Do not implement an MCP server, add an MCP SDK, expose a public metadata endpoint, or turn API operations into MCP Tools.

The current product need is already met by the merged, protocol-neutral manifest v2, per-version OpenAPI artifacts, and the M4 executable consumer. A coding agent working in the consuming repository can read the committed/generated artifacts directly, select an explicit API version, inspect the matching OpenAPI document, and use application-owned tests for runtime semantics. This is deterministic, reviewable in Git, and requires no always-on server or new runtime dependency.

The research found a valid future role for MCP Resources: remote, permission-filtered discovery of contract artifacts for multiple independent clients. No such consumer workflow is currently evidenced in this repository. Protocol availability alone is not a sufficient reason to add an adapter.

## Current baseline and concrete use cases

The roadmap now provides:

- A deterministic, versioned JSON manifest derived from the authoritative registry snapshot.
- Strict reviewed-manifest snapshot checks.
- Maintainer-authored lifecycle dates and explicit migration metadata.
- An executable M4 consumer that requires an explicit API version, validates the manifest, checks the matching active route and OpenAPI response shape, follows only a declared replacement, and fails closed for missing/malformed artifacts or unsupported versions.
- CI evidence for manifest export, versioned OpenAPI generation, migration cases, runtime tests, schema diffs, and adversarial HTTP contract checks.

### Supported current workflows

1. A coding agent working in a repository reads the manifest and the committed OpenAPI document for the requested version.
2. CI generates the manifest from Django URL configuration and compares it with a reviewed snapshot.
3. A consumer validates a deprecated endpoint's explicit migration metadata and checks the declared replacement's schema.
4. An application runs its own request-level tests for authorization, tenant scope, validation, errors, persistence, and side effects.

These workflows do not require a remote metadata service. The manifest is a Git artifact and can be pinned to the exact source commit.

### Plausible future MCP workflow

A separately deployed catalog could expose the manifest and selected OpenAPI documents to multiple independent agent clients, filter resource visibility by each caller's authorization scopes, and notify clients when contract resources change. That could be valuable if a real organization needs cross-repository discovery without granting agents repository access or duplicating artifacts.

No current issue, consumer, deployment, or acceptance test demonstrates that requirement. A hypothetical central catalog is therefore not a sufficient implementation case.

## Direct JSON/OpenAPI versus MCP

| Concern | Direct JSON and OpenAPI | MCP Resource | MCP Tool |
| --- | --- | --- | --- |
| Discovery | Repository paths, CI artifacts, package exports | Standard resource listing and reading | Tool listing, but not a natural fit for passive contract documents |
| Version pinning | Commit SHA, manifest format version, explicit API version, versioned schema file | Must still carry those same identifiers in resource metadata/content | Must still carry those same identifiers in tool schemas/arguments |
| Consumer behavior | M4 evaluator already demonstrates deterministic checks | Client/host decides when and how resource content enters model context | Would add an executable call surface with no current action to perform |
| Authentication | Existing repository or artifact access controls | Required for private remote metadata; transport-specific | Same, with greater consequence if tools can execute actions |
| Operations | No server process | Server, transport, auth, caching, deployment, and compatibility lifecycle | All Resource costs plus tool schemas, execution controls, and action testing |
| Failure model | Missing/stale/malformed artifact is caught in CI or consumer validation | Server and client must propagate unavailable/stale/incompatible resource failures | Same plus execution, timeout, and side-effect failure modes |

MCP Resources are the only plausible MCP primitive for this data. The official specification describes Resources as application-driven: the host decides how to present or include their contents. It does not guarantee that a model will automatically load a manifest or select the correct OpenAPI document. The protocol's resource listing and reading support pagination and cache metadata, but the M4 consumer still needs the same version-selection and contract-validation logic.

Tools are not justified. This package has no contract-discovery action that needs to execute against the application. A read-only adapter should not turn every HTTP endpoint into a Tool, and this roadmap explicitly excludes that design.

## Security and private metadata

A route/lifecycle manifest can disclose internal endpoint names, route patterns, API versions, removal boundaries, and migration notes. It is not harmless merely because it contains no request payloads.

- Direct artifacts inherit the consuming repository's existing access controls. A private repository does not become public because an agent reads its checked-out files.
- A remote MCP Resource must not be anonymous by default when its source contract is private. Resource visibility must be filtered per request using the authenticated principal's authorization scopes.
- The current MCP HTTP authorization model is based on OAuth 2.1 resource-server/client roles and Protected Resource Metadata discovery. That is a real integration surface, not a substitute for application-specific authorization.
- The current specification says STDIO implementations should obtain credentials from the environment rather than use the HTTP authorization flow. Environment variables must not be logged, echoed into resource contents, or inherited by unrelated child processes.
- If a future Streamable HTTP server is implemented, it must validate the Origin header, bind local deployments to localhost, authenticate requests, and protect the endpoint from DNS-rebinding and cross-origin access.
- Expose only an explicit allowlist of public contract facts. Never include Python callback paths, source locations, stack traces, private router-owner identities, tenant secrets, or inferred authorization policy.

A read-only default reduces impact but does not remove the need for authentication, least-privilege scopes, auditability, and private-resource cache isolation.

## Transport and operational lifecycle

No transport is selected because no adapter is approved.

| Transport | Appropriate future use | Cost and constraints |
| --- | --- | --- |
| STDIO | A local agent launches a consumer-owned adapter process | Process packaging and lifecycle, environment-based credentials, local filesystem/repository access; not a shared remote catalog |
| Streamable HTTP | Multiple clients need a shared remote contract catalog | Independently operated endpoint, TLS, authentication/authorization, Origin validation, reverse-proxy behavior, request limits, monitoring, and incident handling |

The current MCP specification revision (2026-07-28) makes the protocol stateless and defines Streamable HTTP around per-request POSTs, with optional request-scoped SSE and a separate subscription stream for change notifications. This is simpler than older session-based revisions, but it is still an independently operated service. The 2026-07-28 protocol version is independent of this package's API versions and manifest format version; the adapter would have to preserve all three version dimensions without conflating them.

A local STDIO process would not improve the existing same-repository workflow: it would wrap file reads that the agent can already perform. A remote Streamable HTTP service would add infrastructure without a demonstrated consumer.

## Caching, freshness, and failure model

The 2026-07-28 MCP specification defines `ttlMs` and `cacheScope` on resource list/read results. Those hints can help a remote catalog reduce repeated reads, but they do not prove that the underlying contract is current.

If a future adapter is justified:

1. Each response must identify the manifest format version, API version range, source revision/commit, and the exact OpenAPI artifact version.
2. Private resources must use private cache scope and must never be placed in a shared intermediary cache.
3. Cache TTL must be bounded by the source's freshness model; contract changes should trigger invalidation or a resource-changed notification where supported.
4. Missing, stale, malformed, unsupported, or internally inconsistent artifacts must return an explicit failure. Never silently substitute the latest API version, a different schema, or an inferred migration target.
5. A lifecycle record with no `replacement_version` remains a no-successor declaration. The adapter must not invent one.
6. MCP protocol negotiation failure must remain distinct from an unsupported API version or manifest format.

The current Git snapshot and CI checks already provide stronger source pinning for the repository-local workflow than a live service with a time-based cache.

## Dependency and packaging policy

- No MCP dependency or extra is added to `django-api-versioning`.
- No model SDK, agent framework, public endpoint, telemetry service, or network call is added to the core runtime.
- If a concrete remote-discovery use case appears, prefer a separately versioned adapter package (for example, a consumer-owned integration or a distinct companion project). Do not make the core package import or depend on an MCP SDK.
- Keep the manifest schema protocol-neutral. MCP Resources may wrap the existing JSON and OpenAPI artifacts; they must not define a second contract model.
- Pin and test a supported MCP protocol revision and SDK version in that separate adapter. Maintain a compatibility matrix for clients/transports only if actual consumers require it.

## Go/no-go criteria

**No-go now.** The current direct artifact workflow is simpler, more deterministic, and already tested. No concrete consumer workflow has been found that is materially safer or simpler through MCP.

Re-open the decision only when a consumer demonstrates at least one of these needs with an acceptance test:

- Multiple independent agent clients require remote discovery from one centrally governed catalog.
- Contract resources must be filtered per authenticated principal without granting repository access.
- Consumers need contract-change notifications across repositories and cannot use existing Git/CI artifacts or repository events.
- A documented MCP client integration measurably reduces integration work or prevents a failure that direct JSON/OpenAPI consumption cannot reasonably address.

Any future go proposal must remain read-only by default, scope resource visibility by authorization, define freshness and failure behavior, and be implemented outside the core runtime. Tools require a separate concrete action use case and are not part of this proposal.

## Sources reviewed

- [MCP 2026-07-28 specification overview](https://modelcontextprotocol.io/specification/2026-07-28/basic)
- [MCP Resources: application-driven consumption, listing, reading, and cache metadata](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)
- [MCP HTTP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
- [MCP transports overview](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)
- [MCP Streamable HTTP transport and security requirements](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
- [MCP 2026-07-28 changelog: statelessness, caching, and authorization changes](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- [Official MCP Registry overview](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/about.mdx) — registry availability is evidence of a maintained discovery ecosystem, not evidence that this package needs an adapter.
