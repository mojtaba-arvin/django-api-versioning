# GitHub Agent Capabilities — Standard Contract

This document defines the standard agent access and execution contract used by repositories bootstrapped with `github-repository-bootstrap`. Optional repository-operations capabilities are separate, explicitly enabled extensions; they do not customize or expand task-v1.

## Direct GitHub API operations

Use the connected GitHub integration directly for supported GitHub API operations, including repository metadata, Issues, comments, files, branches, commits, pull requests, labels, and governance reads/writes. These operations do not consume GitHub Actions runners.

A successful read does not prove write access. Report exact permission/API failures. Never ask for a PAT, App key, installation token, or secret.

### Operation-specific boundaries

| Operation | Standard capability | Required handling |
|---|---|---|
| Add/remove Issue labels | Connector-direct when the integration exposes the label operation and Issues: write is granted | Prefer existing labels; verify the final label set. This changes labels on Issues/PRs, not repository label definitions. |
| Create a repository label definition | Opt-in Gateway `label.create` repository operation; trusted actor only | One new label per request. Uses `Issues: write` plus `Contents: read` for protected policy checkout. Existing labels are never modified or deleted. No App key, PAT, or task-v1 write permission. |
| Dispatch a workflow | Not part of Gateway task-v1 | Use only an explicit connector workflow-dispatch action with Actions: write. A `workflow_dispatch` declaration alone does not grant dispatch access. Otherwise report `WORKFLOW_DISPATCH_NOT_AVAILABLE`. |
| Delete a branch | Not an arbitrary Gateway task | Use an explicit connector branch-delete action if exposed, or a pre-existing reviewed cleanup workflow limited to its documented scope. Re-read branch SHA/protection and open-PR references immediately before deletion. Never delete the default/protected branch or a branch used by an open PR. Otherwise report `BRANCH_DELETE_NOT_AVAILABLE`. |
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

## Optional repository operations

`label-create.yml` is the canonical Gateway template for the opt-in label-only workflow, installed in this repository as `.github/workflows/agent-label-create.yml`; it is separate from task-v1. The `label.create` operation is enabled only by `.github/repository-operations-policy.json`, validates a strict `agent-label-create:v1` request, binds the preview to the trusted actor/event/policy/default-branch state, and reads the created label back. The canonical template blob is `5eb8a2fa965ae098bf2c853c3fe6ca3b65918e9a`; its validator source is pinned to immutable Gateway commit `d3892bb26d1ade4aa2341bf74c5e965799ab0b94`. It cannot update/delete labels or run arbitrary API requests. The target policy and workflow are protected by normal PR governance. This dedicated profile contains only preview and label-apply jobs. Preview uses `contents: read` and `issues: read`; apply uses `contents: read` and `issues: write`. It does not include workflow dispatch, branch deletion, `actions: write`, `contents: write`, or a privileged Environment.

## Privileged operations

The standard task-v1 Gateway remains limited to inspect/test/build. Canonical privileged templates are distributed separately:
- `metadata-admin.yml`: Description and Topics only, using a single-repository Metadata App token limited to Administration:write and Metadata:read.
- `python-pypi-release.yml`: the fixed Python/PyPI profile only, using a separate single-repository Release App token limited to Contents:write and Metadata:read; it creates an annotated tag and delegates publication to the existing Trusted Publishing/OIDC workflow.

These templates are **not part of the ordinary bootstrap baseline** and must not be installed automatically. Install one only after the owner explicitly requests that capability and the target repository's dedicated GitHub Actions Environment has required independent reviewers, Prevent self-review, and protected-default-branch deployment restrictions. The reviewer identity must be inaccessible to the Agent's connected identity. App installation must be selected-repository-only; private keys and sentinels must exist only as Environment secrets. Tag rulesets must remain protected with no bypass actors.

If those live settings cannot be verified, keep the capability uninstalled and report `BLOCKED_NO_INDEPENDENT_APPROVER`, `BLOCKED_TAG_PROTECTION`, or `UNVERIFIED` as applicable. A template, schema, successful preview, or GitHub App permission alone does not establish operational availability. Continue to report `METADATA_ADMIN_NOT_IMPLEMENTED` or `RELEASE_NOT_IMPLEMENTED` until the target-specific protected workflow, exact digest-bound approval, adversarial tests, and exact read-back have all been verified.

Never add privileged operations to task-v1, expose privileged credentials to the Agent, reuse the Metadata App for releases, or grant write permissions to ordinary Gateway task jobs.

## Actions disabled

If Actions are disabled, keep the canonical files and policy unchanged, report `NOT_ENABLED`, and continue using connector-direct GitHub API operations where available. Never route execution through the private `commands` repository or another repository.
