"""Mode B scoring on the PrimeKG sandbox by disease identity, not by exact name.

A claim (key, claimed disease) is resolved to KG diseases by KG name or unambiguous alias (aliases.json:
Mondo name and EXACT synonyms, MeSH terms). Columns:

  name       the original scorer (exact KG name, score_report)
  alias      the claimed disease resolves to the defect's true disease
  +near      or to a Mondo ancestor/descendant of it within 3 is_a steps
  unresolved claims whose disease matches no KG disease (they count as errors)

Precision = hits / claims; recall = detected defects / all defects of the audited drugs. The row
"<cond>, resolvable only" drops unresolved claims, the filter that C2x applies in code.

Usage:  python -m experiments.primekg.score_mode_b --config configs/primekg2.yaml --mondo .../mondo.obo
          [--files runs/primekg2/exp1/mode_b.jsonl runs/primekg2/exp1/mode_b_extract.jsonl] [--aliases ...]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from experiments.primekg.aliases import DiseaseResolver, load_mondo, mondo_ids, near
from kgcoevo.config import load_config
from kgcoevo.context import Context
from kgcoevo.eval.discovery import KeyResolver, score_report

ORDER = ("C1", "C1know", "C2", "C2x", "C3")


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / max(1, b):.0f}%)"


def score(ctx: Context, rows: list[dict], resolver: DiseaseResolver, parents, keyres: KeyResolver,
          resolvable_only: bool = False) -> dict:
    rate = ctx.cfg["defects"]["rate"]
    n = dict.fromkeys(("claims", "hit_name", "unresolved", "in_gw", "hit_alias", "hit_near"), 0)
    found = {"name": set(), "alias": set(), "near": set()}
    ops, n_def = {}, 0
    for r in rows:
        ds = [d for d in ctx.defects(rate, r["seed"]) if d["subject"] == r["entity"]]
        n_def += len(ds)
        ops.update({d["defect_id"]: d["op"] for d in ds})
        gw = ctx.gw(rate, r["seed"])
        gaps = [g for g in r["gaps"] if isinstance(g, dict)]
        if resolvable_only:
            gaps = [g for g in gaps if resolver(str(g.get("claimed_value", "") or ""))]
        sc = score_report(ctx.gs, gw, keyres, r["entity"], gaps, ds)
        found["name"] |= {d["defect_id"] for d in sc["defects"] if d["detected"]}
        have = {(f.key, f.value) for f in gw.facts_of(r["entity"], ("rel",))}
        for cl, g in zip(sc["claims"], gaps):
            n["claims"] += 1
            n["hit_name"] += cl["category"] == "hit"
            key = keyres(str(g.get("key", "")))
            ids = resolver(str(g.get("claimed_value", "") or ""))
            if not ids:
                n["unresolved"] += 1
            if any((key, x) in have for x in ids):
                n["in_gw"] += 1
            hit = next((d for d in ds if d["key"] == key and d["before"] in ids), None)
            if hit:
                n["hit_alias"] += 1
                found["alias"].add(hit["defect_id"])
                continue
            cur = set().union(*[mondo_ids(x) for x in ids]) if ids else set()
            hit = next((d for d in ds if d["key"] == key and cur and near(cur, mondo_ids(d["before"]), parents)), None)
            if hit:
                n["hit_near"] += 1
                found["near"].add(hit["defect_id"])
    found["alias"] |= found["name"]
    found["near"] |= found["alias"]
    by_op = {op: sum(1 for v in ops.values() if v == op) for op in ("delete", "corrupt")}
    rec_op = {op: sum(1 for d in found["alias"] if ops[d] == op) for op in by_op}
    return {"drugs": len(rows), "defects": n_def, **n, "found_name": len(found["name"]), "found_alias": len(found["alias"]),
            "found_near": len(found["near"]), "by_op": by_op, "found_alias_by_op": rec_op}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/primekg2.yaml")
    ap.add_argument("--mondo", required=True)
    ap.add_argument("--files", nargs="*")
    ap.add_argument("--aliases")
    ap.add_argument("--out")
    a = ap.parse_args()
    ctx = Context(load_config(a.config))
    files = a.files or [str(ctx.work / "exp1" / "mode_b.jsonl"), str(ctx.work / "exp1" / "mode_b_extract.jsonl")]
    al = json.loads(Path(a.aliases or Path(ctx.cfg["paths"]["kqapro_dir"]) / "aliases.json").read_text())["aliases"]
    resolver = DiseaseResolver({e: v for e, v in al.items() if e in ctx.gs.entities}, {e: ctx.gs.name(e) for e in al if e in ctx.gs.entities})
    parents, _ = load_mondo(Path(a.mondo).expanduser())
    keyres = KeyResolver(ctx.gs)
    by_cond = defaultdict(list)
    for fp in files:
        if not Path(fp).exists():
            continue
        for line in open(fp):
            r = json.loads(line)
            if "error" not in r and "gaps" in r:
                by_cond[r["condition"]].append(r)
    res, lines = {}, []
    head = ["condition", "drugs", "claims", "unresolved", "already in Gw", "precision name / alias / +near",
            "recall name / alias / +near", "recall deleted / rewired (alias)"]
    lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    conds = [c for c in ORDER if c in by_cond] + sorted(set(by_cond) - set(ORDER))
    for cond in conds:
        for only in ([False, True] if cond in ("C1know", "C2") else [False]):
            s = score(ctx, by_cond[cond], resolver, parents, keyres, only)
            name = cond + (", resolvable only" if only else "")
            res[name] = s
            c, d = s["claims"], s["defects"]
            prec = f"{100 * s['hit_name'] / max(1, c):.0f}% / {100 * s['hit_alias'] / max(1, c):.0f}% / " \
                   f"{100 * (s['hit_alias'] + s['hit_near']) / max(1, c):.0f}%"
            rec = f"{100 * s['found_name'] / max(1, d):.0f}% / {100 * s['found_alias'] / max(1, d):.0f}% / " \
                  f"{100 * s['found_near'] / max(1, d):.0f}%"
            rop = " / ".join(pct(s["found_alias_by_op"][o], s["by_op"][o]) for o in ("delete", "corrupt"))
            lines.append(f"| {name} | {s['drugs']} | {c} | {s['unresolved']} | {s['in_gw']} | {prec} | {rec} | {rop} |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n\n" + text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
