# GitHub Agent Capabilities — Standard Contract

This document defines the standard agent access and execution contract used by repositories bootstrapped with `github-repository-bootstrap`. Central Gateway API capabilities are separate from the repository-local read-only task runner; they do not customize or expand the task runner.

## Direct GitHub API operations

Use the connected GitHub integration directly for supported GitHub API operations, including repository metadata, Issues, comments, files, branches, commits, pull requests, Issue-label assignment, and governance reads. Repository label-definition writes use Gateway GH-006. These operations do not consume GitHub Actions runners.

A successful read does not prove write access. Report exact permission/API failures. Never ask for a PAT, App key, installation token, or secret.

### Operation-specific boundaries

| Operation | Standard capability | Required handling |
|---|---|---|
| Add/remove Issue labels | Connector-direct when the integration exposes the label operation and Issues: write is granted | Prefer existing labels; verify the final label set. This changes labels on Issues/PRs, not repository label definitions. |
| Create a repository label definition | Gateway GH-006 `rest.labels.create` | Uses the Gateway App's scoped Issues: write permission; verifies the created label. Use `rest.labels.update/delete` only when explicitly requested. No target-local workflow or policy is required. |
| Dispatch a workflow | Gateway GH-001 `workflow.dispatch` | Uses an explicit allowlist, default-branch ref, schema-validated inputs, and exact run correlation. Dispatch acceptance is not workflow success; inspect the correlated run. |
| Delete a branch | Gateway GH-005 `rest.refs.delete` | Requires exact expected SHA and checks default/protected status, active rulesets, and open-PR references. GitHub's delete-ref API is non-atomic; never delete the default/protected branch or a branch used by an open PR. If an independent target-side reviewer is required, use a separately protected approval workflow rather than assuming trusted-actor authorization is equivalent. |
| Publish a release | Not part of ordinary Bootstrap/task-v1 | Never execute interactive `make release` through inspect/test/build. Use only the separate privileged Python/PyPI release executor after all independent-approval, tag-protection, exact-source, registry, and read-back gates pass. Otherwise report the exact release blocker. |

Bootstrap persists these boundaries; it does not create connector tools, grant Actions: write, or turn the standard Gateway into a generic GitHub API proxy.

## Standard repository-local execution

Every repository receives the same public [GitHub Agent Gateway](https://github.com/mojtaba-arvin/github-agent-gateway) integration and the same canonical files:

- `.github/agent-policy.json`
- `.github/workflows/agent-task.yml`
- `.github/agent-tasks/inspect.sh`
- `.github/agent-tasks/test.sh`
- `.github/agent-tasks/build.sh`

The policy uses the same reviewed immutable Gateway SHA, the same authenticated owner numeric GitHub actor ID, and exactly these task types: `inspect`, `test`, and `build`.

The workflow is identical in every repository. It validates Issue/Issue-comment task envelopes and invokes only the fixed generic script for the selected task type. Generic scripts autodetect common repository conventions; they are not edited for individual projects and fail closed when no supported convention is detected.

## Security and permissions

- GitHub Actions task jobs have `contents: read` only.
- Validation and execution receive no repository or environment secrets.
- No PAT, GitHub App key, installation token, write token, central secret, private control repository, external runner, MCP server, API gateway, hosted service, permanent worker, or cross-repository dispatch is used.
- Authenticated identity comes from `github.actor_id`, not task text.
- The policy, workflow, and scripts stay on the protected default branch and are changed only through the repository's normal PR governance.
- Task requests must use the strict `agent-task:v1` JSON contract with a full immutable target commit SHA.

## Operational availability

The policy and files remain identical even when Actions are unavailable. Record the observed state without changing the baseline:

- `AVAILABLE_VERIFIED`: harmless task completed and exact run/result were read back.
- `AVAILABLE_LIMITED`: standard integration exists but an evidenced organization/plan limitation prevents full operation.
- `NOT_ENABLED`: GitHub Actions are disabled in this repository or by organization policy.
- `NOT_GRANTED`: the connected GitHub integration cannot create the request Issue/comment or a required repository permission is denied.
- `UNVERIFIED`: canonical files exist but no successful end-to-end run/read-back exists.
- `NOT_IMPLEMENTED`: one or more canonical files are missing or differ from the standard.

Record the Gateway SHA, canonical file hashes, task request ID, exact workflow run ID, requested target SHA, conclusion, and result read-back. A file or template alone is not proof of availability.

## Task request format

Submit the following as the complete body of a non-PR Issue or Issue comment, replacing only the unique request ID and full target commit SHA:

```text
agent-task:v1
{
  "schema_version": 1,
  "request_id": "task-20261206-000001",
  "task_type": "inspect",
  "ref": "0123456789abcdef0123456789abcdef01234567"
}
```

Do not add prose, Markdown fences, shell commands, URLs, actor IDs, or extra fields.

## Gateway API operations

Repository label definitions, allowlisted workflow dispatch, guarded branch deletion, and repository metadata updates are executed through the central Gateway Issue Inbox using `gateway-request:v1`. This repository does not implement label-definition writes locally; all such operations use the central Gateway.

- GH-006: `rest.labels.list/create/update/delete` for repository label definitions.
- GH-001: `workflow.dispatch` for allowlisted workflows with typed inputs and exact run correlation.
- GH-005: `rest.refs.delete` with expected-SHA and protection/PR preflight. The delete operation is not an atomic compare-and-delete.
- GH-012: `rest.repository.metadata.get/update` for description and Topics.
- GH-019: Environment metadata inspection and guarded deletion of unused Environments; never use it to remove an active approval gate.

The target repository must be included in the Gateway GitHub App installation. The Gateway derives the authenticated actor, scopes the App token to this exact repository, enforces the registered operation's permission set, and publishes a sanitized result. Do not copy a Gateway App key, PAT, installation token, or secret into this repository.

## Repository metadata administration

Repository description and Topics management use the central GitHub Agent Gateway capability GH-012. Submit the registered `rest.repository.metadata.get/update` operations through the Gateway Issue Inbox; the target repository does not store Gateway credentials or run a separate metadata administration workflow.

- Read metadata with `rest.repository.metadata.get`.
- Update description and/or the complete Topics list with `rest.repository.metadata.update`.
- Submit the `gateway-request:v1` envelope to the Gateway repository's Issue Inbox.
- The Gateway derives the authenticated actor, scopes its App token to this exact target repository, applies the registered operation, and verifies the result.
- The Gateway App installation must include this repository. Reads require Metadata: read; writes require Administration: write.
- Topics updates replace the full list. Read current Topics first, preserve entries that should remain, and verify the resulting list.

The GH-012 capability and current acceptance evidence are documented in the [Gateway capability catalog](https://github.com/mojtaba-arvin/github-agent-gateway/blob/main/docs/product/capabilities.md#capability-status). If an independent human approval is required for a particular metadata change, keep that policy separate from the generic Gateway metadata operation.

## Python/PyPI release

The optional Python/PyPI release workflow is a separate capability and is not part of task-v1. Do not install a release workflow or configure release-specific secrets/Environments unless release automation is explicitly enabled and its independent approval, tag protection, and publication read-back have been verified.

## Actions disabled

If Actions are disabled, keep the canonical files and policy unchanged, report `NOT_ENABLED`, and continue using connector-direct GitHub API operations where available. Never route execution through the private `commands` repository or another repository.
