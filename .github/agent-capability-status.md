# Agent Capability Status

This file records observed repository-specific availability. It does not change the standard Gateway policy or grant permissions.

## Repository-local execution

- Standard Gateway policy/workflow/scripts: installed by this change; active on the protected default branch after merge.
- Pinned Gateway revision: `354fb3ceb133764a8842abcb1f9d8f0879bf51f9` (immutable; task-v1 schema and workflow reviewed).
- Trusted requester: GitHub actor ID `6056661`.
- Task types: `inspect`, `test`, `build` only; read-only and secret-free.
- End-to-end state: `UNVERIFIED` until a harmless inspect request completes and its exact workflow run, request ID, target SHA, and result are read back.

## GitHub operations

| Operation | Observed state | Scope |
|---|---|---|
| Add/remove Issue labels | `SUPPORTED_CONNECTOR_DIRECT` | The connected GitHub integration exposes add/remove Issue-label operations. Use existing labels and verify read-back. |
| Workflow dispatch | `NOT_AVAILABLE_IN_CONNECTED_INTEGRATION` | The current connected integration exposes no workflow-dispatch action. Standard Gateway task-v1 has no `actions: write`; a workflow's `workflow_dispatch` trigger does not grant the Agent dispatch access. |
| Branch deletion | `LIMITED_AUTOMATED_CLEANUP` | Existing `.github/workflows/branch-cleanup.yml` deletes same-repository branches only when their PR is closed and no open PR still uses them; it also runs on main pushes, a weekly schedule, and manual dispatch. The connected integration does not expose arbitrary branch deletion or workflow dispatch. Do not delete arbitrary branches through task-v1. |
| PyPI/GitHub release | `RELEASE_BLOCKED_TAG_PROTECTION` | `make release` is a local interactive entry point and is not safe to invoke from task-v1. Existing `publish.yml` publishes only after a `v*` tag push. The active release-tag ruleset currently has a RepositoryRole bypass actor; the required independent `release-approval` Environment and separate Release App were not verified. The canonical privileged release template is not installed. No Agent release is enabled. |

## Existing workflows retained

- `.github/workflows/agent-tooling.yml`: existing validation workflow; `workflow_dispatch` is declared but cannot be dispatched through the current connected integration.
- `.github/workflows/branch-cleanup.yml`: existing guarded closed-PR branch cleanup; no arbitrary delete operation is added.
- `.github/workflows/publish.yml`: existing tag-triggered PyPI Trusted Publishing and GitHub Release path; unchanged.

## Security decision

No write permission, secret, PAT, App credential, release workflow, tag bypass, or custom Gateway task type was added. Release automation remains blocked rather than weakening the existing release-tag policy or inventing an approval identity.
