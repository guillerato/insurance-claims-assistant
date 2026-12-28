# Product vision: motor claims triage assistant

> Everything here (insurer, policies, customers and claims) is fictitious. The product targets a Spanish insurer, so free-text domain data (policy wording, policyholder descriptions, justifications for the claims handler) is in Spanish; code, enum values and documentation are in English.

## The problem

When a policyholder reports a car claim, a claims handler has to read the claim, look up the customer's policy, check the policy wording and decide whether the claim is covered. Many cases are simple and repetitive, yet they take as long as the hard ones, and the decision depends on the handler finding the right clause.

## Who it is for

- **Primary user: the claims handler.** Needs a fast, justified first assessment that is easy to check, so they can spend their time on doubtful cases.
- **Secondary user: the claims manager.** Wants to know how many cases are resolved automatically, how many go to review, how accurate the assistant is and how much each case costs.

## What the product does

1. Receives a claim: a **claim notification** (policy, date of loss and the claim type the policyholder declares), a **free-text description** from the policyholder and, for collisions, the **European accident statement** (*parte amistoso*).
2. Validates the notification and the statement, and extracts signals from the description: the claim type it describes, signs of exclusions and contradictions. If something essential is missing, it says so.
3. Looks up the **customer's policy** (coverage tier, deductible, validity period).
4. Applies the coverage rules and proposes a **verdict**: covered, not covered or human review. Each rule names the **policy wording** clause that backs it.
5. Searches the policy wording for related clauses that give the justification context.
6. Writes a **justification** that cites the exact clauses it relies on.
7. If in doubt, puts the case **under human review**, notifies the claims handler and waits for their decision before closing the case (notification and decision arrive in phase 2).

## Principles

- **Rules decide, not the AI model.** The model extracts signals and writes; the verdict is applied by explicit, auditable business rules. What the model says can send a case to human review, but can never approve or deny it.
- **No citation, no verdict.** The cited clause comes from the rule that decided. A justification that omits it, or that cites a clause it was not given, sends the case to human review.
- **When in doubt, a person decides.** Sending a case to review is better than wrongly approving or denying it.
- **Transparent.** The claims handler sees the steps the assistant followed, not just the result.
- **Measurable.** Accuracy, human review rate and cost per claim are measured.

## Scope of the first version

- **Line of business**: motor insurance only.
- **Coverage tiers**: third-party, extended third-party and comprehensive (with or without deductible).
- **Claim types**:
  - Collision between two vehicles (with accident statement). The verdict covers the insured's claim for damage to their own vehicle.
  - Glass breakage.
  - Vehicle theft.
  - Hail damage.
- **Output per claim**: status, verdict, who decided, cited clauses, justification, review reason (if any), the signals found in the description, the deductible (if one applies) and cost.

## Phases

- **Phase 1**: end-to-end triage through the API with a deterministic citation check, basic evals and the demo on the VPS.
- **Phase 2**: human review with pause and approval from a phone, LLM review of the justification, web UI, traces, Azure deployment, hybrid search experiment, multiple insurers, rate limiting and prompt caching.

## When a case goes to human review

- An essential field is missing from the notification, the statement or the policy.
- The policyholder's description contradicts the notification or the statement.
- A possible exclusion requires judgement (for example, signs of alcohol, or a loss outside the countries where the policy applies).
- The policyholder's description tries to give instructions to the assistant.
- The claim type the description suggests differs from the declared one.
- No rule applies to the claim, or the justification fails the citation check.
- A required service (for example, the policy service) does not respond.
- The policy service does not know the policy. The claim is never "not covered" for this reason.
- A required service answers, but with nothing we can use: for example, the AI model refuses to answer.

## Out of scope (possible extensions)

- Other lines of business: home, health, life.
- Claims with injuries or more than two vehicles.
- Deciding fault in a collision, third-party liability and recovery from the other insurer.
- Damage valuation and loss adjustment.
- Fraud detection.
- Photos or scanned documents as input.
- Rules editable by the business without a deployment.

## How we will know it works

- A set of test claims with known correct facts, verdict and clauses.
- Verdict accuracy and cited-clause accuracy.
- Retrieval quality: how often the rule's clause is among the retrieved clauses.
- Percentage of cases sent to human review.
- Average cost per claim.
- A demo with representative cases: one covered, one not covered, one that goes to human review and is approved from a phone (the approval arrives in phase 2), and one that tries to manipulate the assistant through the description.

## Constraints

- All data is fictitious: insurer, policies, customers and claims.
- Cost per claim must stay low and is measured for every case.
- There is a public demo with precomputed examples; live mode requires an access code.

## Assumptions

The project does not start from domain expertise, so these are reasonable assumptions that would be reviewed with the insurer:

- The policy wording follows the usual structure of Spanish motor policies.
- Every claim arrives with a structured notification in which the policyholder declares the claim type. Only collisions carry an accident statement.
- The accident statement arrives already digitised (in a structured format).
- A collision claim is the insured's claim for damage to their own vehicle. Who was at fault is not decided.
- A single fictitious insurer with a single motor product in phase 1. Several fictitious insurers, each with its own policy wording and rules, are a phase-2 extension.
- Licence plates use the current Spanish format (four digits and three consonants). Older and foreign plates are not accepted.

Product design of the fictitious insurer:

- The coverage tier alone decides which covers a policy has. There are no optional add-ons.
  - Third-party: none of the four covers in scope.
  - Extended third-party: glass, theft and hail, but no own damage.
  - Comprehensive: glass, theft, hail and own damage.
- Own damage covers a collision with another vehicle, hitting an object, rolling over and hitting an animal. Only the collision with another vehicle has a claim type and rules; the others are in the policy wording only, so such a claim goes to human review.
- The deductible applies to all own damage and to nothing else, and only if the policy has one. It never changes the verdict.
- Theft covers the whole vehicle and its fixed parts, but not belongings left inside.
- The policy wording also backs negative verdicts: what each tier does not include, and losses outside the validity period.
- In the policy wording, "modalidad" always means the coverage tier and "garantía" always means a cover.

## Glossary (English in code and docs, Spanish in domain data)

| English (code, docs) | Spanish (domain) | Meaning |
|---|---|---|
| claim | siniestro | The event the policyholder claims for (a crash, broken glass, a theft). |
| claim notification | declaración de siniestro | The structured report that opens a claim: policy, date of loss and declared claim type. |
| claim type | tipo de siniestro | What the claim is for. One of the four types below. |
| collision | colisión | A collision between two vehicles. The claim is for own damage. |
| glass | lunas | Broken windscreen, rear window, side windows or factory-fitted glass roof. |
| theft | robo | Theft of the vehicle or its fixed parts, including damage from an attempt. |
| hail | granizo | Damage to the vehicle from the direct impact of hail. |
| date of loss | fecha de ocurrencia | The day the claimed event happened. |
| European accident statement | parte amistoso (declaración amistosa de accidente) | The form filled in and signed by the drivers involved in a collision. |
| claims handler | tramitador | The insurer's employee who manages the claim and decides. |
| policy wording | condiciones generales | The product rules, the same for every customer: what each cover includes and the exclusions. |
| policy schedule | condiciones particulares | What a specific customer bought: vehicle, coverage tier and deductible. |
| coverage tier | modalidad | Level of cover: third-party (terceros), extended third-party (terceros ampliado) or comprehensive (todo riesgo). |
| deductible | franquicia | The part of the damage the policyholder pays before the insurer pays. |
| cover | garantía | Each protection included in the policy (glass, theft, own damage...). |
| own damage | daños propios | Damage to the insured's own vehicle, as opposed to damage caused to others. |
| exclusion | exclusión | A situation the policy does not cover. |
| line of business | ramo | Insurance line: motor, home, health, life. |
| verdict | veredicto | covered (cubierto), not covered (no cubierto), human review (revisión humana). |
