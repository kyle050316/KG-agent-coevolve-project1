"""Build a PrimeKG drug–disease sandbox in the KQA Pro format, so Exp 1 (Mode B) and Exp 2 run unchanged.

Inputs (from the PrimeKG CRC project): ``work/drug_disease.csv`` (PrimeKG indication, contraindication and
off-label edges with names), ``work/prompts_read.jsonl`` (PubMed ids per drug), ``work/abstracts/abstracts.jsonl``
(PubMed abstracts), ``work/drug_pmids.csv`` (PubMed hits per drug, for popularity strata).

Outputs
  <kb_dir>/kb.json, train.json, val.json    KG in the KoPL format and template questions with programs
  <work>/data/region.json, passages.jsonl, support.jsonl, support_summary.json

* Entities: drugs (DrugBank ids) with at least one indication and 3 abstracts, and their diseases (Mondo ids).
  Relations drug -> disease: indication, contraindication, off-label use (both directions stored).
* Passages: each drug's abstracts, cut into passages of at most 100 words (the drug's "page").
* S (document-supported facts): an edge is supported when one sentence of the drug's abstracts names the
  disease and contains a cue word for the relation (treatment words; risk words for contraindications).
* Regions: A (Exp 1, Mode B) and B (Exp 2), disjoint, stratified by PubMed hits (head / torso / tail).
* Questions: "How is <drug> related to <disease>?" = Find, Find, QueryRelation (answer: the relation), for
  edges whose two names are unique; questions about region-B drugs go to val.json, the rest to train.json.

v2 (``--v2``, rerun of 2026-12-02):
* aliases.json: disease aliases (KG name, Mondo name and EXACT synonyms, MeSH terms; see aliases.py);
* S: a sentence names the disease by any alias and has a cue word, or PubTator3 marks a "treat" relation
  between the drug and the disease (MeSH ids) in one of the drug's own abstracts (indication, off-label use);
* genes.json: gene nodes for the Solver evaluation only (PrimeKG drug_protein "target", disease_protein
  "associated with", restricted to genes that some drug targets); Exp 1 and Exp 2 use the drug-disease KG;
* questions: the relation template ends with the answer options; train.json also gets the new question
  types (questions.py) about drugs outside regions A and B, as few-shot examples for the Solver.

Usage:  python -m experiments.primekg.build_sandbox --src ~/Downloads/crc_primekg_exp3 --kb data/primekg
          --work runs/primekg --n-a 150 --n-b 400 [--v2]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from experiments.primekg.questions import OPTS, candidates

RELS = ("indication", "contraindication", "off-label use")
CUES = {
    "indication": r"treat|therap|efficac|effective|indicat|manag|patients with|trial|improv|remission|response",
    "off-label use": r"treat|therap|efficac|effective|manag|patients with|trial|improv|off-label",
    "contraindication": r"contraindicat|avoid|risk|caution|adverse|worsen|exacerbat|induced|precipitat",
}
TEMPLATES = ["How is {d} related to {x}?", "What is the relationship between {d} and {x}?",
             "{d} has what connection to {x}?"]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def chunks(text: str, max_words: int = 100) -> list[str]:
    out, cur = [], []
    for s in sentences(text):
        w = s.split()
        if cur and len(cur) + len(w) > max_words:
            out.append(" ".join(cur))
            cur = []
        cur += w
    if cur:
        out.append(" ".join(cur))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--kb", default="data/primekg")
    ap.add_argument("--work", default="runs/primekg")
    ap.add_argument("--n-a", type=int, default=150)
    ap.add_argument("--n-b", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--v2", action="store_true")
    a = ap.parse_args()
    src, kb_dir, data = Path(a.src).expanduser(), Path(a.kb), Path(a.work) / "data"
    kb_dir.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)

    # --- edges and literature --------------------------------------------------------------------
    edges, dname, xname = [], {}, {}
    with open(src / "work/drug_disease.csv") as f:
        for r in csv.DictReader(f):
            if r["relation"] not in RELS:
                continue
            d, x = r["x_id"], "MONDO_" + r["y_id"]
            dname[d], xname[x] = r["x_name"], r["y_name"]
            edges.append((d, r["relation"], x))
    edges = sorted(set(edges))
    pmids = defaultdict(list)
    with open(src / "work/prompts_read.jsonl") as f:
        for line in f:
            r = json.loads(line)
            for p in r["pmids"]:
                if p not in pmids[r["drug"]]:
                    pmids[r["drug"]].append(p)
    abstracts = {}
    with open(src / "work/abstracts/abstracts.jsonl") as f:
        for line in f:
            r = json.loads(line)
            abstracts[r["pmid"]] = (r.get("title") or "", r.get("abstract") or "")
    hits = {}
    with open(src / "work/drug_pmids.csv") as f:
        for r in csv.DictReader(f):
            hits[r["drug"]] = int(r["n_pmid"])

    has_ind = {d for d, rel, _ in edges if rel == "indication"}
    drugs = sorted(d for d in has_ind if sum(p in abstracts for p in pmids.get(d, [])) >= 3)
    keep = set(drugs)
    edges = [e for e in edges if e[0] in keep]
    diseases = sorted({x for _, _, x in edges})
    print(f"[sandbox] drugs {len(drugs)}, diseases {len(diseases)}, edges {len(edges)}", Counter(r for _, r, _ in edges))

    # --- KB in the KoPL format (both directions stored) --------------------------------------------
    ents = {d: {"name": dname[d], "instanceOf": ["C_drug"], "attributes": [], "relations": []} for d in drugs}
    ents.update({x: {"name": xname[x], "instanceOf": ["C_disease"], "attributes": [], "relations": []} for x in diseases})
    for d, rel, x in edges:
        ents[d]["relations"].append({"predicate": rel, "object": x, "direction": "forward", "qualifiers": {}})
        ents[x]["relations"].append({"predicate": rel, "object": d, "direction": "backward", "qualifiers": {}})
    kb = {"concepts": {"C_drug": {"name": "drug", "instanceOf": []}, "C_disease": {"name": "disease", "instanceOf": []}},
          "entities": ents}
    (kb_dir / "kb.json").write_text(json.dumps(kb), encoding="utf-8")

    # --- passages: each drug's abstracts ---------------------------------------------------------------
    passages, pmid_pids = [], defaultdict(dict)
    for d in drugs:
        for k, p in enumerate(pm for pm in pmids[d] if pm in abstracts):
            title, text = abstracts[p]
            for j, t in enumerate(chunks(f"{title} {text}".strip())):
                passages.append({"pid": f"{d}:{k}:{j}", "qid": d, "title": title, "text": t, "anchors": []})
                pmid_pids[d].setdefault(str(p), []).append(f"{d}:{k}:{j}")
    with open(data / "passages.jsonl", "w", encoding="utf-8") as f:
        for p in passages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    by_drug = defaultdict(list)
    for p in passages:
        by_drug[p["qid"]].append(p)

    # --- regions (disjoint, stratified by PubMed hits) ------------------------------------------------
    vals = sorted(hits.get(d, 0) for d in drugs)
    lo, hi = vals[len(vals) // 3], vals[2 * len(vals) // 3]
    stratum = {d: "tail" if hits.get(d, 0) <= lo else "head" if hits.get(d, 0) > hi else "torso" for d in drugs}

    def pick(cands: list[str], n: int) -> list[str]:
        by = defaultdict(list)
        for d in cands:
            by[stratum[d]].append(d)
        for v in by.values():
            rng.shuffle(v)
        out = []
        while len(out) < n and any(by.values()):
            for s in ("head", "torso", "tail"):
                if by[s] and len(out) < n:
                    out.append(by[s].pop())
        return out

    region_a = pick(drugs, a.n_a)
    region_b = pick([d for d in drugs if d not in set(region_a)], a.n_b)
    region = {"concept": "drug", "A": sorted(region_a), "B": sorted(region_b), "B_core": sorted(region_b),
              "b_candidates": len(drugs) - len(region_a), "pool_size": len(drugs),
              "stratum": {d: stratum[d] for d in region_a + region_b},
              "page_words": {d: sum(len(p["text"].split()) for p in by_drug[d]) for d in region_a + region_b},
              "question_coverage": {}}
    (data / "region.json").write_text(json.dumps(region), encoding="utf-8")

    # --- S: support records for every fact of the region drugs ------------------------------------------
    import sys
    sys.path.insert(0, "src")
    from kgcoevo.kb.store import KBStore, normalize_kb
    store = KBStore(normalize_kb(json.loads((kb_dir / "kb.json").read_text())), normalized=True)
    recs, sup = [], Counter()
    alias, pt_sup = {}, defaultdict(set)
    if a.v2:
        from experiments.primekg.aliases import build_aliases, load_mondo
        _, mondo_names = load_mondo(src / "raw/mapping/mondo.obo")
        al = build_aliases({x: xname[x] for x in diseases}, src, mondo_names)
        (kb_dir / "aliases.json").write_text(json.dumps(al), encoding="utf-8")
        alias = al["aliases"]
        print("[sandbox] aliases per disease (mean)", round(sum(map(len, alias.values())) / max(1, len(alias)), 2))
        pt_sup = pubtator_support(src, region_a + region_b, pmid_pids, al["mesh"], store)
    for d in region_a + region_b:
        sents = [(p["pid"], s) for p in by_drug[d] for s in sentences(p["text"])]
        for fct in store.facts_of(d, ("attr", "rel")):
            names = alias.get(fct.value) or [store.name(fct.value).lower()]
            pat = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
                             + r")(?![a-z0-9])")
            cue = re.compile(CUES.get(fct.key, CUES["indication"]))
            hit = [(pid, s) for pid, s in sents if pat.search(s.lower()) and cue.search(s.lower())]
            pt = sorted(pt_sup.get((d, fct.key, fct.value), ()))
            method = "+".join(m for m, ok in (("alias+cue" if a.v2 else "name+cue", hit), ("pubtator", pt)) if ok) or "none"
            pids = sorted({pid for pid, _ in hit}) + [p for p in pt if p not in {pid for pid, _ in hit}]
            rec = {"fid": fct.fid, "cid": store.cid(fct.fid), "kind": fct.kind, "subject": fct.subject, "key": fct.key,
                   "value": fct.vstr, "parent": fct.parent, "text": store.fact_text(fct),
                   "supported": bool(hit or pt), "method": method,
                   "passage_ids": pids[:5], "sentence": hit[0][1] if hit else "",
                   "needs_verification": False}
            recs.append(rec)
            sup[(fct.key, rec["supported"])] += 1
            sup[("method", method)] += 1
    with open(data / "support.jsonl", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summ = {"facts": len(recs), "supported": sum(r["supported"] for r in recs),
            "by_key": {f"{k}/{'S' if s else 'notS'}": v for (k, s), v in sorted(sup.items()) if k != "method"},
            "by_method": {m: v for (k, m), v in sorted(sup.items()) if k == "method"}}
    (data / "support_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print("[sandbox] passages", len(passages), "| region A", len(region_a), "B", len(region_b), "| S", summ)

    # --- template questions (Find, Find, QueryRelation) -------------------------------------------------
    uniq = {n for n, c in Counter(e["name"] for e in ents.values()).items() if c == 1}
    bset, train, val = set(region_b), [], []
    for d, rel, x in edges:
        if dname[d] not in uniq or xname[x] not in uniq:
            continue
        q = rng.choice(TEMPLATES).format(d=dname[d], x=xname[x]) + (OPTS if a.v2 else "")
        prog = [{"function": "Find", "dependencies": [], "inputs": [dname[d]]},
                {"function": "Find", "dependencies": [], "inputs": [xname[x]]},
                {"function": "QueryRelation", "dependencies": [0, 1], "inputs": []}]
        (val if d in bset else train).append({"question": q, "program": prog, "answer": rel})
    if a.v2:
        genes = gene_layer(src, set(drugs), set(diseases))
        (kb_dir / "genes.json").write_text(json.dumps(genes), encoding="utf-8")
        others = [d for d in drugs if d not in set(region_a) | bset]
        adj = adjacency(kb, genes)
        cands = candidates(others, adj, rng)
        by_t = defaultdict(list)
        for q in cands:
            if q["type"] != "rel":
                by_t[q["type"]].append(q)
        for t, qs in by_t.items():
            for q in rng.sample(qs, min(300, len(qs))):
                train.append({"question": q["question"], "program": q["program"], "answer": "", "type": t})
    (kb_dir / "train.json").write_text(json.dumps(train), encoding="utf-8")
    (kb_dir / "val.json").write_text(json.dumps(val), encoding="utf-8")
    print(f"[sandbox] questions: train {len(train)}, val (region B) {len(val)}")


def pubtator_support(src: Path, drugs: list[str], pmid_pids: dict, mesh: dict, store) -> dict:
    """(drug, relation, disease) -> passage ids, for PubTator3 "treat" relations in the drug's own abstracts.
    A MeSH id that maps to two diseases of the same drug is skipped (ambiguous)."""
    dmap = json.loads((src / "work/drug_map.json").read_text())
    want = {}
    for d in drugs:
        for p in pmid_pids.get(d, {}):
            want.setdefault(p, set()).add(d)
    found = defaultdict(set)  # (drug, disease MeSH) -> pmids
    with gzip.open(src / "raw/pubtator3/relation2pubtator3.gz", "rt") as f:
        for line in f:
            p = line.split("\t", 1)[0]
            if p not in want:
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4 or parts[1] != "treat":
                continue
            a_, b_ = parts[2], parts[3]
            if a_.startswith("Disease|"):
                a_, b_ = b_, a_
            if not (a_.startswith("Chemical|MESH:") and b_.startswith("Disease|MESH:")):
                continue
            chem, dis = a_.split(":", 1)[1], b_.split(":", 1)[1]
            for d in want[p]:
                if chem in dmap.get(d, {}).get("mesh", []):
                    found[(d, dis)].add(p)
    out = defaultdict(set)
    for d in drugs:
        by_ui = defaultdict(set)
        for fct in store.facts_of(d, ("rel",)):
            if fct.key in ("indication", "off-label use"):
                for ui in mesh.get(fct.value, []):
                    by_ui[ui].add(fct.value)
        for ui, xs in by_ui.items():
            if len(xs) != 1 or (d, ui) not in found:
                continue
            x = next(iter(xs))
            for fct in store.facts_of(d, ("rel",)):
                if fct.value == x and fct.key in ("indication", "off-label use"):
                    for p in sorted(found[(d, ui)]):
                        out[(d, fct.key, x)].update(pmid_pids[d][p][:3])
    print("[sandbox] PubTator treat-supported facts", len(out))
    return out


def gene_layer(src: Path, drugs: set[str], diseases: set[str]) -> dict:
    """Gene nodes and edges from PrimeKG kg.csv: drug -target-> gene, disease -associated with-> gene, only
    for genes that some sandbox drug targets. Raw KoPL format (merged into a KB by the Solver evaluation)."""
    tgt, assoc, gname = set(), set(), {}
    with open(src / "raw/primekg/kg.csv", newline="") as f:
        for r in csv.DictReader(f):
            rel = r["relation"]
            if rel not in ("drug_protein", "disease_protein"):
                continue
            x, y = (r["x_type"], r["x_id"], r["x_name"]), (r["y_type"], r["y_id"], r["y_name"])
            if x[0] == "gene/protein":
                x, y = y, x
            gid = "GENE_" + y[1]
            if rel == "drug_protein" and r["display_relation"] == "target" and x[1] in drugs:
                tgt.add((x[1], gid))
                gname[gid] = y[2]
            elif rel == "disease_protein" and "MONDO_" + x[1] in diseases:
                assoc.add(("MONDO_" + x[1], gid))
                gname.setdefault(gid, y[2])
    targeted = {g for _, g in tgt}
    assoc = {(x, g) for x, g in assoc if g in targeted}
    ents = {g: {"name": gname[g], "instanceOf": ["C_gene"], "attributes": [], "relations": []} for g in sorted(targeted)}
    rels = [[d, "target", g] for d, g in sorted(tgt)] + [[x, "associated with", g] for x, g in sorted(assoc)]
    print(f"[sandbox] genes {len(ents)}, target edges {len(tgt)}, disease-gene edges {len(assoc)}")
    return {"concepts": {"C_gene": {"name": "gene", "instanceOf": []}}, "entities": ents, "relations": rels}


def merge_genes(kb: dict, genes: dict) -> dict:
    """KB dict (raw or normalized) + gene layer, both directions stored. Returns a new dict."""
    import copy
    kb = copy.deepcopy(kb)
    kb["concepts"].update(copy.deepcopy(genes["concepts"]))
    kb["entities"].update(copy.deepcopy(genes["entities"]))
    for s_, rel, o in genes["relations"]:
        kb["entities"][s_]["relations"].append({"predicate": rel, "object": o, "direction": "forward", "qualifiers": {}})
        kb["entities"][o]["relations"].append({"predicate": rel, "object": s_, "direction": "backward", "qualifiers": {}})
    return kb


def adjacency(kb: dict, genes: dict) -> dict:
    """Plain adjacency of a KB dict (raw or normalized) + gene layer, for question generation."""
    name = {e: v["name"] for e, v in kb["entities"].items()} | {g: v["name"] for g, v in genes["entities"].items()}
    rel_out, rel_in = defaultdict(set), defaultdict(set)
    for e, v in kb["entities"].items():
        for r in v["relations"]:
            if r["direction"] == "forward" and (r.get("predicate") or r.get("relation")) in RELS:
                rel = r.get("predicate") or r.get("relation")
                rel_out[e].add((rel, r["object"]))
                rel_in[(r["object"], rel)].add(e)
    targets, assoc = defaultdict(set), defaultdict(set)
    for s_, rel, o in genes["relations"]:
        (targets if rel == "target" else assoc)[s_].add(o)
    uniq = {n for n, c in Counter(name.values()).items() if c == 1}
    return {"name": name, "rel_out": rel_out, "rel_in": rel_in, "targets": targets, "assoc": assoc, "uniq": uniq}

if __name__ == "__main__":
    main()
