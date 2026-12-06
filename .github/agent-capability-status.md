# Agent Capability Status

This file records observed repository-specific availability. It does not change standard task-v1 permissions or grant credentials.

## Repository-local execution

- Standard Gateway policy/workflow/scripts remain canonical and read-only.
- Pinned Gateway revision: `cc46b0a986165b0461ace39a54b49ea51bdd609e`.
- Trusted requester: GitHub actor ID `6056661`.
- Task types: `inspect`, `test`, `build` only; no task-v1 write permission.
- Last verified end-to-end inspect request: `bootstrap-20261206-001`, Issue #332, run [#47692532450](https://github.com/mojtaba-arvin/django-api-versioning/actions/runs/47692532450), target SHA `23a15c1e0d7d14ef113be32d876308c89f2693bc`, conclusion `success`.

## Canonical files and operation extensions

- Standard task policy, workflow, and scripts are unchanged except for the reviewed immutable Gateway pin.
- `.github/workflows/repository-operations.yml` is installed from the Gateway template.
- `.github/repository-operations-policy.json` allowlists only `.github/workflows/agent-tooling.yml` for workflow dispatch; ref is fixed to the protected default branch and the only input is the executor-owned request ID.
- `.github/workflows/agent-tooling.yml` exposes the required correlation input and uses it in `run-name`; it performs repository policy/tooling validation and has no write permission.
- Branch deletion is opt-in enabled in policy but remains fail-closed: the apply job requires an independent required reviewer, Prevent self-review, and a deployment branch policy limited to the protected default branch. It rejects protected/default branches, stale SHAs, and branches referenced by open PRs.
- These new operations remain `UNVERIFIED` until exact workflow-run and branch-deletion read-back evidence is recorded.

## GitHub operations

| Operation | State | Scope |
|---|---|---|
| Add/remove Issue labels | `SUPPORTED_CONNECTOR_DIRECT` | Use the connected GitHub integration and verify the final label set. |
| Workflow dispatch | `INSTALLED_UNVERIFIED` | Only `.github/workflows/agent-tooling.yml` is allowlisted; no arbitrary workflow, ref, or input dispatch. |
| Branch deletion | `INSTALLED_UNVERIFIED` | One exact branch and expected SHA; default/protected/open-PR references are rejected; independent Environment approval and post-delete read-back are required. |
| PyPI/GitHub release | `RELEASE_BLOCKED_TAG_PROTECTION` | Last observed tag ruleset included a RepositoryRole bypass actor. Do not install/enable the release executor or change tag protection until the live ruleset is re-read and reconciled without bypassing or weakening protection. |

## Existing workflows retained

- `.github/workflows/agent-tooling.yml`: now has a correlation input for the one allowlisted workflow dispatch; it remains read-only.
- `.github/workflows/branch-cleanup.yml`: existing guarded cleanup for branches whose PRs are closed and which have no open PR references. It remains unchanged.
- `.github/workflows/publish.yml`: existing tag-triggered PyPI Trusted Publishing and GitHub Release path; unchanged.
- `.github/workflows/agent-python-pypi-release.yml` and `.github/workflows/release-qualification.yml`: intentionally not installed while tag protection is unresolved.

## Security decision

No PAT, App private key, installation token, write permission in task-v1, tag bypass, force push, or protection weakening was introduced. Workflow dispatch is isolated to the read-only agent-tooling workflow. Branch deletion is guarded by exact state checks and independent Environment approval. Release remains blocked until the tag ruleset is verified and compatible.
