# Package release procedure

This procedure applies only after the user explicitly authorizes a concrete version `X.Y.Z`. The only long-lived branch is `main`; a release uses one temporary `release/vX.Y.Z` branch and one reviewed PR.

## 1. Verify the release target and create the branch

Start from a clean checkout. Preserve unrelated work.

```bash
git status --short
test -z "$(git status --porcelain)" || { echo "Working tree must be clean before switching branches." >&2; exit 1; }
git fetch origin --prune --tags
git switch main
git pull --ff-only origin main
git status --short
```

Stop if the working tree is not clean or if local `main` cannot be fast-forwarded.

Read the old version, set the explicitly authorized version, reject an existing tag, and create the release branch from the latest main:

```bash
OLD_VERSION=$(sed -n 's/^version[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' pyproject.toml | head -n 1)
[ -n "$OLD_VERSION" ] || { echo "Could not read package version from pyproject.toml"; exit 1; }
NEW_VERSION="X.Y.Z"
git show-ref --verify --quiet "refs/tags/v$NEW_VERSION" && {
  echo "Local tag already exists"; exit 1;
}
git ls-remote --exit-code --tags origin "refs/tags/v$NEW_VERSION" >/dev/null 2>&1 && {
  echo "Remote tag already exists"; exit 1;
}
echo "OLD=$OLD_VERSION NEW=$NEW_VERSION"
git switch -c "release/v$NEW_VERSION" origin/main
```

Never overwrite or move an existing release tag.

## 2. Determine release impact

Identify the previous release tag and inspect actual changes since it:

```bash
LAST_TAG=$(git describe --tags --abbrev=0 HEAD 2>/dev/null || true)
if [ -z "$LAST_TAG" ]; then
  echo "No previous tag: inspect the complete history and diff manually."
else
  git log --oneline "$LAST_TAG"..HEAD
  git diff --name-status "$LAST_TAG"..HEAD
fi
```

Do not classify technical impact from commit prefixes alone. Inspect source and tests. Runtime behavior, public API, supported configuration, dependencies, or user-facing integration examples count as technical impact. Test-only, formatting, CI-only, and editorial changes are not automatically technical changes. Compare the workflow definitions at the previous release tag with current `main`: a release gate added after a tag must not be reported as having run for that release. Inspect the actual tag tree and built wheel to distinguish package runtime APIs from repository-only examples and CI tooling.

Apply the version policy in [CONTRIBUTING.md](../../../../CONTRIBUTING.md). Update the dated `CHANGELOG.md` section using only categories that apply. Changelog entries describe user-visible changes; do not copy test counts, CI logs, task status, or internal implementation notes into the changelog.

## 3. Handle article updates carefully

Enumerate the current article corpus at execution time:

```bash
find docs/articles -maxdepth 1 -type f -name '*.md' -print | sort
```

If technical behavior changed, identify affected articles and ask the user whether any article CONTENT needs to change. Release authorization does not authorize rewriting article prose or examples.

Update only exact package-version references, such as `django-api-versioning==OLD`, `>=OLD`, `~=OLD`, or package dependency declarations. Do not replace unrelated Django, Python, DRF, or API version numbers. Report remaining occurrences of `OLD_VERSION` not adjacent to the package name; do not auto-rewrite ambiguous references.

Update `README.md` only when its actual content is stale and available evidence supports the correction. Historical compatibility reports under `docs/reports/` are immutable evidence; do not rewrite them to reflect current matrix configuration or results. Configured environments are not evidence that they passed.

## 4. Prepare one coherent release change

Update package version in `pyproject.toml`, the dated changelog entry, and any approved documentation/version pins. Stage explicit paths only.

```bash
git diff --check
git status --short
git diff
git add pyproject.toml CHANGELOG.md
# Add only documentation paths that were actually changed and reviewed.
git diff --cached --check
git diff --cached
```

Commit the release preparation as one logical change, not one commit per file:

```bash
git commit -m "chore(release): prepare v$NEW_VERSION"
.claude/push.sh
```

The push helper pushes the current short-lived branch and refuses `main`. If push verification fails, stop and inspect remote state; do not force-push.

## 5. Open the release PR and validate its exact head

Open a PR from `release/vX.Y.Z` to `main`. Include the version, changelog summary, technical-impact classification, approved article changes, and verification plan.

Require the always-running `PR gate` to pass for the exact latest PR head SHA. The gate selects checks using changed paths and parsed release metadata:

- Version-only edits to `pyproject.toml` and `uv.lock` run lockfile validation and package distribution build checks; they do not rerun package runtime tests, mutation/fuzz campaigns, OpenAPI consumer tests, dependency review, or the compatibility matrix when parsed metadata proves dependencies and configuration are unchanged.
- Runtime, test, dependency, and quality-policy changes run Deep Quality: package unit and real-consumer integration tests, five mutation domains at exactly 100%, independent line and branch coverage of at least 95%, public API/consumer contracts, and applicable security/adversarial checks.
- Ordinary runtime changes run the PR compatibility smoke scope and the full 16-environment compatibility matrix once after merge to `main`.
- Dependency-only or compatibility-matrix changes run the full matrix on the PR. Do not run the full matrix and PR smoke matrix together.
- Website/article and agent-policy checks run only when their inputs change.

Successful Deep Quality, OpenAPI consumer-contract, and full compatibility runs upload separate 90-day evidence artifacts. Each artifact records fingerprints for the relevant source, tests, dependency inputs, and effective CI configuration. The tag workflow reuses only successful artifacts whose fingerprints match the tagged source. A package-version bump and documentation-only edit do not invalidate the evidence; a source, dependency, test, matrix, classifier, or quality-workflow change does.

The exact thresholds and implementation are maintained in [the release-gates contract](../../../../docs/quality/release-gates.md) and [the CI execution architecture](../../../../docs/quality/ci-execution-architecture.md). A skipped child is acceptable only when the classifier proves its scope unchanged. A missing, expired, failed, or mismatched evidence artifact blocks publication. If evidence is missing, deliberately run the required workflows on the candidate source; never bypass the gate.

Independently inspect CodeQL results for package or website source changes. A failed, pending, stale, or non-applicable check must not be represented as a pass. Fix failures on the same release branch.

Merge the PR through GitHub only after applicable checks pass. Never push the release branch directly to `main`.

## 6. Run the repository-owned release preflight

After merge, fetch \`main\` and obtain the PR merge commit SHA:

\`\`\`bash
PR_NUMBER="123"
git fetch origin main --tags
MERGE_SHA=$(gh pr view "$PR_NUMBER" --json mergeCommit --jq '.mergeCommit.oid')
test -n "$MERGE_SHA"
git merge-base --is-ancestor "$MERGE_SHA" origin/main || {
  echo "Release PR merge commit is not on origin/main; stop."
  exit 1
}
\`\`\`

Verify that the exact merge commit contains the requested package version and that the target tag is absent:

\`\`\`bash
git show "$MERGE_SHA:pyproject.toml" | grep -E '^version[[:space:]]*='
git ls-remote --exit-code --tags origin "refs/tags/v$NEW_VERSION" >/dev/null 2>&1 && {
  echo "Remote release tag already exists; stop."
  exit 1
}
\`\`\`

Before any Gateway request, read `.github/agent-gateway.json` and use its repository ID, App ID, immutable `gateway_ref`, and `gateway_skill_version` to load and qualify the configured Gateway. Do not infer or substitute a Gateway owner/repository/ref. Use GH-022 to qualify this exact target installation for `contents:write`, `actions:write`, and `administration:write`; if qualification is missing or stale, stop before dispatch.

For protected release tags (`refs/tags/v*`), Gateway GH-007 conditionally requests `administration:write` in addition to `contents:write` for the target-scoped App token. This lets GitHub evaluate the existing RepositoryRole:admin creation authorization without adding a bypass actor or changing the ruleset. Ordinary non-`v` tag creation remains Contents-only. If the target installation lacks the required scope or GitHub rejects the App, fail closed; do not modify rulesets.

Dispatch the repository-owned \`.github/workflows/release-preflight.yml\` through the central Gateway Issue Inbox. The request uses the fixed Gateway operation \`workflow.dispatch\`; it does not select a command, script, endpoint, or release policy:

\`\`\`text
gateway-request:v1
{
  "schema_version": 1,
  "request_id": "django-release-preflight-<unique-id>",
  "operation": "workflow.dispatch",
  "target": {
    "repository": "mojtaba-arvin/django-api-versioning"
  },
  "params": {
    "workflow": "release-preflight.yml",
    "ref": "main",
    "inputs": {
      "version": "X.Y.Z",
      "expected_sha": "<full-merge-sha>"
    },
    "request_id_input": "gateway_request_id"
  }
}
\`\`\`

The target workflow checks the exact protected \`main\` SHA, static package version, dated non-empty changelog section, absent remote tag, \`uv.lock\`, fail-closed PyPI state, and source-matched deep-quality/compatibility/OpenAPI evidence. Require all of the following before creating a tag:

- Gateway returns a correlated dispatch result, not \`dispatched_unmatched\` or an ambiguous/partial result.
- The exact target workflow run reaches \`completed\` with \`conclusion: success\`.
- Its \`head_sha\` equals the approved merge SHA and its run name contains the Gateway request ID.
- The workflow's summary identifies the same package version and source SHA.
- The workflow independently re-reads `refs/heads/main` and requires it still to equal the expected SHA.

Immediately before submitting the tag request, read `main` again and require the same SHA. If `main` moved after preflight, do not tag the old commit; reconcile the new main state and rerun the repository-owned preflight for the intended release source.

If the workflow is stale, uncorrelated, cancelled, or unsuccessful, stop. Do not create a tag or retry under a new request ID until the existing run has been reconciled.

## 7. Create the exact annotated tag through Gateway and verify publication

After the preflight succeeds, submit a second Gateway Issue Inbox request using \`rest.tags.create\`:

\`\`\`text
gateway-request:v1
{
  "schema_version": 1,
  "request_id": "django-release-tag-<unique-id>",
  "operation": "rest.tags.create",
  "target": {
    "repository": "mojtaba-arvin/django-api-versioning"
  },
  "params": {
    "tag": "vX.Y.Z",
    "target_sha": "<same-full-merge-sha>",
    "message": "Release vX.Y.Z"
  }
}
\`\`\`

Gateway GH-007 creates an annotated tag object and the matching tag ref with the central GitHub App installation token, then reads both back and verifies that the annotated tag resolves to the exact approved commit. It refuses to overwrite an existing tag. Do not create a second release record through Gateway: the repository's existing tag-push publisher owns GitHub Release creation. For `v*`, the token includes the conditionally qualified `administration:write` scope described above.

The App installation token is deliberately used instead of the target workflow's \`GITHUB_TOKEN\`: a tag event created with the central App identity can trigger the existing tag-push workflow, whereas events created with \`GITHUB_TOKEN\` do not recursively trigger workflows. The Gateway performs only the Git tag/ref operation; version policy, release notes, quality evidence, artifact construction, validation, and publication remain in this repository.

The active \`Protect release tags\` ruleset remains authoritative. Never add a bypass actor, weaken tag protection, move/delete a tag, or force-push. If GitHub rejects the App's tag creation under the target's ruleset, stop with no publication and reconcile the authorization path without weakening the ruleset.

The new tag triggers \`.github/workflows/publish.yml\`. Verify the exact run before reporting success:

- Workflow path/name is the existing \`publish.yml\` publisher.
- Event is the tag push for exactly \`vX.Y.Z\`.
- \`head_sha\` equals the approved merge SHA and the run reaches \`completed\` with \`conclusion: success\`.
- The publisher verifies the annotated tag, tag/package version match, main ancestry, source-matched evidence, reproducible distributions, isolated wheel smoke test, and distribution boundaries.
- The PyPI version-specific endpoint returns exactly \`X.Y.Z\`.
- The GitHub Release exists for the same tag and is not a stale or unrelated release.

The publisher performs Trusted Publishing/OIDC and creates the GitHub Release after PyPI publication. Do not create a duplicate release manually or announce success while the publisher is pending/failed.

The Gateway's separate \`agent-release:v1\` executor is intentionally not used for this procedure. This repository owns the release workflow and policy; Gateway is only the scoped GitHub operation adapter.

## 8. Report

Report only verified facts: package version and tag; tagged merge commit and annotated tag object SHAs; PR number and merged state; relevant CI results and exact PR head SHA; tag workflow result; GitHub Release URL; version-specific PyPI endpoint result; and article version-pin/content changes plus ambiguous old-version mentions.

Never invent test counts, claim skipped matrix environments passed, or claim PyPI publication before the exact version endpoint confirms it.
