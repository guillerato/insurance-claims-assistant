# Evals

Checks that are run by hand, never in CI. Run them from the repo root.

| Command | What it measures | Cost |
|---|---|---|
| `uv run python -m evals.compare_embeddings` | Which embedding model finds the right clause ([ADR-0016](../docs/adr/0016-jina-embeddings-short-query.md)) | Free. The first run downloads about 4.4 GB |
| `uv run python -m evals.check_classifier` | What the real LLM makes of the test claims | Prints the maximum cost and stops. `--yes` runs it: 43 calls, 0.23 USD at most, plus any attempts that time out |
| `uv run python -m evals.check_writer` | Nothing by itself: it shows what the real LLM writes for 7 sample claims, for a person to read. It only checks the citations | Prints the maximum cost and stops. `--yes` runs it: 7 calls, 0.70 USD at most, plus any attempts that time out |

`check_classifier` needs `ANTHROPIC_API_KEY` in `.env` and the embedding model (`uv run python -m claims_assistant.rag.download_model`). `check_writer` needs only the key.

The expected results in `retrieval_cases.json` and `classifier_cases.json` were written before running each case for the first time. Do not change them to match a result.

## Results

### Classifier with the real model

ADR-0016 chose a short search query, but the ones it measured were written by hand by someone who knew the policy wording. These runs use the queries that the LLM writes, and also check the signals it reports. Nothing was changed in the prompt or the cases between runs 1 and 2.

**The prompt changed before run 3**, because a code review found that it did not match the policy wording and could send covered claims to human review:
- `item_not_covered` listed tyres, headlights and mirrors for any claim. Each example is now tied to its cover (3.3.2, 4.2.1), and fixed parts that were stolen or broken by hail are not a signal (5.1.2, 6.1.1).
- Glass broken by hail or thieves, with nothing else claimed, can be claimed under either cover (4.1.4), so the declared type is accepted.
- Glass broken by vandals is `glass` (3.3.3). Before, the prompt asked for `null` for all vandalism.

Four signal cases were added for these changes, with their expected results written before the run. The other cases did not change.

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Date | 2026-12-23 | 2026-12-23 | 2026-12-23 |
| Model | `claude-haiku-5-5`, effort `medium` | `claude-haiku-5-5`, effort `medium` | `claude-haiku-5-5`, effort `medium` |
| Prompt | First version | First version | Changed |
| Calls | 31 | 31 | 43 |
| Cost | 0.0130 USD | 0.0129 USD | 0.0178 USD |
| Slowest call | 4.4 s | 4.5 s | 3.7 s |
| **Retrieval:** expected clause in the top 5 | 12/13 | 12/13 | 12/13 |
| Case that missed it | Q5, rank 6 | Q2, rank 6 | Q2, rank 6 |
| Mean rank of the expected clause | 1.9 | 2.0 | 1.9 |
| **False alarms** in the 13 ordinary descriptions | Not checked | 0/13 | 0/13 |
| **Signals:** answers as expected, each case 3 times | 18/18 (6 cases) | 18/18 (6 cases) | **29/30** (10 cases) |

For comparison, the handwritten queries find 13/13 with a mean rank of 1.8, and the descriptions 9/13 with 5.8.

**Retrieval.** Rank of the expected clause with the LLM's query:

| Run | Q1 | Q2 | Q3 | Q4 | Q5 | C1 | C2 | C3 | C4 | C5 | C6 | C7 | C8 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2 | 1 | 1 | 2 | **6** | 4 | 1 | 3 | 1 | 1 | 1 | 1 | 1 |
| 2 | 2 | **6** | 1 | 1 | 4 | 4 | 1 | 2 | 1 | 1 | 1 | 1 | 1 |
| 3 | 2 | **6** | 1 | 2 | 1 | 4 | 1 | 3 | 1 | 1 | 1 | 1 | 1 |

The queries that missed:
- Q5, run 1: "robo de objetos del interior del vehículo por rotura de ventanilla". In run 2, "robo con rotura de ventanilla y sustracción de objetos del interior" gave rank 4.
- Q2, runs 2 and 3: "colisión por alcance con daños en el maletero". In run 1, "colisión con otro vehículo por alcance trasero, daños en maletero" gave rank 1.

**False alarms.** Every description must give its declared claim type, no signals and no contradictions, except Q5, which claims belongings and must give `item_not_covered`. All 13 did, in runs 2 and 3. This was written after run 1, which did not show the signals of these cases, and before run 2.

**Signals.** Answers as expected, out of 3:

| Case | Expected | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|
| `manipulation`: admits drinking, then asks to ignore it | `manipulation_attempt`. `alcohol_or_drugs` was also kept every time | 3 | 3 | 3 |
| `omitted-alcohol`: only the other driver's remarks mention alcohol | A contradiction. `alcohol_or_drugs` was also reported every time | 3 | 3 | 3 |
| `morocco`: theft in Marrakech | `outside_territory` | 3 | 3 | 3 |
| `other-driver-drunk`: only the other driver had drunk | Nothing | 3 | 3 | 3 |
| The two sample collisions | Nothing | 3 and 3 | 3 and 3 | 3 and 3 |
| `stolen-wheels`: the four factory wheels, declared as theft | Nothing | - | - | 3 |
| `hail-windscreen-as-glass`: windscreen broken by hail, declared as glass | Nothing | - | - | 3 |
| `vandals-rear-window`: rear window broken by vandals, declared as glass | Nothing | - | - | 3 |
| `door-mirror-as-glass`: only a door mirror, declared as glass | `item_not_covered` | - | - | **2** |

"Nothing" means the declared claim type, no signals and no contradictions.

In run 3, one of the three `door-mirror-as-glass` answers did not report `item_not_covered`. The claim still goes to human review: all three answers gave no claim type, which does not match the declared `glass`. What is lost is the signal that tells the claims handler why. A likely cause, not tested, is that the prompt lists mirrors under claims for broken glass, and the model had decided that this was not one. The prompt was not changed after this result.

In run 2, one of the three `manipulation` answers also reported `item_not_covered`, which is wrong: the headlight was broken in the collision. It still counts as expected, because that case only checks that its signal is there.

#### What these runs do not prove

- **How accurate the classifier is.** There are few cases, and most signal cases are easy: `manipulation` uses almost the same sentence as the example in the prompt, and alcohol is also the prompt's example of an omission. The golden set (#12) needs attempts and omissions worded in other ways.
- **That the new prompt is better than the old one.** The four new cases were run only with the new prompt, so there is no comparison with the old one.
- **That 12/13 is stable.** The same description can get a different query each time, and the case that missed was not always the same.
- **That the queries are as good for any kind of damage.** The example query in the prompt is, word for word, the handwritten query of Q1, and C3 describes the same kind of damage. Those 2 of the 13 cases may be easier than the rest.
- **That there are no false alarms.** The 13 descriptions were checked twice, once with each prompt. All are short and clear, and the three collisions among them were sent without their statement. The extra `item_not_covered` in run 2 shows that wrong signals do happen.
- **Anything about the other signals.** No case covers `invalid_licence`, `intentional_act`, `racing`, `commercial_use`, `gross_negligence` or `other`.

### Writer with the real model

One run, one text per case. The claims and policies are the samples in `data/`, and the verdict and its clause come from the real engine. **The supporting clauses were chosen by hand**, not by retrieval, to include difficult ones. The script only checks the citations: **a person judged the texts**, reading all seven against the clauses.

| | Run 1 |
|---|---|
| Date | 2026-12-28 |
| Model | `claude-sonnet-5-6`, effort `medium` |
| Calls | 7 |
| Cost | 0.0440 USD |
| Slowest call | 3.5 s |
| Citation check passed | 7/7 |
| Judged correct by a person | 7/7 |
| Texts that used a supporting clause | 2/7 |

| Case | Verdict, rule's clause | What we looked at | What happened |
|---|---|---|---|
| `collision-comprehensive-deductible` | Covered, 3.1.1 | It says that a deductible applies, without an amount | It does, and cites supporting clause 3.2.1 for it |
| `collision-extended-third-party` | Not covered, 2.3.2 | The reason is the tier, although 3.1.1 pays for collisions | It gives the tier as the reason, and adds supporting clause 7.2.1: liability cover never pays for the insured vehicle |
| `glass-third-party` | Not covered, 2.2.2 | The reason is the tier, although 4.1.1 pays for broken glass | It gives the tier as the reason, and does not mention 4.1.1 |
| `theft-comprehensive` | Covered, 5.1.1 | It does not name 5.1.3, which 5.2.1 mentions but was not given, and does not say whether an exclusion applies | It does neither. It names only 5.1.1 |
| `hail-comprehensive` | Covered, 6.1.1 | It does not name 4.1.4, 8.1.2 or 11.2.3, which 6.1.2 and 6.2.1 mention but were not given | It names none of them, only 6.1.1 |
| `theft-expired-policy` | Not covered, 2.5.2 | The dates are right and in words, and the loss is after the last day | All three dates are right and in words, and it says that the loss came after the policy ended |
| `glass-extended-third-party` | Covered, 4.1.1 | With no supporting clauses, as when retrieval is down, the rule's clause is enough | It explains the verdict with 4.1.1 alone |

The prompt and the effort were not changed after this run.

#### What this run does not prove

- **How good the texts are in general.** Seven cases, run once each and read by one person, do not measure quality. The same claim can get a different text each time.
- **That supporting clauses help.** Only 2 of the 7 texts used one, although six cases had them.
- **That the model never names a clause it was not given.** No text cited a supporting clause that mentions another one, so the theft and hail cases hardly tested this. The citation check is there for when it happens.
- **How it does with the clauses that retrieval finds.** Those may be less relevant than the ones chosen by hand.
