# Exp 3 results (2026-12-02)

Full generated report: [exp3_report.md](exp3_report.md). Code: branch `exp1-directed-design`, commits `b1480e0`
(loop), `4b91e32` (pilot fixes). The analysis sections "Curator decisions over all rounds" and the paired
per-round table were added after the run and re-run locally on the downloaded outputs
(`runs/colab/exp3/`, not in git).

## What was run

* **Compute.** One Colab A100, vLLM serving Qwen3.5-9B as Challenger, Solver, Curator and verifier. The
  session ran about 3.5 h: setup, two pilots, and the main run (1 h 45 min, four conditions in one process).
* **KG with errors.** 30% of the facts Wikipedia states about the 1,000 region-B people were changed: 1,124
  errors (562 deleted, 562 corrupted). 680 of them are on the 600 loop people and 444 on the 400 test people.
* **Loop.** There were 12 rounds of 40 loop people each. Each person gets two chains whose first fact uses one of
  15 keys that Wikipedia usually states. The first 20 people of the round also get Mode B gap reports. The
  Challenger uses BM25 passages and the fixed rules: a correction or a gap must cite a passage. The Solver
  answers each question 4 times, and questions it fails go to the Exp 2 Curator (v2). Accepted edits are
  written into the KG for the next round.
* **Conditions.**
  * `none`: no lessons.
  * `seed`: three seed lessons about the Challenger's questions, frozen.
  * `learn`: seed lessons plus reflection after each round, with label-free signals.
  * `oracle`: like `learn`, but the reflection and the lesson statistics see true-KG outcomes.

  In the lesson conditions, 80% of cases see up to three lessons and 20% see none (a within-condition
  control).
* **Probe.** 104 official questions that go through an error, plus 50 clean ones, all about loop people.
  The Solver answers each twice on the current KG every 3 rounds.
* **Transfer.** One round on 60 test people, with the library frozen.

## Pilot fixes

| Problem found in the pilot (round 1) | Fix |
|---|---|
| Date edits failed with "unresolvable new object" or "old fact not found". kopl's relation index is a `defaultdict`, so a Solver program with `Relate("date of birth")` inserts an empty entry, and the Curator then treated attribute keys as relations. | `is_relation_key` checks for non-empty entries; regression test added. Accepted edits in round 1 went from 1 to 4–9. |
| Updates whose new value equals the current KG value. | `build_edit` refuses them. |
| Seed lessons v1 stated Exp 1's wrong-key rates ("wrong about half the time"). The Curator then called right keys wrong even when the cited passage stated the key's value. | Seed lessons v2 keep the warning but let the passages decide both ways (`SEED_SETS` in `experiments/exp3/lessons.py`). |
| The reflection tried to revise protected seed lessons, and those operations were refused. | The library shown to the reflection marks protected lessons; the prompt says to add a new lesson instead. |

Round-1 A/B on the same questions (round 1 plus transfer: 42 cases, 15 of them through a KG error):

| condition | exact repairs | KG errors called bad_key | edits on a correct KG |
|---|---|---|---|
| no lessons | 9/15 | 1 | 1 |
| seed v1 | 5/15 | 8 | 0 |
| seed v2 | 7/15 | 2 | 0 |

**The date bug also affected Exp 2 v2.** In 169 Curator samples, the old value matched the shown KG answer
and the edit still failed with "old fact not found". Another 13 date additions failed as "unresolvable".
28 of the 128 wrong-value cases had at least one such sample, so the v2 repair rate for wrong dates is
an underestimate.

## Result 1: the loop repairs the KG, but slowly (`none`)

* **Questions.** Over 12 rounds there were 548 questions (385 from chains, 163 from gaps), and 78% of the
  answer keys were right. Mode A rejected 58% of the sampled paths.
* **Repairs.** The Solver failed 300 questions, and 131 of those went through a KG error. The Curator made an
  exact repair on 84 of the 131 (64%). On the 169 failed questions where the KG was right, it still edited
  21 times (12%).
* **KG.** After 12 rounds, 80 of the 680 loop errors are fixed (12%): 56/343 corrupted values and 24/337
  deleted facts. There were 111 accepted edits; 33 of them are not true in G\* (see "Harmful edits" below).
* **Coverage is the bottleneck.** Only about one error in five was ever reached by a failed question. Mode A
  samples chains from the current KG, so it cannot reach a deleted fact; only Mode B gaps can, and deleted
  facts are repaired less often.
* **Probe.** Accuracy on questions through an error rises from 21% to 31%. Clean questions stay at 81–80%.

## Result 2: lessons make the Curator more cautious, not better

| condition | errors fixed (of 680) | accepted edits | not true in G\* | probe through an error, after round 12 |
|---|---|---|---|---|
| none | 80 | 111 | 33 | 31% |
| seed | 71 | 99 | 29 | 29% |
| learn | 69 | 92 | 24 | 28% |
| oracle | 65 | 91 | 27 | 31% |

Curator decisions over all 12 rounds, with and without lessons:

| condition | cases | KG error: exact repair | KG error: called bad_key | KG right: edited anyway |
|---|---|---|---|---|
| none | no lessons | 84/131 (64%) | 3/131 | 21/169 (12%) |
| seed | with lessons | 57/99 (58%) | 15/99 | 10/138 (7%) |
| learn | with lessons | 51/104 (49%) | 30/104 | 7/140 (5%) |
| oracle | with lessons | 51/93 (55%) | 19/93 | 10/128 (8%) |
| seed / learn / oracle | no lessons (20% control) | 62/92 (67%) | 6/92 | 15/103 (15%) |

* **Effect on repairs.** Each round gives every condition the same people. `none` makes at least as many
  exact repairs as every lesson condition in every round. Against `seed` it is ahead in 7 of 12 rounds,
  against `learn` in 6, and against `oracle` in 9; it is never behind.
* **The trade.** Lessons buy fewer edits on a correct KG and fewer edits that are not in G\*. The price is
  more right keys dismissed as bad_key, so fewer repairs. Learning makes this stronger than the frozen
  seeds do: on KG errors, `learn` repairs 49% of cases with lessons and calls 29% bad_key.
* **Why the learning drifts this way.** The label-free signals only see edits that fail: no citation, the
  passage does not state the fact, or the edit cannot apply. A missed repair ("no edit") is never scored. So
  lessons that say "do not edit unless …" collect good statistics, and the reflection writes more of them.
  The oracle shows the truth to the reflection, but the lessons it wrote were also cautious (L3, L5 "keep
  the KG value"). Its statistics improved; its repairs did not.
* **Transfer.** With the library frozen, the conditions are the same: 11–12 exact repairs, 3 edits not in
  G\*, and 2 edits on a correct KG.

## What the Curator learned

* **`learn`.** It made 5 adds and 10 revisions. Ten operations were refused, seven of them as near-duplicates.
  At the end, 6 lessons are active and S2 was pruned. The learned lessons restate S1 and S3 for narrower
  tags. For example, L1 is S1 restricted to attribute questions; it was used 56 times (50 good, 6 bad).
* **`oracle`.** It made 6 adds and 13 revisions. Its lessons are similar, plus L4: "fix the middle entity
  of a chain first".
* **No unseeded lesson appeared** in either condition (single-valued update, full dates, same-name entity).
  Two of these problems hardly occurred: the v2 prompt already asks for "update" on single-valued keys, and
  no edit wrote a year for a full date. Same-name and wrong-type entities did occur: the type check failed
  9–12 times per condition. The reflection never turned this into a lesson; it focused on the
  bad_key-versus-edit decision instead.

## Harmful edits (`none`, 33 accepted edits not true in G\*)

This is a rough manual split by me, with no human audit. Every accepted edit passed the source gate, so a
shown passage states each one.

| kind | n | examples |
|---|---|---|
| The passage states a value that G\* lacks or gives differently (who is right needs an audit) | 15 | Jennifer Hudson born 1981 (G\*: 1971); Titus Welliver born 1962 (G\*: 1961); Albert Brooks born "Albert Lawrence Einstein"; a newer admission rate |
| An update replaced one of two values that G\* holds | 5 | Robert Bolt's death date (G\* has 20 and 21 Feb 1995); Bonnie Raitt educated at Harvard → Radcliffe |
| Wrong entity with the same name, or wrong type | 7 | Miami → another "Miami"; a place of birth set to a country |
| Wrong meaning of the key | 6 | "name in native language" filled with a full English name; manner of death = "pneumonia" |

## Findings

1. **A training-free loop can repair a KG with many errors.** In 12 small rounds it fixed 12% of the loop
   errors, and Solver accuracy on questions through an error rose from 21% to 31%, with no loss on clean
   questions. The limit is coverage: the Challenger reached about one error in five, and deleted facts can
   only be reached through Mode B.
2. **The lesson library did not help the Curator.** Every lesson condition repaired less than `none`. The
   lessons shift the Curator toward caution: fewer edits on a correct KG, but more right keys dismissed.
   Seed wording matters a lot: v1 cut round-1 repairs from 9/15 to 5/15.
3. **Label-free reflection cannot see missed repairs, so it learns caution.** Oracle feedback did not fix
   this, because the reflection still wrote cautious lessons.
4. **Self-written lessons stayed at the level of the seeds.** They restate the decision rule and never
   capture an edit-format problem, although structure checks flagged same-name entities in every condition.

## Limitations

* One run with one defect seed. Per-round counts are small (5–10 repairs), and the paired comparison over 12
  rounds is a sign count, not a test over clusters.
* "Harmful" means not true in G\*. About half of these edits are passage-backed values where Wikipedia and G\*
  disagree. Without a human audit, some may be G\* errors.
* The judge, verifier and all agents are the same 9B model.

## Next steps (not run)

* **A signal for missed repairs.** For example, score a "no edit" or a bad_key as bad when the same fact
  fails again in a later round, or when two independent questions agree on the key's value.
* **Coverage.** Direct Mode B toward the keys Wikipedia states, so that deleted facts are reached. Ask more
  than one question per suspicious fact, and reject fewer Mode A paths.
* **Lessons from the checks.** Show the reflection the structure-check failures grouped by kind, so it can
  write edit-format lessons (same-name entities, key meaning).
* **Rerun the Exp 2 v2 Curator with the date fix.**
