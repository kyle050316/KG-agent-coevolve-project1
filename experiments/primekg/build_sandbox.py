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

Usage:  python -m experiments.primekg.build_sandbox --src ~/Downloads/crc_primekg_exp3 --kb data/primekg
          --work runs/primekg --n-a 150 --n-b 400
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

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
    passages = []
    for d in drugs:
        for k, p in enumerate(pm for pm in pmids[d] if pm in abstracts):
            title, text = abstracts[p]
            for j, t in enumerate(chunks(f"{title} {text}".strip())):
                passages.append({"pid": f"{d}:{k}:{j}", "qid": d, "title": title, "text": t, "anchors": []})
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
    for d in region_a + region_b:
        sents = [(p["pid"], s) for p in by_drug[d] for s in sentences(p["text"])]
        for fct in store.facts_of(d, ("attr", "rel")):
            name = store.name(fct.value).lower()
            pat = re.compile(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])")
            cue = re.compile(CUES.get(fct.key, CUES["indication"]))
            hit = [(pid, s) for pid, s in sents if pat.search(s.lower()) and cue.search(s.lower())]
            rec = {"fid": fct.fid, "cid": store.cid(fct.fid), "kind": fct.kind, "subject": fct.subject, "key": fct.key,
                   "value": fct.vstr, "parent": fct.parent, "text": store.fact_text(fct),
                   "supported": bool(hit), "method": "name+cue" if hit else "none",
                   "passage_ids": sorted({pid for pid, _ in hit})[:5], "sentence": hit[0][1] if hit else "",
                   "needs_verification": False}
            recs.append(rec)
            sup[(fct.key, rec["supported"])] += 1
    with open(data / "support.jsonl", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    summ = {"facts": len(recs), "supported": sum(r["supported"] for r in recs),
            "by_key": {f"{k}/{'S' if s else 'notS'}": v for (k, s), v in sorted(sup.items())}}
    (data / "support_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print("[sandbox] passages", len(passages), "| region A", len(region_a), "B", len(region_b), "| S", summ)

    # --- template questions (Find, Find, QueryRelation) -------------------------------------------------
    uniq = {n for n, c in Counter(e["name"] for e in ents.values()).items() if c == 1}
    bset, train, val = set(region_b), [], []
    for d, rel, x in edges:
        if dname[d] not in uniq or xname[x] not in uniq:
            continue
        q = rng.choice(TEMPLATES).format(d=dname[d], x=xname[x])
        prog = [{"function": "Find", "dependencies": [], "inputs": [dname[d]]},
                {"function": "Find", "dependencies": [], "inputs": [xname[x]]},
                {"function": "QueryRelation", "dependencies": [0, 1], "inputs": []}]
        (val if d in bset else train).append({"question": q, "program": prog, "answer": rel})
    (kb_dir / "train.json").write_text(json.dumps(train), encoding="utf-8")
    (kb_dir / "val.json").write_text(json.dumps(val), encoding="utf-8")
    print(f"[sandbox] questions: train {len(train)}, val (region B) {len(val)}")


if __name__ == "__main__":
    main()
