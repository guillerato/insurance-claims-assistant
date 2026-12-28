# ADR-0017: Two more review reasons, for an unknown policy and for an unusable answer

- **Status**: Accepted
- **Date**: 2026-12-28

## Context
ADR-0014 sends a case to human review when a required service is down, with the reason `service_unavailable`. Building the policy client (#7) and the classifier (#9) showed that a service can also answer without giving us anything to decide with:

- The policy service answers 404: it does not know the policy.
- The policy service answers 200, but the policy has an invalid value, is not JSON or is a different policy.
- The LLM refuses to answer, or its answer is invalid twice.

The claims handler does something different in each case, so the reason must tell them apart.

## Decision
`ReviewReason` gains two values. ADR-0014 still holds for everything else.

- **`policy_not_found`**: the policy service answered that the policy does not exist. The case is never "not covered": without a policy there is nothing to apply the rules to, and the policy number may just be mistyped.
- **`unusable_answer`**: a required service answered, but with nothing we can use. It covers an invalid answer or a refusal from either LLM (classifier or writer), and an unusable policy in which no field is missing.

`service_unavailable` stays for a service that fails or does not answer. If the policy lacks a required field, the reason is `missing_field`, as `docs/vision.md` already said.

## Alternatives considered
- **"Not covered" for an unknown policy**: a denial with no rule and no clause behind it, against ADR-0004.
- **`service_unavailable` for everything**: suggests waiting and trying again, which does not help with a refusal or a mistyped policy number. It would also make a healthy service look down in the figures.
- **`missing_field` for an unusable policy**: tells the handler to ask the policyholder for something that is not missing.
- **One reason per error**: a long list that the handler does not need. The step's detail names the exact error.

## Consequences
- The human review rate can separate services that are down from services that answer badly.
- `unusable_answer` does not say which service it was: the handler has to look at the steps.
