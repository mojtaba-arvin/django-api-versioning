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

<!-- github-agent-gateway:required-operation-routing:start -->
## Required operation routing — do not stop at Connector capability gaps

### Canonical Gateway lifecycle Skill

For an existing Gateway installation, first read `.github/agent-gateway-skill.json`. Resolve the configured source repository through the exact `repository_config` and `repository_field` in that lock; resolve the pin through `source.ref_field`, then load `source.path` at the exact immutable `source.ref`. Confirm that `source.ref` equals `.github/agent-gateway.json`'s `gateway_ref`, and that the lock's `version` matches `VERSION` at that same source commit. Never load a floating branch/tag or silently substitute a local copy. A missing lock is expected during first-time INSTALL: use only the already-loaded, immutable, qualified Skill source and the operator-selected Gateway repository, then create the lock in the installation PR. Never infer or silently default the source repository. If an existing lock, configured repository, or pin is inconsistent, report the exact audit state and do not perform an upgrade until source qualification succeeds.

This section is an installed consumer instruction. Follow it even when the canonical Gateway Skill is not loaded in the current conversation.

**Choose the execution path from the requested operation's meaning, not from the list of direct GitHub Connector actions.** A missing direct action for a privileged operation is a reason to use the central Gateway, not a reason to abandon the task or improvise a raw API/CLI mutation.

### Routing decision

1. Classify the requested action before checking tool availability:
   - Routine collaboration and ordinary reads (read files, inspect Issues/PRs, create/comment on Issues/PRs, apply an existing Issue label) may use the connected GitHub integration when supported and authorized.
   - Privileged repository administration (delete a branch/ref, change repository metadata/template flag, manage rulesets or milestones, manage Environments, dispatch an allowlisted workflow, or another operation in the Gateway catalog) must be evaluated against the central Gateway catalog first.
   - Repository-local inspect/test/build execution uses task-v1 only.
2. For a privileged operation, read `.github/agent-gateway.json`. Its `gateway_repository` is the operator-selected Gateway Issue Inbox. Do not infer it from the target owner, the current repository, a prior unrelated conversation, or the upstream author's repository. If it is null/missing/invalid, stop before any Inbox write and ask the operator for the exact `OWNER/REPOSITORY`; do not silently fall back to upstream.
3. Inspect the configured Gateway's live `docs/product/capabilities.md` and `gateway/api_contract.py`. If the exact operation is registered, continue through Gateway even when the active direct Connector does not expose a matching delete/admin action. Do not invent a direct tool name or report that the operation is impossible solely because the Connector lacks it.
4. Before creating an Issue, use the authenticated GitHub integration to read actual metadata and `visibility` for both the configured Gateway and exact target. A public Gateway may receive only a positively verified public target. For private/internal/unknown targets, do not disclose the target identifier, ref, SHA, or payload in a public Inbox. Use an authorized private Gateway if configured; otherwise stop with the precise privacy blocker. Never rely on post-submission redaction.
5. Confirm the target is included in the Gateway App installation, the current GitHub actor is trusted by that Gateway, and the App has the exact minimum permissions for the operation. Missing grants or unknown state fail closed; never broaden permissions or bypass target protections.
6. Create exactly one Issue in the configured Gateway repository using `gateway-request:v1`, the exact registered operation and parameters, and a unique request ID. Do not put credentials or actor identity in the body.
7. Read the same Issue until its `gateway-result:v1` comment contains the same request ID and a terminal result. A preview, dispatch, or queued workflow is not success. Do not create a duplicate request while the original outcome is pending or ambiguous.
8. Independently perform target read-back by reading the target resource after a mutation when supported. For workflow dispatch, correlate the exact target run and verify its terminal conclusion. Report the exact result and any remaining race/verification limitation.

If the exact operation is not in the live Gateway registry, state the missing capability precisely. Do not substitute a direct connector/API/CLI mutation unless the user explicitly authorizes that fallback or Gateway is ineligible and the operation is not required to pass through Gateway.

### Task-v1 is not the privileged Gateway

The installed target-local task-v1 workflow is limited to `inspect`, `test`, and `build`, with `contents: read` and no secrets. It cannot delete refs or perform repository administration. Never try to extend it for privileged operations.

The Gateway Issue Inbox is not a native ChatGPT tool or MCP endpoint. ChatGPT uses the authenticated GitHub integration to create/read Issues in the configured Gateway repository. If that integration cannot access the configured Inbox, report that exact transport blocker; do not claim the Gateway was invoked.


### GH-022 — Gateway instance qualification

- **Operation:** `gateway.instance.qualify` over Gateway Protocol v1.
- **Purpose:** qualify the operator-selected Gateway repository, immutable commit and Skill version, exact target repository, and the target's App installation before a Bootstrap parent consumes Gateway-owned files or performs a later operation.
- **Parameters:** the complete non-secret `instance_config` from `schemas/gateway-instance-config-v1.schema.json` plus an explicit `required_permissions` map. The numeric App ID is identity metadata, not a credential. Never include a token, private key, JWT, installation ID, or actor identity in the request.
- **Verification:** the protected Gateway workflow uses its read-only token for Gateway source reads and its exact-target App installation token for target metadata and `GET /installation/repositories`. The App ID and installation ID come from the protected token-mint action outputs. The operation never calls JWT-only `GET /installation` with an installation token.
- **Result:** require top-level `status: ok` and `data.qualification.status: GATEWAY_INSTANCE_QUALIFIED`; compare the returned Gateway ID/SHA/Skill version, App ID, target ID, installation ID, and explicit permission map. Every failure or mismatch stops the parent flow.
- **Safety:** GET-only; no target Issue, ref, commit, PR, workflow run, settings, or merge is created. A public Gateway qualifies public targets only; private/internal/unknown targets require an explicitly configured private Gateway and never fall back to a public Inbox.
- **Boundary:** qualification is not authorization for a later mutation. The parent still applies its own policy and obtains explicit user intent for high-impact actions.


### GH-025 — fixed process-pause flag

- **Operations:** `repository.process_pause.get` and `repository.process_pause.set` through the configured Gateway Inbox.
- **Fixed scope:** only the non-secret `NEW_WORK_PAUSED` boolean; no caller-supplied variable names, arbitrary values, variable listing, or secret access.
- **Permissions:** Actions:read for get; Actions:write for high-risk set, with explicit owner intent and Gateway manual review.
- **Verification:** require minimized boolean read-back; do not treat dispatch acceptance as variable-update success.
<!-- github-agent-gateway:required-operation-routing:end -->
