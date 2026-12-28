# Spec: triage graph

- **Issue**: #10
- **Status**: Approved

The graph takes one motor claim from raw input to a result: **closed**, with a verdict of covered or not covered, or **pending review**, with the reason a person must look at it. Four rules hold everywhere:

- The rules engine decides the verdict.
- The LLM reads the description and writes the justification. Its output can only cause a review.
- The cited clause is the one named by the applied rule. Its text comes from the policy wording, by clause ID.
- A failed search for supporting clauses never causes a review.

## 1. Graph

```mermaid
flowchart TD
    input([Raw claim]) --> validate_claim
    validate_claim -->|valid| extract_facts
    extract_facts -->|signals read| look_up_policy
    look_up_policy -->|policy found| apply_rules
    apply_rules -->|covered or not covered| retrieve_clauses
    retrieve_clauses -->|clauses found, or none: degraded| write_justification
    write_justification -->|text written| verify_citations
    verify_citations -->|citations correct| close_case
    close_case --> closed([closed, decided by rules])

    validate_claim -->|missing_field, contradiction| send_to_review
    extract_facts -->|service_unavailable, unusable_answer| send_to_review
    look_up_policy -->|policy_not_found, service_unavailable, unusable_answer, missing_field, contradiction| send_to_review
    apply_rules -->|claim_type_mismatch, contradiction, possible_exclusion, no_rule_applies| send_to_review
    write_justification -->|service_unavailable, unusable_answer| send_to_review
    verify_citations -->|failed_citation_check| send_to_review
    send_to_review --> pending([pending_review, verdict human_review])
```

After each node that can cause a review, a conditional edge checks whether `review_reason` is set.

## 2. Nodes

Every node also adds one entry to `steps`. Section 4 gives the reason for each review.

| Node | Reads | Adds to the state | If it fails |
|---|---|---|---|
| `validate_claim` | `raw_claim`, today's date in Spain | `claim` | Review |
| `extract_facts` | `claim` | `classification`: the signals and a short search query (small LLM) | Review, without looking up the policy |
| `look_up_policy` | `claim` | `policy`, once the insured vehicle's plate is checked against the accident statement | Review |
| `apply_rules` | `claim`, the signals, `policy` | `outcome`: verdict, rule, clause ID and deductible, or a review reason | Review. Signals are checked before the rules. |
| `retrieve_clauses` | the search query, or the description if there is none | `supporting_clauses`: up to 5, without the rule's own clause | **No review.** The list stays empty and the step is `degraded`. |
| `write_justification` | see below | `justification`, in Spanish (mid-size LLM) | Review |
| `verify_citations` | `justification`, the clause IDs given to the writer | nothing | Review. No LLM and no retry. |
| `close_case` | `outcome`, `justification`, `classification`, `steps` | `result` | – |
| `send_to_review` | `review_reason`, `classification`, `steps` | `result` | – |

**What the writer receives:** the verdict, the declared claim type, the coverage tier, the date of loss, the policy's validity dates, whether a deductible applies (not the amount), the rule's clause and `supporting_clauses`. Apart from the clauses, these are all typed values. It never receives the description or any other free text from the claim, so instructions hidden there cannot reach it. The request carries the clause IDs, and the writer takes their title and text from the policy wording, so no field of the request accepts free text.

**What its prompt must say:** name only the clause IDs it was given, even if a clause mentions others, and write dates in words ("12 de mayo de 2026"), because the verifier would read `12.05.2026` as a clause ID.

**Verifier:** it compares whole IDs, so `3.1.10` does not count as `3.1.1`. Known limit: it does not see a section or chapter ("apartado 5.1") or an ID written with spaces. The prompt forbids both.

**Exceptions:** nodes catch the errors in section 4. Any other exception is a bug: it leaves the graph, and the API (#11) handles it.

**Longest time for a claim:** 73.5 s with the default limits, which include retries and waits. It must stay under Cloudflare's 125 s, so any change to a limit must check this sum.

| Classifier | Policy lookup | Retrieval | Writer | Total |
|---|---|---|---|---|
| 30 s | 10.5 s | 3 s | 30 s | **73.5 s** |

The other nodes only run local code and take almost no time. LangGraph's own retries and timeouts stay off: a retry would repeat and bill an LLM call, and break this sum.

## 3. State

A `TypedDict`, which the LangGraph documentation prefers over Pydantic for speed. The values are Pydantic models. A field is absent until its node has run.

| Field | Type | Notes |
|---|---|---|
| `raw_claim` | `object` | The only input. Not validated, so that a missing field reaches review instead of a 422. |
| `claim` | `Claim` | |
| `classification` | `Classification` | Only its `facts` go to the rules engine. |
| `policy` | `Policy` | |
| `outcome` | `RuleOutcome` | |
| `supporting_clauses` | `tuple[Clause, ...]` | Text taken from the policy wording by ID. IDs not in it are dropped. |
| `justification` | `str` | |
| `review_reason` | `ReviewReason` | Set only when the case goes to review. |
| `steps` | `Annotated[list[Step], operator.add]` | Accumulates. Every other field is written once. |
| `result` | `TriageResult` | Output, together with `steps`. |

`Step` is new: `node: str`, `status` (`ok`, `degraded` or `review`), `detail: str | None`, `usage: LlmUsage | None` (tokens) and `cost_usd: Decimal | None` (0 if the node calls no LLM, `None` if unknown). `detail` says what happened: the missing field, the applied rule, the error or the wrong clause ID.

The clients, the rules, the policy wording and the clock are not state. They reach the nodes through LangGraph's runtime context, where tests put their doubles.

**Needed outside the graph:**

- New dependency: `langgraph` (latest version: 1.3.6).
- `ReviewReason` gains `policy_not_found` and `unusable_answer`. One new ADR records both, and `docs/vision.md` lists them.
- `TriageResult` gains `facts: ClaimFacts | None`, so that the claims handler sees every signal and contradiction, and `deductible_eur: Decimal | None`, copied from the rule outcome when the case is closed. Its `cost_usd` accepts `None`.
- Settings for the writer: `JUSTIFICATION_MODEL` and `JUSTIFICATION_TIMEOUT_SECONDS` (30).
- The price table gains the writer's model. Without it, the cost of every closed case would be unknown.

## 4. Errors and doubts

`service_unavailable` means that a service failed or did not answer. `unusable_answer` means that it answered, but with nothing we can use.

| Where | Error or doubt | Review reason |
|---|---|---|
| Claim | `missing` (any mandatory field), `statement_required` | `missing_field` |
| Claim | `statement_date_mismatch`, `statement_not_expected` | `contradiction` |
| Claim | Any other validation error: empty or null field, wrong type or format, unknown claim type, invalid plate, same plate on both vehicles, unknown field | `missing_field` |
| Claim | Date of loss in the future | `contradiction` |
| Classifier | `ClassifierUnavailable` (also when there is no API key) | `service_unavailable` |
| Classifier | `ClassifierInvalidAnswer`, `ClassifierRefused` | `unusable_answer` |
| Policy | `PolicyNotFound` | `policy_not_found` |
| Policy | `PolicyServiceUnavailable` | `service_unavailable` |
| Policy | `PolicyInvalid`, if any of its validation errors is `missing` | `missing_field` |
| Policy | `PolicyInvalid`, any other case: invalid value, not JSON, a different policy | `unusable_answer` |
| Policy | In a collision, neither statement plate is the insured vehicle's | `contradiction` |
| Rules | The description suggests another claim type, or none in scope | `claim_type_mismatch` |
| Rules | The classifier found contradictions | `contradiction` |
| Rules | The classifier found signs of an exclusion or a manipulation attempt | `possible_exclusion` |
| Rules | No rule applies | `no_rule_applies` |
| Retrieval | `RetrievalError`, or no usable clause | None: the step is `degraded` |
| Writer | `WriterUnavailable` (new) | `service_unavailable` |
| Writer | `WriterInvalidAnswer`, `WriterRefused` (new) | `unusable_answer` |
| Verifier | The rule's clause ID is absent, or an ID was not given to the writer | `failed_citation_check` |

A case has one reason: the first found, in the order of this table. Errors about the statement never hide a missing field, because `Claim` only compares the statement with the notification once every field is valid.

## 5. Out of scope

- Pausing for the claims handler and resuming (#15). `send_to_review` is a separate node so that the pause has a place. Phase 1 saves no graph state between runs.
- LLM review of the justification, and a retry (#22).
- The API endpoint and the database (#11).
- Showing steps live in the browser (#16).
- Traces (#14) and prompt caching (#25).

## Decisions

| # | Question | Chosen | Why |
|---|---|---|---|
| 1 | Claim field present but not valid | `missing_field`; the step names the field | Either way there is no usable value, and the handler must ask for it. |
| 2 | Date of loss in the future | `contradiction` | The date is readable but cannot be true. |
| 3 | Classifier or writer refuses, or its answer is invalid | `unusable_answer` | The service did answer, and trying again may not help. |
| 4 | `PolicyInvalid` with no missing field | `unusable_answer` | As in 3. |
| 5 | Unknown cost | `None` for the step and for the whole case; the tokens are kept | A partial sum would look like a real cost. A failed LLM call without usage counts as unknown, and so does every refusal. |
| 6 | Model for the justification | Claude Sonnet 5.6 (`claude-sonnet-5-6`) | ADR-0007 asks for a mid-size model. |
| 7 | LLM calls when the policy lookup fails | The classifier has already run; the writer is not called | The handler still sees the signals, for a fraction of a cent. |
| 8 | Rejected justification | Not shown; the step names the wrong or absent clause ID | Someone could trust it by mistake. |
| 9 | Deductible | The amount goes in `TriageResult`; the writer only knows that one applies | The handler needs the exact amount, and the LLM cannot get it wrong. |
