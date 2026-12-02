# Exp 3 report

Conditions run: none, seed, learn, oracle. Rounds: 12, 40 loop people per round.

## KG errors of the loop people after the last round

fixed = the true fact is back and the wrong value gone; partial = the true fact is back but the wrong value stays; harmful = accepted edits that are not true in the true KG.

| condition | errors | fixed | partial | still open | harmful edits | accepted edits |
|---|---|---|---|---|---|---|
| none | 680 | 80 | 0 | 600 | 33 | 111 |
| seed | 680 | 71 | 0 | 609 | 29 | 99 |
| learn | 680 | 69 | 0 | 611 | 24 | 92 |
| oracle | 680 | 65 | 0 | 615 | 27 | 91 |

## Curator decisions over all rounds

KG error = the question goes through a KG error (the true KG answers differently); the cases with and without lessons are the within-condition split (guided_share).

| condition | cases | KG error | exact repair | called bad_key | KG right | edited anyway | harmful edits |
|---|---|---|---|---|---|---|---|
| none | no lessons | 131 | 84/131 (64%) | 3/131 (2%) | 169 | 21/169 (12%) | 33 |
| seed | with lessons | 99 | 57/99 (58%) | 15/99 (15%) | 138 | 10/138 (7%) | 22 |
| seed | no lessons | 33 | 21/33 (64%) | 2/33 (6%) | 37 | 6/37 (16%) | 7 |
| learn | with lessons | 104 | 51/104 (49%) | 30/104 (29%) | 140 | 7/140 (5%) | 17 |
| learn | no lessons | 29 | 20/29 (69%) | 2/29 (7%) | 30 | 6/30 (20%) | 7 |
| oracle | with lessons | 93 | 51/93 (55%) | 19/93 (20%) | 128 | 10/128 (8%) | 20 |
| oracle | no lessons | 30 | 21/30 (70%) | 2/30 (7%) | 36 | 3/36 (8%) | 7 |

Exact repairs per round, paired with `none` (same people each round):

| condition | rounds none repairs more | equal | rounds none repairs fewer |
|---|---|---|---|
| seed | 7 | 5 | 0 |
| learn | 6 | 6 | 0 |
| oracle | 9 | 3 | 0 |

## Rounds: none

| round | questions | key right | failed | accepted | exact repairs | harmful | edits on correct KG | right actions (lessons) | right actions (no lessons) | re-check solved | lessons |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 42 | 36/42 (86%) | 25 | 11 | 7 | 4 | 1 | - | 18/25 (72%) | - | 0 |
| 2 | 56 | 41/56 (73%) | 34 | 9 | 7 | 2 | 2 | - | 27/34 (79%) | 6/11 (55%) | 0 |
| 3 | 47 | 33/47 (70%) | 26 | 11 | 8 | 3 | 2 | - | 21/26 (81%) | 5/9 (56%) | 0 |
| 4 | 41 | 32/41 (78%) | 16 | 9 | 6 | 3 | 1 | - | 12/16 (75%) | 8/11 (73%) | 0 |
| 5 | 47 | 43/47 (91%) | 17 | 6 | 6 | 0 | 1 | - | 14/17 (82%) | 4/9 (44%) | 0 |
| 6 | 39 | 33/39 (85%) | 20 | 7 | 5 | 2 | 2 | - | 15/20 (75%) | 4/6 (67%) | 0 |
| 7 | 45 | 32/45 (71%) | 26 | 9 | 6 | 3 | 2 | - | 18/26 (69%) | 5/7 (71%) | 0 |
| 8 | 37 | 25/37 (68%) | 24 | 10 | 6 | 4 | 1 | - | 16/24 (67%) | 7/9 (78%) | 0 |
| 9 | 49 | 40/49 (82%) | 27 | 10 | 7 | 3 | 3 | - | 20/27 (74%) | 5/10 (50%) | 0 |
| 10 | 52 | 42/52 (81%) | 33 | 14 | 10 | 4 | 3 | - | 28/33 (85%) | 9/10 (90%) | 0 |
| 11 | 50 | 38/50 (76%) | 29 | 7 | 5 | 2 | 1 | - | 24/29 (83%) | 7/14 (50%) | 0 |
| 12 | 43 | 32/43 (74%) | 23 | 8 | 5 | 3 | 2 | - | 18/23 (78%) | 5/7 (71%) | 0 |

## Rounds: seed

| round | questions | key right | failed | accepted | exact repairs | harmful | edits on correct KG | right actions (lessons) | right actions (no lessons) | re-check solved | lessons |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 45 | 39/45 (87%) | 28 | 9 | 6 | 3 | 0 | 14/20 (70%) | 7/8 (88%) | - | 3 |
| 2 | 59 | 43/59 (73%) | 35 | 5 | 5 | 0 | 0 | 19/25 (76%) | 7/10 (70%) | 6/9 (67%) | 3 |
| 3 | 46 | 32/46 (70%) | 25 | 9 | 7 | 2 | 1 | 18/23 (78%) | 2/2 (100%) | 3/5 (60%) | 3 |
| 4 | 41 | 32/41 (78%) | 15 | 7 | 5 | 2 | 0 | 9/11 (82%) | 3/4 (75%) | 7/9 (78%) | 2 |
| 5 | 47 | 43/47 (91%) | 19 | 5 | 5 | 0 | 0 | 17/18 (94%) | 1/1 (100%) | 4/7 (57%) | 2 |
| 6 | 39 | 33/39 (85%) | 20 | 6 | 4 | 2 | 2 | 9/13 (69%) | 5/7 (71%) | 4/5 (80%) | 2 |
| 7 | 49 | 35/49 (71%) | 28 | 9 | 6 | 3 | 2 | 17/22 (77%) | 3/6 (50%) | 4/6 (67%) | 2 |
| 8 | 37 | 24/37 (65%) | 23 | 10 | 6 | 4 | 2 | 10/18 (56%) | 5/5 (100%) | 7/9 (78%) | 2 |
| 9 | 49 | 40/49 (82%) | 27 | 9 | 6 | 3 | 3 | 13/17 (76%) | 6/10 (60%) | 4/10 (40%) | 2 |
| 10 | 52 | 43/52 (83%) | 33 | 15 | 10 | 5 | 3 | 21/24 (88%) | 6/9 (67%) | 8/9 (89%) | 2 |
| 11 | 50 | 38/50 (76%) | 30 | 8 | 5 | 3 | 1 | 20/26 (77%) | 4/4 (100%) | 7/15 (47%) | 2 |
| 12 | 42 | 33/42 (79%) | 24 | 7 | 5 | 2 | 2 | 18/20 (90%) | 3/4 (75%) | 5/8 (62%) | 2 |

## Rounds: learn

| round | questions | key right | failed | accepted | exact repairs | harmful | edits on correct KG | right actions (lessons) | right actions (no lessons) | re-check solved | lessons |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 40 | 34/40 (85%) | 24 | 7 | 4 | 3 | 0 | 13/19 (68%) | 5/5 (100%) | - | 4 |
| 2 | 58 | 43/58 (74%) | 34 | 6 | 6 | 0 | 0 | 24/28 (86%) | 2/6 (33%) | 5/7 (71%) | 4 |
| 3 | 48 | 34/48 (71%) | 26 | 8 | 6 | 2 | 1 | 17/23 (74%) | 3/3 (100%) | 4/6 (67%) | 5 |
| 4 | 43 | 33/43 (77%) | 18 | 8 | 6 | 2 | 1 | 10/15 (67%) | 2/3 (67%) | 6/8 (75%) | 4 |
| 5 | 46 | 42/46 (91%) | 18 | 6 | 6 | 0 | 0 | 13/14 (93%) | 4/4 (100%) | 4/8 (50%) | 4 |
| 6 | 41 | 36/41 (88%) | 19 | 5 | 4 | 1 | 1 | 13/17 (76%) | 1/2 (50%) | 5/6 (83%) | 4 |
| 7 | 46 | 33/46 (72%) | 26 | 9 | 6 | 3 | 2 | 14/19 (74%) | 4/7 (57%) | 4/5 (80%) | 5 |
| 8 | 38 | 25/38 (66%) | 25 | 10 | 6 | 4 | 2 | 15/22 (68%) | 2/3 (67%) | 7/9 (78%) | 6 |
| 9 | 50 | 42/50 (84%) | 27 | 8 | 6 | 2 | 2 | 16/21 (76%) | 3/6 (50%) | 5/10 (50%) | 7 |
| 10 | 52 | 42/52 (81%) | 34 | 10 | 8 | 2 | 1 | 20/27 (74%) | 6/7 (86%) | 7/8 (88%) | 6 |
| 11 | 48 | 36/48 (75%) | 28 | 7 | 5 | 2 | 1 | 16/21 (76%) | 7/7 (100%) | 7/10 (70%) | 6 |
| 12 | 42 | 32/42 (76%) | 24 | 8 | 5 | 3 | 2 | 13/18 (72%) | 5/6 (83%) | 5/7 (71%) | 6 |

## Rounds: oracle

| round | questions | key right | failed | accepted | exact repairs | harmful | edits on correct KG | right actions (lessons) | right actions (no lessons) | re-check solved | lessons |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 39 | 33/39 (85%) | 24 | 7 | 4 | 3 | 0 | 15/20 (75%) | 3/4 (75%) | - | 5 |
| 2 | 53 | 41/53 (77%) | 31 | 6 | 5 | 1 | 1 | 17/24 (71%) | 6/7 (86%) | 5/7 (71%) | 3 |
| 3 | 48 | 34/48 (71%) | 26 | 9 | 7 | 2 | 1 | 15/20 (75%) | 6/6 (100%) | 4/6 (67%) | 5 |
| 4 | 41 | 32/41 (78%) | 15 | 7 | 5 | 2 | 0 | 11/13 (85%) | 1/2 (50%) | 7/9 (78%) | 5 |
| 5 | 46 | 42/46 (91%) | 17 | 4 | 4 | 0 | 0 | 14/16 (88%) | 1/1 (100%) | 3/7 (43%) | 5 |
| 6 | 41 | 35/41 (85%) | 20 | 5 | 4 | 1 | 1 | 9/11 (82%) | 6/9 (67%) | 3/4 (75%) | 5 |
| 7 | 45 | 31/45 (69%) | 25 | 9 | 6 | 3 | 2 | 11/17 (65%) | 6/8 (75%) | 4/5 (80%) | 6 |
| 8 | 33 | 21/33 (64%) | 20 | 9 | 5 | 4 | 1 | 9/14 (64%) | 5/6 (83%) | 8/9 (89%) | 6 |
| 9 | 50 | 40/50 (80%) | 27 | 7 | 5 | 2 | 2 | 15/22 (68%) | 5/5 (100%) | 5/9 (56%) | 6 |
| 10 | 51 | 41/51 (80%) | 34 | 13 | 9 | 4 | 2 | 22/26 (85%) | 6/8 (75%) | 6/7 (86%) | 6 |
| 11 | 47 | 36/47 (77%) | 28 | 7 | 5 | 2 | 1 | 18/22 (82%) | 6/6 (100%) | 7/13 (54%) | 7 |
| 12 | 37 | 30/37 (81%) | 20 | 8 | 5 | 3 | 2 | 12/16 (75%) | 3/4 (75%) | 4/7 (57%) | 7 |

## Probe: official questions about loop people, Solver on the current KG

| condition | after round | through an error | clean | all |
|---|---|---|---|---|
| none | 0 | 44/208 (21%) | 81/100 (81%) | 125/308 (41%) |
| none | 3 | 49/208 (24%) | 81/100 (81%) | 130/308 (42%) |
| none | 6 | 50/208 (24%) | 80/100 (80%) | 130/308 (42%) |
| none | 9 | 56/208 (27%) | 80/100 (80%) | 136/308 (44%) |
| none | 12 | 64/208 (31%) | 80/100 (80%) | 144/308 (47%) |
| seed | 0 | 45/208 (22%) | 81/100 (81%) | 126/308 (41%) |
| seed | 3 | 47/208 (23%) | 79/100 (79%) | 126/308 (41%) |
| seed | 6 | 49/208 (24%) | 81/100 (81%) | 130/308 (42%) |
| seed | 9 | 56/208 (27%) | 81/100 (81%) | 137/308 (44%) |
| seed | 12 | 61/208 (29%) | 81/100 (81%) | 142/308 (46%) |
| learn | 0 | 45/208 (22%) | 81/100 (81%) | 126/308 (41%) |
| learn | 3 | 49/208 (24%) | 79/100 (79%) | 128/308 (42%) |
| learn | 6 | 50/208 (24%) | 81/100 (81%) | 131/308 (43%) |
| learn | 9 | 55/208 (26%) | 81/100 (81%) | 136/308 (44%) |
| learn | 12 | 59/208 (28%) | 81/100 (81%) | 140/308 (45%) |
| oracle | 0 | 46/208 (22%) | 81/100 (81%) | 127/308 (41%) |
| oracle | 3 | 48/208 (23%) | 81/100 (81%) | 129/308 (42%) |
| oracle | 6 | 49/208 (24%) | 80/100 (80%) | 129/308 (42%) |
| oracle | 9 | 57/208 (27%) | 81/100 (81%) | 138/308 (45%) |
| oracle | 12 | 64/208 (31%) | 81/100 (81%) | 145/308 (47%) |

## Transfer: one round on test people with the frozen library

| condition | questions | failed | accepted | exact repairs | harmful | edits on correct KG | right actions |
|---|---|---|---|---|---|---|---|
| none | 68 | 40 | 15 | 12 | 3 | 2 | 34/40 (85%) |
| seed | 70 | 41 | 15 | 12 | 3 | 2 | 34/41 (83%) |
| learn | 72 | 43 | 14 | 11 | 3 | 2 | 35/43 (81%) |
| oracle | 69 | 41 | 14 | 11 | 3 | 2 | 35/41 (85%) |

## Lessons: seed

Accepted operations: {}; refused: {}. Unseeded lessons found: single_valued_update: no; full_dates: no; same_name_entity: no.

| id | origin | status | applies when | uses | good | bad | text |
|---|---|---|---|---|---|---|---|
| S1 | seed | active | kg_differs | 109 | 76 | 33 | The answer key comes from an automatic question writer and can be wrong, and so can the KG. When they differ, let the passages decide: if a passage states the key's value for this entity, the KG is wrong, so edit it; if a passage states the KG's value, the key is wrong, so make no edit; if no passage states either, make no edit. |
| S2 | seed | pruned | two_step, kg_differs | 16 | 6 | 10 | In a two-step question whose key differs from the KG, the error is often in the first relation (the middle entity), not in the final value. Check the first step against the passages before editing the last fact. |
| S3 | seed | active | gap_question | 127 | 90 | 37 | Questions written from reported gaps carry a value the question writer read in a passage, sometimes misread. Edit only if a shown passage explicitly states that fact for this entity; otherwise make no edit. |

## Lessons: learn

Accepted operations: {'add': 5, 'revise': 10}; refused: {'seed lesson protected': 2, 'near-duplicate of L1': 3, 'near-duplicate of L2': 2, 'empty or too long': 1, 'near-duplicate of L5': 2}. Unseeded lessons found: single_valued_update: no; full_dates: no; same_name_entity: no.

| id | origin | status | applies when | uses | good | bad | text |
|---|---|---|---|---|---|---|---|
| S1 | seed | active | kg_differs | 87 | 65 | 22 | The answer key comes from an automatic question writer and can be wrong, and so can the KG. When they differ, let the passages decide: if a passage states the key's value for this entity, the KG is wrong, so edit it; if a passage states the KG's value, the key is wrong, so make no edit; if no passage states either, make no edit. |
| S2 | seed | pruned | two_step, kg_differs | 6 | 2 | 4 | In a two-step question whose key differs from the KG, the error is often in the first relation (the middle entity), not in the final value. Check the first step against the passages before editing the last fact. If the passages support the key's value for the intermediate entity, do not edit the final value even if it differs from the KG. |
| S3 | seed | active | gap_question | 101 | 74 | 27 | Questions written from reported gaps carry a value the question writer read in a passage, sometimes misread. Edit only if a shown passage explicitly states that fact for this entity; otherwise make no edit. |
| L1 | learned | active | kg_differs, attr | 56 | 50 | 6 | When the KG answer differs from the key for an attribute question, check the passages first. If a passage states the key's value, the KG is wrong and should be edited. If a passage states the KG's value, the key is likely wrong and no edit should be made. If no passage states either value, make no edit. |
| L2 | learned | pruned | gap_question, kg_differs, rel | 6 | 1 | 5 | For relation questions where the key differs from the KG and the question is a gap question, verify the specific entity's value in the passages. If a passage explicitly states the key's value for that entity, edit the KG. If a passage states the KG's value, the key is likely wrong and no edit should be made. If no passage states either value, make no edit. |
| L3 | learned | active | gap_question, two_step, kg_differs, rel | 4 | 2 | 2 | When a multi-step relation question is a gap question and the KG differs from the key, the error often lies in the intermediate entity resolution rather than the final fact. Do not edit the KG based solely on the key's final value; first verify if the intermediate entity is correctly identified in the passages before checking the final attribute. |
| L4 | learned | active | gap_question, kg_differs, attr | 2 | 2 | 0 | When a gap question about an attribute differs from the key, do not edit the KG unless a passage explicitly states the key's value. If the key's value is not stated in the passages, the edit is likely based on a misread or error in the key, and the KG value should be kept. |
| L5 | learned | active | gap_question, two_step, kg_differs, attr | 0 | 0 | 0 | When a multi-step attribute question is a gap question and the KG differs from the key, do not edit the KG unless a passage explicitly states the key's value. Often the key is wrong due to misidentifying the intermediate entity or misreading the final fact; verify the intermediate entity first, then check if the passage supports the key's final value before editing. |

## Lessons: oracle

Accepted operations: {'add': 6, 'revise': 13}; refused: {'near-duplicate of L1': 1, 'seed lesson protected': 1, 'near-duplicate of L3': 3, 'near-duplicate of L5': 4, 'near-duplicate of S3': 1, 'near-duplicate of L6': 1}. Unseeded lessons found: single_valued_update: no; full_dates: no; same_name_entity: no.

| id | origin | status | applies when | uses | good | bad | text |
|---|---|---|---|---|---|---|---|
| S1 | seed | active | kg_differs | 101 | 72 | 29 | The answer key comes from an automatic question writer and can be wrong, and so can the KG. When they differ, let the passages decide: if a passage states the key's value for this entity, the KG is wrong, so edit it; if a passage states the KG's value, the key is wrong, so make no edit; if no passage states either, make no edit. |
| S2 | seed | active | two_step, kg_differs | 43 | 26 | 17 | In a two-step question whose key differs from the KG, the error is often in the first relation (the middle entity), not in the final value. Check the first step against the passages before editing the last fact. |
| S3 | seed | active | gap_question | 102 | 66 | 36 | Questions written from reported gaps carry a value the question writer read in a passage, sometimes misread. Edit only if a shown passage explicitly states that fact for this entity; otherwise make no edit, even if the KG is empty. |
| L1 | learned | pruned | gap_question, kg_differs, attr | 7 | 3 | 4 | When a question about an attribute is marked as a gap question and the KG differs from the key, do not edit the KG based on the key alone. Only edit if a shown passage explicitly states the key's value for that specific entity; otherwise, assume the key is wrong and make no edit. |
| L2 | learned | pruned | two_step, kg_differs, attr | 5 | 1 | 4 | In two-step questions where the KG differs from the key and the attribute is the final value, verify the intermediate entity first. If the intermediate entity is correct but the final value differs, check the passages for the final value before deciding to edit the KG. |
| L3 | learned | active | gap_question, kg_differs, attr | 39 | 25 | 14 | For attribute questions where the key differs from the KG and the question is a gap question, verify the specific value in the passages. If a passage explicitly states the key's value for that entity, edit the KG to match the key; otherwise, keep the KG value (or make no edit if empty) regardless of whether the key appears reasonable. |
| L4 | learned | active | chain_question, kg_differs, rel | 14 | 11 | 3 | In chain questions where the KG differs from the key, check the intermediate entity first. If the error lies in the middle entity (e.g., wrong place of birth leading to a wrong country), do not edit the final value yet; fix the intermediate fact based on the passages. |
| L5 | learned | active | gap_question, kg_differs, attr | 13 | 7 | 6 | In attribute gap questions where the key differs from the KG, do not edit the KG based solely on the key's value. Only edit if a passage explicitly states the key's value for the specific entity; otherwise, keep the KG value even if the key appears reasonable. |
| L6 | learned | active | gap_question, kg_empty, attr | 1 | 1 | 0 | In attribute questions where the KG is empty and the question is a gap question, do not add the key's value unless a passage explicitly states that specific value for that entity. If no passage states the value, make no edit. |
