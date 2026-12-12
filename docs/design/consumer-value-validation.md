# Consumer value validation decision

**Status:** Accepted — consumer validation is the required proof of value, but no consumer implementation is authorized until a real API-evolution need exists.  
**Decision date:** 2026-12-12  
**Applies to:** `django-api-versioning` 1.6.0 and later consumer-facing contract/migration capabilities.  
**Related roadmap:** [#324 — Agent-Safe API Evolution and Contract Intelligence](https://github.com/mojtaba-arvin/django-api-versioning/issues/324)

## Decision

The value of 1.6.0 must be demonstrated in a real consuming Django application, not inferred from package-local tests, the bundled example, a successful release, or the existence of Manifest v2.

A consumer validation must exercise an actual application-owned API evolution: a maintained endpoint is deprecated or replaced, the maintainer-authored migration metadata is exported in Manifest v2, the consumer selects an explicit supported API version, and the consumer validates the corresponding version-specific API contract. The consumer's request-level tests remain authoritative for permissions, validation, error semantics, persistence, side effects, and business behavior.

The package must not manufacture a V2 endpoint, replacement, deprecation, or migration solely to demonstrate its own features. Migration metadata is advisory; it is not executable instructions, an automatic redirect, or a runtime compatibility guarantee.

## Why this matters

The 1.6.0 release added:

- optional `replacement_version`, `migration_url`, and `migration_summary` metadata to endpoint and DRF lifecycle declarations;
- API contract Manifest v2 and its reviewed schema/fixture;
- an executable consumer example for manifest loading, explicit version selection, versioned OpenAPI validation, and fail-closed migration checks.

These capabilities establish a consumer-facing contract, but the bundled example remains a reference implementation. It does not prove that a separate application can adopt the contract without friction or that the metadata helps a real maintainer make a migration decision.

## Consumer candidate assessment

The initial candidate is [`mojtaba-arvin/django-react-iou-bnpl`](https://github.com/mojtaba-arvin/django-react-iou-bnpl).

Observed repository evidence:

- `backend/requirements.txt` pins Django 5.2.1 and Django REST Framework 3.16.0.
- `backend/bnpl/urls.py` groups application endpoints beneath `/api/`.
- The current routes include account, plan, installment, analytics, and customer APIs.
- The project currently uses `drf-yasg` for API documentation.
- The inspected URL configuration does not establish an existing versioned API path or a current V1-to-V2 migration requirement.

This makes the project a technically relevant Django/DRF candidate for a future integration assessment. It does **not** establish that the package is already used there, that a version migration is currently required, or that the project is an independent adopter. It is maintainer-controlled work and must not be reported as external adoption.

## Go/no-go rule for a consumer pilot

Proceed with an implementation pilot only when the consumer has a concrete, approved API-evolution change. The pilot should then:

1. Record the consumer repository, exact base commit, Python/Django/DRF versions, and the released package version used.
2. Select an existing endpoint whose real contract is changing; preserve the current behavior and compatibility boundary explicitly.
3. Integrate the package through a consumer-owned adapter, keeping application business views independent of package internals.
4. Declare the real endpoint lifecycle/replacement metadata and export a deterministic Manifest v2.
5. Validate explicit version selection and the consumer's version-specific schema using its existing schema tooling where feasible. Do not add a new schema generator merely to imitate the bundled example.
6. Add request-level tests for the affected endpoint's actual behavior, including authorization and business semantics.
7. Make malformed, missing, unsupported, or inconsistent manifest/schema inputs fail closed.
8. Record exact test commands, CI run, source SHA, and observed outcomes, including limitations.

If no genuine API evolution requirement exists, stop after the assessment and retain the decision as **NO-GO FOR ARTIFICIAL ADOPTION**. Do not add the dependency, create a synthetic replacement endpoint, or change production routes just to produce a success story.

## Issue-creation decision

The prior implementation roadmap (#324 and its M1–M5 child work) is complete; reopening it would duplicate completed work.

No new active Issue is justified by the current evidence. The candidate application is technically compatible at the framework level, but the inspected API has no established version migration requirement. Creating an implementation Issue now would turn a hypothetical future change into an active backlog commitment. Reconsider Issue creation when a concrete consumer-owned API change is approved; at that point create one bounded Issue in the consumer repository with a named endpoint, compatibility scope, measurable acceptance criteria, verification, and an explicit software-completion boundary.

This is a backlog disposition, not a claim that consumer validation has passed. Consumer validation remains **not yet evidenced**.

## Completion boundary and reporting

- **Package completion:** 1.6.0's manifest and migration metadata implementation is released; this is already complete.
- **Consumer validation:** not yet evidenced; it is a separate, opt-in follow-up triggered by a real application change.
- **Production deployment or external customer acceptance:** optional post-completion activity unless the user explicitly makes it a release gate.
- **Adoption claims:** do not report the candidate project as an adopter until the package is actually integrated and the evidence/attribution conditions in [the community adoption plan](../community-sustainability.md) are met.

The success measure is a reproducible, reviewed consumer migration with evidence—not the number of Issues, integrations, or versions created.
