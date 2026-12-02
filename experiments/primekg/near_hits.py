"""Mode B re-scoring with the Mondo hierarchy: a claim that names an ancestor or a descendant (within
``--depth`` is_a steps) of the injected defect's true disease counts as a near hit. Exact scoring misses these
because Mondo names differ in granularity ("Gaucher disease type 3" vs "Gaucher disease").

Usage:  python -m experiments.primekg.near_hits --config configs/primekg.yaml
          --mondo ~/Downloads/crc_primekg_exp3/raw/mapping/mondo.obo --mode-b runs/colab/primekg/mode_b.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from kgcoevo.config import load_config
from kgcoevo.context import Context
from kgcoevo.eval.discovery import KeyResolver, score_report


def load_mondo(path: Path):
    parents, names = defaultdict(set), defaultdict(set)
    cur = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line == "[Term]":
            cur = None
        elif line.startswith("id: "):
            cur = line[4:] if line.startswith("id: MONDO:") else None
        elif cur and line.startswith("name: "):
            names[line[6:].strip().lower()].add(cur)
        elif cur and line.startswith("synonym: ") and "EXACT" in line:
            m = re.match(r'synonym: "(.*?)"', line)
            if m:
                names[m.group(1).strip().lower()].add(cur)
        elif cur and line.startswith("is_a: MONDO:"):
            parents[cur].add(line.split()[1])
    return parents, names


def mondo_ids(eid: str) -> set[str]:
    """Sandbox disease id (MONDO_5044 or a grouped MONDO_1200_1134) -> Mondo CURIEs."""
    return {f"MONDO:{int(x):07d}" for x in eid.replace("MONDO_", "").split("_") if x.isdigit()}


def near(a: set[str], b: set[str], parents, depth: int) -> bool:
    def up(ids: set[str]) -> set[str]:
        seen, front = set(ids), set(ids)
        for _ in range(depth):
            front = {p for i in front for p in parents.get(i, ())} - seen
            seen |= front
        return seen
    return bool(up(a) & b) or bool(up(b) & a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/primekg.yaml")
    ap.add_argument("--mondo", required=True)
    ap.add_argument("--mode-b", required=True)
    ap.add_argument("--depth", type=int, default=3)
    a = ap.parse_args()
    ctx = Context(load_config(a.config))
    parents, names = load_mondo(Path(a.mondo).expanduser())
    rate = ctx.cfg["defects"]["rate"]
    resolver = KeyResolver(ctx.gs)
    rows = []
    by_cond = defaultdict(list)
    for line in open(a.mode_b):
        r = json.loads(line)
        if "error" not in r:
            by_cond[r["condition"]].append(r)
    for cond in ("C1", "C1know", "C2", "C3"):
        n_claims = exact_hits = near_claims = 0
        found_exact, found_near, n_def = set(), set(), 0
        for r in by_cond.get(cond, []):
            ds = [d for d in ctx.defects(rate, r["seed"]) if d["subject"] == r["entity"]]
            n_def += len(ds)
            sc = score_report(ctx.gs, ctx.gw(rate, r["seed"]), resolver, r["entity"], r["gaps"], ds)
            found_exact |= {d["defect_id"] for d in sc["defects"] if d["detected"]}
            for cl, g in zip(sc["claims"], r["gaps"]):
                n_claims += 1
                if cl["category"] == "hit":
                    exact_hits += 1
                    continue
                key = resolver(str(g.get("key", "")))
                claimed = names.get(str(g.get("claimed_value", "")).strip().lower(), set())
                for d in ds:
                    if key == d["key"] and claimed and near(claimed, mondo_ids(d["before"]), parents, a.depth):
                        near_claims += 1
                        found_near.add(d["defect_id"])
                        break
        rec_e, rec_n = len(found_exact), len(found_exact | found_near)
        rows.append([cond, n_claims, f"{exact_hits}/{n_claims}", f"{exact_hits + near_claims}/{n_claims}",
                     f"{rec_e}/{n_def} ({100 * rec_e / max(1, n_def):.0f}%)", f"{rec_n}/{n_def} ({100 * rec_n / max(1, n_def):.0f}%)"])
    head = ["cond", "claims", "precision (exact)", "precision (exact + near)", "recall (exact)", "recall (exact + near)"]
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for row in rows:
        print("| " + " | ".join(str(x) for x in row) + " |")


if __name__ == "__main__":
    main()
