"""Exp 1 Mode B, condition C2x ("extract then compare") on the PrimeKG sandbox.

Same evidence as C2 (the drug's literature-stated passages plus distractors from its page). The model only
extracts the drug–disease relations the passages state (prompt ``challenger_extract``: the three relation
names with their schema definitions, nothing about any disease); code then compares each extracted item
with the working KG:

  disease not resolvable to a KG disease (KG name or alias)   -> dropped (counted as "unresolved")
  (relation, disease) already in the working KG              -> no gap
  the KG links the pair with another relation                -> "conflict" gap
  otherwise                                                   -> "missing" gap

Output rows have the mode_b.jsonl format (condition "C2x"), so score_mode_b.py scores both the same way.

Usage:  python -m experiments.primekg.extract_compare --config configs/primekg2.yaml
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from experiments.common import parse_args, setup
from experiments.exp1.run import builder, main_rate, mode_b_entities, out, seeds
from experiments.primekg.aliases import DiseaseResolver
from kgcoevo.context import Context
from kgcoevo.llm.parsing import extract_json
from kgcoevo.llm.prompts import messages
from kgcoevo.runner import run_jsonl

RELS = ("indication", "contraindication", "off-label use")


def norm_rel(r: str) -> str | None:
    r = str(r or "").strip().lower().replace("_", " ").replace("offlabel", "off-label")
    if r.startswith("off"):
        return "off-label use"
    return r if r in RELS else None


def compare(gw, resolver: DiseaseResolver, eid: str, items: list) -> tuple[list[dict], int]:
    have = {}
    for f in gw.facts_of(eid, ("rel",)):
        have.setdefault(f.value, set()).add(f.key)
    gaps, unresolved, seen = [], 0, set()
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        rel, name = norm_rel(it.get("relation")), str(it.get("disease", "") or "").strip()
        ids = resolver(name) if name else set()
        if rel is None or not ids:
            unresolved += 1
            continue
        if any(rel in have.get(x, ()) for x in ids):
            continue
        x = sorted(ids)[0]
        if (rel, x) in seen:
            continue
        seen.add((rel, x))
        other = sorted(set().union(*[have.get(y, set()) for y in ids]) - {rel})
        gaps.append({"key": rel, "kg_value": ", ".join(other), "claimed_value": gw.name(x),
                     "label": "conflict" if other else "missing", "evidence_id": str(it.get("evidence_id", "") or ""),
                     "quote": str(it.get("quote", "") or ""), "extracted_name": name})
    return gaps, unresolved


async def run(ctx: Context) -> None:
    al = json.loads((Path(ctx.cfg["paths"]["kqapro_dir"]) / "aliases.json").read_text())["aliases"]
    resolver = DiseaseResolver({e: v for e, v in al.items() if e in ctx.gs.entities}, {e: ctx.gs.name(e) for e in al if e in ctx.gs.entities})
    llm = ctx.llm("challenger")
    for seed in seeds(ctx):
        evb, gw = builder(ctx, seed), ctx.gw(main_rate(ctx), seed)
        items = [{"seed": seed, "eid": e} for e in mode_b_entities(ctx)]

        async def work(it: dict, evb=evb, gw=gw) -> dict:
            ev = evb.entity(it["eid"], "C2")
            raw = await llm.chat(messages("challenger_extract", entity=gw.name(it["eid"]), evidence=ev["text"]), seed=it["seed"])
            js = extract_json(raw) or {}
            rels = js.get("relations", [])
            gaps, unres = compare(gw, resolver, it["eid"], rels)
            return {"entity": it["eid"], "condition": "C2x", "llm_seed": it["seed"], "gaps": gaps, "parse_ok": bool(js),
                    "raw": raw, "shown_pids": ev["shown_pids"], "gold_pids": ev["gold_pids"], "j": 0, "seed": it["seed"],
                    "n_extracted": len(rels) if isinstance(rels, list) else 0, "n_unresolved": unres}

        await run_jsonl(items, work, out(ctx, "mode_b_extract"), key=lambda it: f"C2x|{it['seed']}|{it['eid']}|0",
                        concurrency=llm.cfg.concurrency, desc=f"extract seed{seed}")


def main(llms: dict | None = None, argv_args=None) -> None:
    args = argv_args or parse_args(__doc__, ["all"])
    asyncio.run(run(setup(args, "primekg.extract_compare", llms)))


if __name__ == "__main__":
    main()
