# Product vision: motor claims triage assistant

> Everything here (insurer, policies, customers and claims) is fictitious. The product targets a Spanish insurer, so domain data (policy wording, accident statements, justifications for the claims handler) is in Spanish; code and documentation are in English.

## The problem

When a policyholder reports a car claim, a claims handler has to read the accident statement, look up the customer's policy, check the policy wording and decide whether the claim is covered. Many cases are simple and repetitive, yet they take as long as the hard ones, and the decision depends on the handler finding the right clause.

## Who it is for

- **Primary user: the claims handler.** Needs a fast, justified first assessment that is easy to check, so they can spend their time on doubtful cases.
- **Secondary user: the claims manager.** Wants to know how many cases are resolved automatically, how many go to review, how accurate the assistant is and how much each case costs.

## What the product does

1. Receives a claim: the **European accident statement** (*parte amistoso*) and a **free-text description** from the policyholder.
2. Extracts and validates the statement data. If something essential is missing, it says so.
3. Looks up the **customer's policy** (coverage tier, deductible, validity period).
4. Searches the **policy wording** for the clauses that apply to the claim.
5. Proposes a **verdict**: covered, not covered or human review.
6. Writes a **justification** that cites the exact clauses it relies on.
7. If in doubt, puts the case **under human review**, notifies the claims handler and waits for their decision before closing the case.

## Principles

- **Rules decide, not the AI model.** The model extracts data and writes; the verdict is applied by explicit, auditable business rules.
- **No citation, no verdict.** Every justification references the policy clause it relies on. Without a citation, the case goes to human review.
- **When in doubt, a person decides.** Sending a case to review is better than wrongly approving or denying it.
- **Transparent.** The claims handler sees the steps the assistant followed, not just the result.
- **Measurable.** Accuracy, human review rate and cost per claim are measured.

## Scope of the first version

- **Line of business**: motor insurance only.
- **Coverage tiers**: third-party, extended third-party and comprehensive (with or without deductible).
- **Claim types**:
  - Collision between two vehicles (with accident statement).
  - Glass breakage.
  - Vehicle theft.
  - Hail damage.
- **Output per claim**: verdict, cited clauses, justification, review reason (if any) and cost.

## When a case goes to human review

- An essential field is missing from the statement or the policy.
- The policyholder's description contradicts the statement.
- A possible exclusion requires judgement (for example, signs of alcohol).
- The system is not confident enough in its classification of the claim.
- No clause is found that supports the verdict.
- A required service (for example, the policy service) does not respond.

## Out of scope (possible extensions)

- Other lines of business: home, health, life.
- Claims with injuries or more than two vehicles.
- Damage valuation and loss adjustment.
- Fraud detection.
- Photos or scanned documents as input.
- Rules editable by the business without a deployment.

## How we will know it works

- A set of test claims with a known correct verdict.
- Verdict accuracy and cited-clause accuracy.
- Percentage of cases sent to human review.
- Average cost per claim.
- A demo with representative cases: one covered, one not covered, one that goes to human review and is approved from a phone, and one that tries to manipulate the assistant through the description.

## Constraints

- All data is fictitious: insurer, policies, customers and claims.
- Cost per claim must stay low and is measured for every case.
- There is a public demo with precomputed examples; live mode requires an access code.

## Assumptions

The project does not start from domain expertise, so these are reasonable assumptions that would be reviewed with the insurer:

- The policy wording follows the usual structure of Spanish motor policies.
- The accident statement arrives already digitised (in a structured format).
- A single fictitious insurer with a single motor product.

## Glossary (English in code and docs, Spanish in domain data)

| English (code, docs) | Spanish (domain) | Meaning |
|---|---|---|
| claim | siniestro | The event the policyholder claims for (a crash, broken glass, a theft). |
| European accident statement | parte amistoso (declaración amistosa de accidente) | The form filled in and signed by the drivers involved. |
| claims handler | tramitador | The insurer's employee who manages the claim and decides. |
| policy wording | condiciones generales | The product rules, the same for every customer: what each cover includes and the exclusions. |
| policy schedule | condiciones particulares | What a specific customer bought: vehicle, coverage tier and deductible. |
| coverage tier | modalidad | Level of cover: third-party (terceros), extended third-party (terceros ampliado) or comprehensive (todo riesgo). |
| deductible | franquicia | The part of the damage the policyholder pays before the insurer pays. |
| cover | garantía | Each protection included in the policy (glass, theft, own damage...). |
| exclusion | exclusión | A situation the policy does not cover. |
| line of business | ramo | Insurance line: motor, home, health, life. |
| verdict | veredicto | covered (cubierto), not covered (no cubierto), human review (revisión humana). |
