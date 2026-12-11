---
name: release
description: Prepare and publish an explicitly authorized package version through a reviewed main-branch pull request.
---

# Release

Use only when the user explicitly authorizes a concrete package version, such as `release 0.4.0`. This skill does not grant permission to choose a version, merge an unrelated PR, move an existing tag, or publish an unspecified release.

## Preconditions

- The requested version is explicit and follows the policy in [CONTRIBUTING.md](../../../CONTRIBUTING.md).
- `main` is the default branch and synchronized with `origin/main`.
- The working tree is clean before creating a release branch.
- The target version tag does not already exist locally or remotely.
- The release is authorized; changes still reach `main` through a pull request.

## Workflow

1. Read [the complete release procedure](references/release-procedure.md).
2. Create one short-lived `chore/release-X.Y.Z` branch from the latest `main` through the GitHub Connector; do not clone the repository or create a long-lived release branch.
3. Prepare the version bump, dated changelog entry, and approved documentation updates as one coherent change.
4. Commit the release metadata and open a PR targeting `main` through the GitHub Connector. Do not run `make release`, local interactive release scripts, or local push scripts in this automated path. Use Gateway only for the repository-owned preflight dispatch and protected tag/ref operation when the Connector lacks those actions.
5. Require the always-running `PR gate` to pass for the exact latest PR head SHA. The gate invokes every path-relevant reusable workflow; a skipped child job is acceptable only when the path classifier marks that scope unchanged. Independently inspect CodeQL results for source changes and fix newly introduced actionable findings before merge.
6. After the PR is merged, read `.github/agent-gateway.json` and load the canonical Gateway Skill from its pinned `gateway_ref` and `gateway_skill_version`. Qualify the exact target installation with Gateway GH-022 for `contents:write`, `actions:write`, and `administration:write`. Then dispatch `.github/workflows/release-preflight.yml` through Gateway `workflow.dispatch`, passing the approved version and exact current `main` SHA; require the correlated run to complete successfully on that SHA.
7. Create the annotated `vX.Y.Z` tag at that exact SHA through Gateway `rest.tags.create`. For `v*` tags, the pinned Gateway operation requests `contents:write` plus `administration:write` for the target-scoped App token so the existing RepositoryRole:admin tag-creation rule can authorize the operation; ordinary tags remain Contents-only. Gateway performs only the Git tag/ref operation; the repository retains all release policy and logic. Never add a ruleset bypass actor, modify rulesets, move/delete a tag, force-push, or weaken protection. If GitHub rejects the App under the active tag ruleset, stop without publishing.
8. Verify the exact tag object/target and the tag-triggered `.github/workflows/publish.yml` run. That existing workflow remains responsible for artifact validation, PyPI OIDC publication, and GitHub Release creation. Verify the version-specific PyPI endpoint and GitHub Release before reporting publication success.

## Never

- Never use a permanent audit, development, or release branch; `main` is the only long-lived branch.
- Never push release-preparation commits directly to `main`.
- Never tag an unmerged branch or a commit that is not an ancestor of `origin/main`.
- Never bypass a failed compatibility, build, or publication gate.
- Never claim PyPI publication without verifying the version-specific PyPI JSON endpoint.
- Never expose credentials, tokens, private keys, or secret-bearing command output.
- Never edit article content without explicit user approval; release authorization alone does not authorize prose changes.
