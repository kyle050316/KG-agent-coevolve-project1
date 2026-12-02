# PrimeKG drug–disease sandbox: Exp 1 (Mode B) and Exp 2 (2026-12-02)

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

## Limits and next steps

* Evidence: edge-level literature (PubTator3 drug–disease relations, already downloaded in the CRC project)
  or drug labels (DailyMed), and matching by Mondo/MeSH ids with synonyms instead of exact names.
* Wrong edges: score "spurious edge removed" separately; let the Curator audit the drug's other edges of the
  same relation when it adds one.
* Questions: add single-answer question types (e.g. "Is X indicated for Y?") and Solver failures that are not
  template-trivial, so the correct-KG control is larger.
