# GitHub Agent Capabilities — Standard Contract

This document defines the same agent access and execution contract used by every repository bootstrapped with `github-repository-bootstrap`. Do not customize its policy, permissions, workflow, task types, or scripts for an individual project.

## Direct GitHub API operations

Use the connected GitHub integration directly for supported GitHub API operations, including repository metadata, Issues, comments, files, branches, commits, pull requests, labels, and governance reads/writes. These operations do not consume GitHub Actions runners.

A successful read does not prove write access. Report exact permission/API failures. Never ask for a PAT, App key, installation token, or secret.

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

## Privileged operations

The standard task-v1 Gateway remains limited to inspect/test/build. Canonical privileged templates are distributed separately:
- `metadata-admin.yml`: Description and Topics only, using a single-repository Metadata App token limited to Administration:write and Metadata:read.
- `python-pypi-release.yml`: the fixed Python/PyPI profile only, using a separate single-repository Release App token limited to Contents:write and Metadata:read; it creates an annotated tag and delegates publication to the existing Trusted Publishing/OIDC workflow.

These templates are **not part of the ordinary bootstrap baseline** and must not be installed automatically. Install one only after the owner explicitly requests that capability and the target repository's dedicated GitHub Actions Environment has required independent reviewers, Prevent self-review, and protected-default-branch deployment restrictions. The reviewer identity must be inaccessible to the Agent's connected identity. App installation must be selected-repository-only; private keys and sentinels must exist only as Environment secrets. Tag rulesets must remain protected with no bypass actors.

If those live settings cannot be verified, keep the capability uninstalled and report `BLOCKED_NO_INDEPENDENT_APPROVER`, `BLOCKED_TAG_PROTECTION`, or `UNVERIFIED` as applicable. A template, schema, successful preview, or GitHub App permission alone does not establish operational availability. Continue to report `METADATA_ADMIN_NOT_IMPLEMENTED` or `RELEASE_NOT_IMPLEMENTED` until the target-specific protected workflow, exact digest-bound approval, adversarial tests, and exact read-back have all been verified.

Never add privileged operations to task-v1, expose privileged credentials to the Agent, reuse the Metadata App for releases, or grant write permissions to ordinary Gateway task jobs.

## Actions disabled

If Actions are disabled, keep the canonical files and policy unchanged, report `NOT_ENABLED`, and continue using connector-direct GitHub API operations where available. Never route execution through the private `commands` repository or another repository.


## Optional GitHub operations (not part of task-v1)

Issue labels remain connector-direct. Do not install a second privileged label executor.

The target repository may opt into the Gateway repository-operations workflow only through a reviewed PR and an explicit protected policy:

- workflow.dispatch: exact allowlisted workflow path, protected default branch only, typed/regex-bounded inputs, executor-owned request ID, exact workflow-run read-back. The apply job receives Actions: write only.
- branch.delete: one branch and full expected SHA; rejects default/protected branches, stale SHA, and open PR head/base references; requires an independent reviewer in the protected github-admin Environment, Prevent self-review, default-branch-only deployment restrictions, and exact-ref absence read-back. The apply job receives Contents: write only for the deletion operation.
- Keep branch_deletion.enabled=false unless the owner explicitly enables it after reviewing the GitHub REST API limitation: delete-ref has no atomic compare-and-delete SHA precondition, so an external push can race the final check.

Report these independently as NOT_INSTALLED, BLOCKED_NO_INDEPENDENT_APPROVER, AVAILABLE_VERIFIED, or UNVERIFIED. Never add write permissions to agent-task.yml.

## Optional Python/PyPI release

The release capability is separate from the standard baseline and is installed only after explicit user authorization and live compatibility checks. It requires both:
- .github/workflows/agent-python-pypi-release.yml
- .github/workflows/release-qualification.yml

The release preview dispatches a read-only full quality qualification on the exact current protected default-branch SHA. Only after an independent release-approval Environment approval does the separate target-only Release App create the exact annotated tag; the existing publisher performs Trusted Publishing/OIDC and PyPI read-back. Require static package metadata, exact changelog heading, lockfile, release-evidence verifier, protected tag rules, independent reviewer/Prevent self-review, and the Release App's minimal Contents: write scope. No make release command is executed by task-v1.

Report release as RELEASE_NOT_IMPLEMENTED, RELEASE_TEMPLATE_INSTALLED, RELEASE_PREFLIGHT_VERIFIED, RELEASE_AWAITING_OWNER_APPROVAL, TAG_CREATED, PUBLISHED, or FAILED. A workflow file or successful qualification alone does not mean a package was released.
