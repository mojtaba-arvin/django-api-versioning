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
| Create repository label definition | `UNVERIFIED` | Opt-in `repository-operations.yml` is pinned to template blob `0ca2ffc040b993cb9e1f7e3dfefcd2cb27fd5cf0` and validator commit `d3892bb26d1ade4aa2341bf74c5e965799ab0b94`; no end-to-end label-create run/read-back has yet been recorded. |
| Workflow dispatch | `NOT_AVAILABLE_IN_CONNECTED_INTEGRATION` | The current connected integration exposes no workflow-dispatch action. Standard Gateway task-v1 has no `actions: write`; a workflow's `workflow_dispatch` trigger does not grant the Agent dispatch access. |
| Branch deletion | `LIMITED_AUTOMATED_CLEANUP` | Existing `.github/workflows/branch-cleanup.yml` deletes same-repository branches only when their PR is closed and no open PR still uses them; it also runs on main pushes, a weekly schedule, and manual dispatch. The connected integration does not expose arbitrary branch deletion or workflow dispatch. Do not delete arbitrary branches through task-v1. |
| PyPI/GitHub release | `RELEASE_BLOCKED_TAG_PROTECTION` | `make release` is a local interactive entry point and is not safe to invoke from task-v1. Existing `publish.yml` publishes only after a `v*` tag push. The active release-tag ruleset currently has a RepositoryRole bypass actor; the required independent `release-approval` Environment and separate Release App were not verified. The canonical privileged release template is not installed. No Agent release is enabled. |

## Existing workflows retained

- `.github/workflows/agent-tooling.yml`: existing validation workflow; `workflow_dispatch` is declared but cannot be dispatched through the current connected integration.
- `.github/workflows/branch-cleanup.yml`: existing guarded closed-PR branch cleanup; no arbitrary delete operation is added.
- `.github/workflows/publish.yml`: existing tag-triggered PyPI Trusted Publishing and GitHub Release path; unchanged.

## Security decision

No write permission, secret, PAT, App credential, release workflow, tag bypass, or custom Gateway task type was added. Release automation remains blocked rather than weakening the existing release-tag policy or inventing an approval identity.
