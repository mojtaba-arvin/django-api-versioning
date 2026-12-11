# Changelog

## [Unreleased]

## [1.6.0] - 2026-12-11

### Added
- Add optional maintainer-authored migration metadata to API contract manifests.
- Add an executable consumer example for manifest loading, explicit API-version selection, versioned OpenAPI validation, and migration checks. The example fails closed when the expected version or contract is absent.

### Changed
- Publish Manifest v2 with optional migration metadata while keeping runtime migration behavior unchanged.

### Documentation
- Document agent-safe API evolution and record the MCP adapter evaluation no-go decision; no MCP runtime dependency, server, or public endpoint is introduced.

## [1.5.0] - 2026-12-06

### Added
- Add versioned API contract manifests with deterministic JSON output and schema validation.
- Add explicit manifest export and consumer-facing contract metadata.

### Changed
- Improve compatibility checks and release verification for versioned API contracts.
