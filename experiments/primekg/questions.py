"""Question types for the PrimeKG sandbox (v2), each with a KoPL program and an answer format in the question.

  rel        "How is <drug> related to <disease>? Answer with one of: ..."  (QueryRelation; "none" if no edge)
  yesno      "Is <drug> indicated for <disease>? Answer yes or no."        (QueryRelation, then yes/no)
  list_drug  "Which diseases is <drug> indicated for? List all of them, separated by semicolons."
  list_dis   "Which drugs are indicated for <disease>? List all ..."
  two_drugs  "Which drugs indicated for <disease> target <gene>? List all ..."     (two branches, And)
  two_genes  "Which genes targeted by <drug> are associated with <disease>? List all ..."

The formats are constraints on the answer only; they say nothing about the answer.
"""

from __future__ import annotations

import random

RELS = ("indication", "contraindication", "off-label use")
OPTS = " Answer with one of: indication, contraindication, off-label use, none."
LIST = " List all of them, separated by semicolons."
YN = " Answer yes or no."
REL_T = ["How is {d} related to {x}?", "What is the relationship between {d} and {x}?",
         "{d} has what connection to {x}?"]
YN_T = {"indication": "Is {d} indicated for {x}?", "contraindication": "Is {d} contraindicated in {x}?",
        "off-label use": "Is {x} an off-label use of {d}?"}
LIST_DRUG = {"indication": "Which diseases is {d} indicated for?",
             "contraindication": "In which diseases is {d} contraindicated?",
             "off-label use": "Which diseases is {d} used off-label for?"}
LIST_DIS = {"indication": "Which drugs are indicated for {x}?",
            "contraindication": "Which drugs are contraindicated in {x}?",
            "off-label use": "Which drugs are used off-label for {x}?"}
TWO_DRUGS = "Which drugs indicated for {x} target {g}?"
TWO_GENES = "Which genes targeted by {d} are associated with {x}?"
TYPES = ("rel", "yesno", "list_drug", "list_dis", "two_drugs", "two_genes")


def s(fn: str, inputs: list, deps: list) -> dict:
    return {"function": fn, "dependencies": deps, "inputs": inputs}


def prog_pair(d: str, x: str) -> list[dict]:
    return [s("Find", [d], []), s("Find", [x], []), s("QueryRelation", [], [0, 1])]


def prog_list(name: str, rel: str, direction: str) -> list[dict]:
    return [s("Find", [name], []), s("Relate", [rel, direction], [0]), s("QueryName", [], [1])]


def prog_and(a: str, ra: tuple, b: str, rb: tuple) -> list[dict]:
    return [s("Find", [a], []), s("Relate", list(ra), [0]), s("Find", [b], []), s("Relate", list(rb), [2]),
            s("And", [], [1, 3]), s("QueryName", [], [4])]


def candidates(drugs: list[str], adj: dict, rng: random.Random) -> list[dict]:
    """All candidate questions about ``drugs``. ``adj``: name (id -> name), rel_out (drug -> {(rel, x)}),
    rel_in ((x, rel) -> {drug}), targets (drug -> {gene}), assoc (disease -> {gene}), uniq (unique names).
    Answers are not set here: the caller executes the program on each KG."""
    name, uniq = adj["name"], adj["uniq"]
    ok = lambda *ids: all(name[i] in uniq for i in ids)  # noqa: E731
    diseases = sorted({x for d in drugs for _, x in adj["rel_out"].get(d, ())})
    out = []
    for d in drugs:
        pairs = sorted(adj["rel_out"].get(d, ()))
        linked = {x for _, x in pairs}
        dn = name[d]
        for rel, x in pairs:
            if not ok(d, x):
                continue
            out.append({"type": "rel", "drug": d, "question": rng.choice(REL_T).format(d=dn, x=name[x]) + OPTS,
                        "program": prog_pair(dn, name[x])})
            ask = rel if rng.random() < 0.5 else rng.choice([r for r in RELS if r != rel])
            out.append({"type": "yesno", "drug": d, "question": YN_T[ask].format(d=dn, x=name[x]) + YN,
                        "program": prog_pair(dn, name[x]), "asked": ask})
        for x in rng.sample(diseases, min(3, len(diseases))):  # pairs with no edge
            if x in linked or not ok(d, x):
                continue
            out.append({"type": "rel", "drug": d, "question": rng.choice(REL_T).format(d=dn, x=name[x]) + OPTS,
                        "program": prog_pair(dn, name[x])})
            ask = rng.choice(RELS)
            out.append({"type": "yesno", "drug": d, "question": YN_T[ask].format(d=dn, x=name[x]) + YN,
                        "program": prog_pair(dn, name[x]), "asked": ask})
        if ok(d):
            for rel in RELS:
                out.append({"type": "list_drug", "drug": d, "question": LIST_DRUG[rel].format(d=dn) + LIST,
                            "program": prog_list(dn, rel, "forward")})
        for rel, x in pairs:
            if ok(x):
                out.append({"type": "list_dis", "drug": d, "question": LIST_DIS[rel].format(x=name[x]) + LIST,
                            "program": prog_list(name[x], rel, "backward")})
            for g in sorted(adj["targets"].get(d, ())):
                if not ok(x, g) or g not in adj["assoc"].get(x, ()):
                    continue
                if rel == "indication":
                    out.append({"type": "two_drugs", "drug": d, "question": TWO_DRUGS.format(x=name[x], g=name[g]) + LIST,
                                "program": prog_and(name[x], ("indication", "backward"), name[g], ("target", "backward"))})
                if ok(d):
                    out.append({"type": "two_genes", "drug": d, "question": TWO_GENES.format(d=dn, x=name[x]) + LIST,
                                "program": prog_and(dn, ("target", "forward"), name[x], ("associated with", "forward"))})
    seen, uniq_q = set(), []
    for q in out:
        if q["question"] not in seen:
            seen.add(q["question"])
            uniq_q.append(q)
    return uniq_q


def gold(q: dict, answers: list[str] | None):
    """Gold answer of ``q`` from the KG's execution result (None if the question is not usable)."""
    if answers is None:
        return None
    if q["type"] == "rel":
        return answers[0] if len(answers) == 1 else ("none" if not answers else None)
    if q["type"] == "yesno":
        return "yes" if q["asked"] in answers else "no"
    return sorted(set(answers))
