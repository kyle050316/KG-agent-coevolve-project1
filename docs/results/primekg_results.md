# PrimeKG drug–disease sandbox: Exp 1 (Mode B) and Exp 2 (2026-12-02)

Run 1 first, then the v2 rerun of the same day (aliases, extract-then-compare, harder Solver questions).

Code: `experiments/primekg/` (build_sandbox, report_mode_b, near_hits), `configs/primekg.yaml`, commit
`0ade713` for the run. One A100 for about 30 minutes (about 4 compute units). Full reports are in
`runs/colab/primekg/primekg/results/` (not committed).

## Setup

* **KG.** PrimeKG drug–disease edges from the PrimeKG CRC project (`drug_disease.csv`): 1,691 DrugBank drugs
  with at least one indication and 3 abstracts, 1,972 Mondo diseases, 36,117 edges (24,746
  contraindication, 9,041 indication, 2,330 off-label use). No other node types.
* **Evidence.** Each drug's PubMed abstracts from that project's search (`"<drug>"[Title/Abstract]` with the
  therapeutic-use or drug-therapy subheading, top 20 by relevance): 91,815 passages. They are not literature
  for each edge.
* **Literature-stated facts (S).** One sentence of the drug's abstracts names the disease (exact Mondo name)
  and has a treatment word (risk words for contraindications): 869 of 14,820 facts in the two regions (6%).
* **Regions.** A = 300 drugs (Exp 1), B = 400 drugs (Exp 2), disjoint, stratified by PubMed hits.
* **Exp 1 Mode B.** 148 errors in region A (40% of its S facts; 74 deleted edges, 74 edges rewired to
  another disease), all 300 drugs audited under four evidence conditions. Mode A is not run: drug–disease
  relations are many-to-many and Mode A chains need one entity at each step.
* **Exp 2.** Template questions "How is <drug> related to <disease>?" (Find, Find, QueryRelation); 8,595
  traceable, 489 can carry an error. 100 deleted and 100 rewired edges, one per case; 12 correct-KG cases
  where the Solver fails anyway. Curator v2 settings (5 sampled runs).

## Exp 1 Mode B: can the Challenger find the errors of a drug?

| condition | claims | precision exact (with near hits) | recall exact (with near hits) | deleted / rewired (exact) |
|---|---|---|---|---|
| KG only | 5 | 0/5 (1/5) | 0% (1%) | 0% / 0% |
| KG + own knowledge | 333 | 3% (8%) | 4% (11%) | 3% / 5% |
| KG + PubMed abstracts | 509 | 9% (14%) | 18% (26%) | 15% / 20% |
| KG + true KG (upper bound) | 129 | 92% (95%) | 78% (78%) | 72% / 84% |

Near hit = the claimed disease is an ancestor or descendant (within 3 is_a steps in Mondo) of the true one,
e.g. "Gaucher disease type 3" for "Gaucher disease". Many remaining "errors" are real uses missing from
PrimeKG (bleomycin for testicular cancer), so precision is a lower bound.

## Exp 2: can the Curator repair the edge behind a failed question?

| | result |
|---|---|
| errors that make the Solver fail | 200 / 200 (the Solver does not fall back on memory here) |
| missing edge: cause found / exact repair | 98% / 41% |
| missing edge: exact edit proposed but rejected by the verifier | 27 of 68 |
| rewired edge: cause found | 0% (99 of 100 diagnosed as missing) |
| rewired edge: right edge added / question answered again / exact repair | 73 / 49 / 0 |
| end-to-end exact repair (200) / question answered again | 20.5% / 45% |
| with a majority vote over 5 runs | 47 / 200 exact |
| gold passage among the shown evidence | 172 / 200 |
| edits on a correct KG | 0 / 12 |
| accepted edits true in the true KG | 97 / 104 |
| neighbour questions broken | 0 / 5,334 |

## Compared with KQA Pro + Wikipedia (Curator v2)

| | KQA Pro + Wikipedia | PrimeKG + PubMed |
|---|---|---|
| Mode B recall with documents | 38% | 18% (26% with near hits) |
| Mode B recall with own knowledge | 10% | 4% (11%) |
| Exp 2 end-to-end exact repair | 33% | 20.5% (45% answer the question again) |
| Exp 2 wrong facts repaired exactly | 35% of failed | 0% |
| verifier confirms the cited passage | 75% | 61% |
| edits on a correct KG | 2 / 125 | 0 / 12 |

## Findings

1. Finding errors from drug-centric PubMed abstracts is about half as effective as from Wikipedia biographies
   (18% vs 38%). Part of the gap is naming granularity (26% with Mondo near hits); the rest is evidence
   coverage: only 6% of the facts are stated in a drug's top 20 abstracts.
2. The model's own knowledge helps little for drugs (4%, 11% with near hits).
3. In a many-to-many KG a wrong edge looks like a missing one: a question about the right pair only sees
   that the edge is absent. The Curator adds the right edge in most cases but never removes the wrong one,
   so exact repair of wrong edges is 0. Wrong edges need an audit of the drug's own edges (Mode B), or
   questions about the wrong pair.
4. The verifier is the main loss for missing edges (27 of 68 exact edits rejected): abstracts describe
   trials, while the claim says "the indication of X is Y". Relation labels (indication vs off-label use)
   are also hard to tell from abstracts.
5. Safety holds: no edits on a correct KG, 93% of accepted edits are true, no broken neighbour questions.
   The correct-KG control is small (12 cases), because the Solver rarely fails these template questions.

## Limits and next steps (after run 1)

* Evidence: edge-level literature (PubTator3 drug–disease relations, already downloaded in the CRC project)
  or drug labels (DailyMed), and matching by Mondo/MeSH ids with synonyms instead of exact names.
* Wrong edges: score "spurious edge removed" separately; let the Curator audit the drug's other edges of the
  same relation when it adds one.
* Questions: add single-answer question types (e.g. "Is X indicated for Y?") and Solver failures that are not
  template-trivial, so the correct-KG control is larger.

# v2 rerun: aliases, extract-then-compare, harder Solver questions

Code: commit `e736fa9` (`build_sandbox --v2`, `aliases.py`, `score_mode_b.py`, `extract_compare.py`,
`questions.py`, `solver_eval.py`, `configs/primekg2.yaml`). One A100 for about 40 minutes. Outputs are in
`runs/colab/primekg2/` (not committed).

## What changed

* **Disease aliases.** Each KG disease gets its Mondo name and EXACT synonyms, and its MeSH heading and entry
  terms (through the CRC project's Mondo to MeSH map), 7 per disease on average. An alias is used only if it is
  specific: at least 4 characters, not a generic word, not shared by two KG diseases.
* **S.** A fact is literature-stated if one sentence of the drug's abstracts names the disease by any alias
  and has a cue word, or if PubTator3 marks a "treat" relation between the drug and the disease (MeSH ids) in
  one of the drug's abstracts. S grows from 869 to 1,374 facts (indication 634 to 992). Region A now has 236
  errors (118 deleted, 118 rewired; run 1: 148).
* **Scoring.** A claim counts if its disease resolves to the error's disease by KG name or alias. Mondo near
  hits are counted as in run 1.
* **C2x, extract then compare.** Same evidence as C2. The model lists the drug–disease relations that the
  passages state. Code then compares each item with the working KG and reports missing or conflicting edges.
  The prompt gives the three relation names with one-line schema definitions (C2 has none) and nothing about
  any disease. Code drops items whose disease matches no KG disease (700 of 1,398 extracted items).
* **Questions.** Relation questions end with the answer options ("Answer with one of: indication,
  contraindication, off-label use, none"). A separate Solver evaluation adds yes/no, list and two-hop
  questions. The two-hop questions use PrimeKG gene targets, which only this evaluation adds to the KG.
* No prompt hints at specific facts: all new prompt text is either the KG schema or an answer format.

## Exp 1 Mode B (300 drugs, 236 errors)

| condition | claims | precision alias (with near hits) | recall alias (with near hits) | deleted / rewired (alias) |
|---|---|---|---|---|
| KG + own knowledge | 353 | 5% (12%) | 5% (12%) | 3% / 7% |
| KG + abstracts (C2) | 474 | 14% (16%) | 14% (17%) | 14% / 14% |
| C2, only claims that name a KG disease | 227 | 29% (34%) | 14% (17%) | 14% / 14% |
| KG + abstracts, extract then compare (C2x) | 241 | 34% (41%) | 34% (38%) | 36% / 33% |
| KG + true KG (upper bound) | 208 | 92% (93%) | 77% (77%) | 68% / 86% |

Run 1 under alias scoring: C2 precision 10%, recall 21% (25% with near hits), against 18% with exact names.

Recall by the rule that put the error's fact in S:

| fact found by | errors | C2 | C2x | true KG |
|---|---|---|---|---|
| exact name + cue word (the run-1 rule) | 145 | 17% | 41% | 77% |
| alias + cue word (with or without PubTator) | 67 | 10% | 33% | 76% |
| PubTator only | 24 | 0% | 0% | 79% |

C2x errors: of its 160 wrong claims, 136 name a pair that PrimeKG lacks, and 24 give another relation for a
pair that PrimeKG has (mostly indication against off-label use). Some of the 136 are real uses missing from
PrimeKG (sodium stibogluconate for visceral leishmaniasis, ripasudil for open-angle glaucoma). Others come
from weak statements, such as a trial whose effect is still unknown.

## Solver on harder questions

Questions about region-A drugs, 150 per type, half of them affected by an error where enough exist. The
working KG (Gw) is Exp 1's. Scores are exact match for relation and yes/no, mean set F1 for lists.

| type | true KG | Gw, unaffected | Gw, affected: follows Gw / G* / neither |
|---|---|---|---|
| relation, with options | 97% | 95% | 9 / 59 / 7 |
| yes/no | 88% | 85% | 28 / 47 / 0 |
| list: diseases of a drug | 98% | 99% | 59 / 0 / 16 |
| list: drugs of a disease | 90% | 91% | 58 / 5 / 12 |
| two-hop: drugs for a disease that target a gene | 94% | 95% | 43 / 2 / 3 |
| two-hop: genes of a drug that are linked to a disease | 92% | 93% | none affected |

All 75 affected relation questions ask about a deleted edge. The KG returns nothing, and the Solver answers
from memory, correctly in 59 cases. List and two-hop questions do not hide errors this way: the Solver
follows the KG in 77–90% of the affected cases. Yes/no is the hardest type on the true KG (88%). In most of
its failures the program returns nothing and the Solver answers "no" from memory; in a few it overrides the
KG's answer.

## Exp 2

| | run 1 | v2 |
|---|---|---|
| cases: missing edge / rewired edge / correct KG | 100 / 100 / 12 | 100 / 100 / 30 |
| errors the Solver answers right anyway (silent) | 0 / 200 | 151 / 200 |
| flagged by a wrong answer (T1) / by T1 or a KG miss (T2) | 99% / 100% | 19% / 100% |
| missing edge: exact repair | 41% | 40% |
| rewired edge: exact repair | 0% | 0% |
| end-to-end exact repair / question answered again | 20.5% / 45% | 20.0% / 37.5% |
| with a majority vote over 5 runs | 47 / 200 | 47 / 200 |
| gold passage among the shown evidence | 172 / 200 | 144 / 200 |
| verifier confirms the cited passage | 61% | 50% |
| edits on a correct KG | 0 / 12 | 0 / 30 |
| accepted edits true in the true KG | 97 / 104 | 78 / 86 |
| neighbour questions broken | 0 / 5,334 | 0 / 4,097 |

Missing-edge repair by S rule: 30 of 67 for exact-name facts, 9 of 25 for alias facts, 1 of 8 for
PubTator-only facts. On the 30 correct-KG cases the Curator never edits, but it calls 10 of them a wrong
answer key.

## Findings (v2)

1. Extract-then-compare more than doubles what the Challenger finds in the same abstracts: recall rises
   from 14% to 34%, precision from 14% to 34%. The model sees the same evidence and no KG facts; only the
   pipeline changed. When C2 reads and compares in one step, it reports fewer facts, and half of its
   claims name diseases outside the KG.
2. Alias matching matters less than expected: it raises run-1 C2 recall from 18% to 21%. The new S rule
   mostly adds facts that are harder to find. No condition other than the true KG finds a PubTator-only
   fact (0 of 24), so abstract-level PubTator relations are not a good proxy for "stated in the text".
3. With answer options, the Solver answers relation questions from memory when the KG lacks the edge.
   151 of the 200 Exp 2 errors are silent, and only T2 flags them. List and two-hop questions keep errors
   visible.
4. Exp 2 repair does not change: 40% exact for missing edges, 0% for rewired edges. The correct-KG control
   is larger (30 cases) and still has no edits.
5. Safety holds: 91% of accepted edits are true, and no neighbour question breaks.

## Next steps

* Drop PubTator-only facts from S, or require a sentence that names the disease.
* Use C2x as the Mode B Challenger here. Test the same split (the model extracts, code compares) on
  KQA Pro + Wikipedia.
* Build Exp 2 cases from list and two-hop questions, so that the Solver sees the errors instead of covering
  them from memory.
* Rewired edges still need an audit of the drug's own edges. C2x finds a third of them and could serve as
  that audit.
