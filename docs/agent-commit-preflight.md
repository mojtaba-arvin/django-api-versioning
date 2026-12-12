# Agent commit preflight

This mandatory execution contract applies to every agent-authored commit and PR mutation in this repository. It supplements, but does not replace, the canonical syntax and allowed-type policy in [commit-message-policy.md](commit-message-policy.md).

## Before creating a commit

1. Read the target repository's commit-message policy and use only `scripts/check_commit_message.py` as the validator.
2. Construct the exact complete commit message, including subject, body, and footers. Run the validator on that exact text before invoking any commit-creation operation:
   ```bash
   python scripts/check_commit_message.py --message "$EXACT_COMMIT_MESSAGE"
   ```
   For multiline messages, pass the exact content without shell interpolation changes (for example, write it to a temporary message file and pass the file as the positional argument).
3. The text that passed validation must be byte-for-byte the text submitted to the commit operation. If any character changes, validate again.
4. This requirement applies equally to local Git, GitHub Connector, Gateway, REST/GraphQL, automation, and every other commit-creation surface. Do not assume remote APIs run local hooks; they do not.
5. If the validator is missing, inaccessible, cannot execute, returns non-zero, or cannot provide a deterministic result, fail closed. Do not create the commit, push it, create/update a PR, or merge. Report the exact blocker.

## After creating commits and before PR mutations

1. Enumerate the complete set of newly created commits on the branch and validate every full commit message with the same target validator before any PR creation or update.
2. Before creating or updating a PR, validate the exact proposed PR title with the validator and retrieve the complete paginated PR commit list. Validate every commit subject; do not validate only the latest commit or the first API page.
3. Repeat title and complete commit-list validation after every PR title or head change.
4. If any validation fails or complete data cannot be retrieved, stop before the next mutation.

## Enforcement boundary

The local `commit-msg` hook is useful developer feedback, but it does not run for API-created commits and can be skipped. The required `PR gate` validates the PR title and all commit subjects and remains mandatory for merging through the active `Protect main` ruleset. CI is necessarily post-creation, so neither local hooks nor CI replace this pre-creation gate.

Never change the repository's commit syntax, duplicate its validator in another language, rewrite existing history, or weaken branch protection as part of this procedure.
