# Agent Capability Status

This file records observed repository-specific availability. It does not change the standard Gateway policy or grant permissions.

## Repository-local execution

- Standard Gateway policy/workflow/scripts: installed on `main` at `23a15c1e0d7d14ef113be32d876308c89f2693bc`.
- Pinned Gateway revision: `354fb3ceb133764a8842abcb1f9d8f0879bf51f9` (immutable; task-v1 schema and workflow reviewed).
- Trusted requester: GitHub actor ID `6056661`.
- Task types: `inspect`, `test`, `build` only; read-only and secret-free.
- End-to-end state: `AVAILABLE_VERIFIED`; the exact-head inspect smoke test completed successfully (evidence below).

## Verified Gateway smoke test

- Request ID: `bootstrap-20261206-001`
- Request Issue: [#332](https://github.com/mojtaba-arvin/django-api-versioning/issues/332) (closed as completed)
- Workflow run: [#47692532450](https://github.com/mojtaba-arvin/django-api-versioning/actions/runs/47692532450)
- Task type: `inspect`
- Exact target SHA: `23a15c1e0d7d14ef113be32d876308c89f2693bc`
- Validation job: `Authenticate and validate task` — success
- Execution job: `Run repository-owned task script` — success
- Overall workflow conclusion: `success`
- The runner log confirms `GITHUB_TOKEN` permissions were `contents: read` and `metadata: read`; no write permission or secret was used.
- The repository-owned inspect script reported the same target SHA and enumerated the repository files without modifying the checkout.

### Canonical file blob SHAs at the verified target

| File | Blob SHA |
|---|---|
| `.github/agent-policy.json` | `5eeb9fd101885fcc001f91a6037a7817a1bf4af5` |
| `.github/workflows/agent-task.yml` | `500ea9df89ca8248f182ad1dd03b13730d27c66e` |
| `.github/agent-tasks/inspect.sh` | `de1927073a77276a51f6a035392008f89ad7475a` |
| `.github/agent-tasks/test.sh` | `edfdd9ad76788779f3a734e23f3c0f52c76450bf` |
| `.github/agent-tasks/build.sh` | `a93536ec2ad41fc37fecbc4d343697ad8602158c` |
| `.github/agent-capabilities.md` | `bf15b7af128b61d1782b19d6171e25c627499f12` |
| `AGENTS.md` | `3d85409e0bbc1c9b8b9ced31d6eefecb0b55dc4b` (6,473 characters; within the 6,500-character validator limit) |

## GitHub operations

| Operation | Observed state | Scope |
|---|---|---|
| Add/remove Issue labels | `SUPPORTED_CONNECTOR_DIRECT` | The connected GitHub integration exposes add/remove Issue-label operations. Use existing labels and verify read-back. |
| Create repository label definition | `AVAILABLE_VERIFIED` | Central Gateway GH-006 `rest.labels.create` completed against this repository through the Gateway Issue Inbox; the created label was read back from the target repository. No target-local label workflow or policy is used. |
| Workflow dispatch | `AVAILABLE_VERIFIED_VIA_GATEWAY` | The direct connected integration does not expose workflow dispatch. Use central Gateway GH-001 with Actions: write on the exact target installation, an allowlisted workflow, and run correlation; dispatch acceptance is not workflow success. |
| Branch deletion | `LIMITED_VIA_GATEWAY` | Central Gateway GH-005 checks expected SHA, default/protected status, active rulesets, and open-PR references. GitHub's delete-ref endpoint is non-atomic; never delete the default/protected branch or a branch used by an open PR. The local branch-cleanup workflow remains a separate closed-PR cleanup path. |
| PyPI/GitHub release | `RELEASE_BLOCKED_TAG_PROTECTION` | `make release` is a local interactive entry point and is not safe to invoke from task-v1. Existing `publish.yml` publishes only after a `v*` tag push. The active release-tag ruleset currently has a RepositoryRole bypass actor; the required independent `release-approval` Environment and separate Release App were not verified. The canonical privileged release template is not installed. No Agent release is enabled. |


## Verified central Gateway GH-006 smoke test

- Capability: repository label-definition creation through the central Gateway Issue Inbox.
- Gateway repository: [mojtaba-arvin/github-agent-gateway](https://github.com/mojtaba-arvin/github-agent-gateway).
- Gateway request Issue: [#494](https://github.com/mojtaba-arvin/github-agent-gateway/issues/494).
- Request ID: `gateway-20261208-django-label-create-01`.
- Operation: `rest.labels.create`.
- Exact target repository: `mojtaba-arvin/django-api-versioning`.
- Apply workflow run: [#48031454838](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/48031454838), Gateway result `status: ok`.
- Target read-back: `gateway-gh006-smoke-20261208`, color `1D76DB`, label ID `13389838379`; the public target labels collection returned the same ID, name, color, and description.
- Authorization: the Gateway derived the authenticated actor from the request Issue and minted the operation's scoped App token with Issues: write for this exact target repository.
- No target-local label workflow, label-specific request marker, repository-operations policy, PAT, or target-side Gateway credential is part of this flow.
- Retired local-workflow artifact cleanup: Gateway request [#496](https://github.com/mojtaba-arvin/github-agent-gateway/issues/496), Apply run [#48032007704](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/48032007704), result `ok`; deleted the old `gateway-smoke-test-20261207` label. A fresh labels-list read-back confirms the old label is absent and the new central-Gateway evidence label remains.

## Existing workflows retained

- `.github/workflows/agent-tooling.yml`: existing validation workflow; `workflow_dispatch` is declared but cannot be dispatched through the current connected integration.
- `.github/workflows/branch-cleanup.yml`: existing guarded closed-PR branch cleanup; no arbitrary delete operation is added.
- `.github/workflows/publish.yml`: existing tag-triggered PyPI Trusted Publishing and GitHub Release path; unchanged.

## Security decision

No target-local write permission, secret, PAT, or App credential was added. GH-006 writes are executed only by the central Gateway App with the minimum permission for this target repository. Release automation remains blocked rather than weakening the existing release-tag policy or inventing an approval identity.
