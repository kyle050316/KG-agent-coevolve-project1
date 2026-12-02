"""Solver on harder question types (questions.py) about region-A drugs, on the true KG (G*) and on Exp 1's
working KG (Gw, 40% of region A's literature-stated facts deleted or rewired).

Both KGs get the gene layer (genes.json) for the two-hop questions. Gold answers come from executing each
question's program on each KG. Per type, up to half of the sampled questions are "affected" (the gold answer
differs between G* and Gw). The Solver's few-shot pool is train.json without questions that name a region-A
drug, so no example is about the same drug.

Scores: exact match for rel and yesno, set F1 for lists (exact = F1 of 1). On Gw, affected questions are
split by whether the answer follows Gw, follows G* (the Solver's memory or a lucky guess) or neither.

Usage:  python -m experiments.primekg.solver_eval --config configs/primekg2.yaml [--stages run report]
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from collections import Counter, defaultdict

from experiments.common import parse_args, selected, setup
from experiments.primekg.build_sandbox import adjacency, merge_genes
from experiments.primekg.questions import TYPES, candidates, gold
from kgcoevo.agents.solver import FewShotPool, Solver
from kgcoevo.context import Context
from kgcoevo.kb.executor import Executor
from kgcoevo.kb.store import KBStore, normalize_kb
from kgcoevo.runner import read_jsonl, run_jsonl

STAGES = ["run", "report"]


def norm(s: str) -> str:
    s = re.sub(r"\s+", " ", str(s).strip().lower())
    return s.strip(" .;:,'\"*")


def split_list(ans: str, n_gold: int) -> set[str]:
    parts = [p for p in re.split(r";|\n", str(ans)) if norm(p)]
    if len(parts) == 1 and n_gold > 1 and ", " in parts[0]:
        parts = parts[0].split(", ")
    return {norm(p) for p in parts if norm(p) not in ("none", "unknown", "")}


def score(q: dict, ans: str, g) -> float:
    if g is None:
        return 0.0
    if q["type"] in ("rel", "yesno"):
        a = norm(ans)
        a = "off-label use" if a.startswith("off-label") or a.startswith("off label") else a
        a = re.sub(r"^(yes|no)\b.*", r"\1", a)
        return float(a == g)
    pred, gs = split_list(ans, len(g)), {norm(x) for x in g}
    if not pred and not gs:
        return 1.0
    tp = len(pred & gs)
    return 0.0 if tp == 0 else 2 * tp / (len(pred) + len(gs))


def kgs(ctx: Context):
    from pathlib import Path
    kdir = Path(ctx.cfg["paths"]["kqapro_dir"])
    genes = json.loads((kdir / "genes.json").read_text())
    raw_s = json.loads((kdir / "kb.json").read_text())
    rate, seed = ctx.cfg["defects"]["rate"], ctx.cfg["defects"]["seeds"][0]
    raw_w = json.loads((ctx.gw_dir(rate, seed) / "kb.json").read_text())
    st_s = KBStore(normalize_kb(merge_genes(raw_s, genes)), normalized=True)
    st_w = KBStore(normalize_kb(merge_genes(raw_w, genes)), normalized=True)
    return raw_s, genes, st_s, Executor.from_store(st_s), Executor.from_store(st_w)


def sample_questions(ctx: Context, raw_s, genes, ex_s, ex_w) -> list[dict]:
    conf = ctx.cfg["exp1"]["solver_eval"]
    rng = random.Random(conf.get("seed", 0))
    cands = candidates(sorted(ctx.region["A"]), adjacency(raw_s, genes), rng)
    by = defaultdict(lambda: {"aff": [], "un": []})
    for q in cands:
        rs, rw = ex_s.run(q["program"]), ex_w.run(q["program"])
        gs_, gw_ = gold(q, rs.answers if rs.ok else None), gold(q, rw.answers if rw.ok else None)
        if gs_ is None or gw_ is None:
            continue
        if q["type"] in ("list_drug", "list_dis") and not 2 <= len(gs_) <= 8:
            continue
        if q["type"] in ("two_drugs", "two_genes") and not 1 <= len(gs_) <= 5:
            continue
        by[q["type"]]["aff" if gs_ != gw_ else "un"].append({**q, "gold_s": gs_, "gold_w": gw_, "affected": gs_ != gw_})
    out = []
    n = conf["n_per_type"]
    for t in TYPES:
        aff, un = by[t]["aff"], by[t]["un"]
        rng.shuffle(aff)
        rng.shuffle(un)
        k = min(len(aff), n // 2)
        out += aff[:k] + un[: n - k]
        print(f"[solver_eval] {t}: candidates affected {len(aff)} unaffected {len(un)}, sampled {k} + {min(len(un), n - k)}")
    for i, q in enumerate(out):
        q["qid"] = f"q{i}"
    return out


async def stage_run(ctx: Context) -> None:
    raw_s, genes, st_s, ex_s, ex_w = kgs(ctx)
    qs = sample_questions(ctx, raw_s, genes, ex_s, ex_w)
    (ctx.work / "exp1").mkdir(parents=True, exist_ok=True)
    with open(ctx.work / "exp1" / "solver_eval_questions.jsonl", "w", encoding="utf-8") as f:
        for q in qs:
            f.write(json.dumps(q, ensure_ascii=False) + "\n")
    a_names = {ctx.gs.name(d).lower() for d in ctx.region["A"]}
    train = [q for q in ctx.questions("train") if not any(n in q["question"].lower() for n in a_names)]
    random.Random(0).shuffle(train)
    conf = ctx.cfg["exp1"]["solver"]
    solver = Solver(ctx.llm("solver"), st_s, FewShotPool(train[: conf["fewshot_pool"]]), max_attempts=conf["max_attempts"])
    items = [{"q": q, "kg": kg} for q in qs for kg in ("gs", "gw")]

    async def work(it: dict) -> dict:
        q = it["q"]
        r = await solver.solve(q["question"], ex_s if it["kg"] == "gs" else ex_w, seed=0)
        return {"qid": q["qid"], "kg": it["kg"], "type": q["type"], "affected": q["affected"], "answer": r["answer"],
                "source": r["source"], "program": r["program"], "exec": r["exec"], "n_attempts": len(r["attempts"])}

    llm = ctx.llm("solver")
    await run_jsonl(items, work, ctx.work / "exp1" / "solver_eval.jsonl", key=lambda it: f"{it['q']['qid']}|{it['kg']}",
                    concurrency=llm.cfg.concurrency, desc="solver_eval")


def stage_report(ctx: Context) -> str:
    qs = {q["qid"]: q for q in read_jsonl(ctx.work / "exp1" / "solver_eval_questions.jsonl")}
    rows = [r for r in read_jsonl(ctx.work / "exp1" / "solver_eval.jsonl") if "error" not in r]
    acc = defaultdict(list)
    follow = defaultdict(Counter)
    src = defaultdict(Counter)
    for r in rows:
        q = qs[r["qid"]]
        g = q["gold_s"] if r["kg"] == "gs" else q["gold_w"]
        acc[(r["type"], r["kg"], q["affected"])].append(score(q, r["answer"], g))
        src[(r["type"], r["kg"])][r["source"] or "?"] += 1
        if r["kg"] == "gw" and q["affected"]:
            fw, fs = score(q, r["answer"], q["gold_w"]), score(q, r["answer"], q["gold_s"])
            follow[r["type"]]["Gw" if fw == 1 and fw > fs else "G*" if fs == 1 and fs > fw else "neither"] += 1

    def m(xs: list[float]) -> str:
        return f"{100 * sum(xs) / len(xs):.0f}% ({len(xs)})" if xs else "-"

    lines = ["| type | G*: all | Gw: unaffected | Gw: affected (vs Gw answer) | affected on Gw: follows Gw / G* / neither | source on Gw (kg / memory / other) |",
             "|---|---|---|---|---|---|"]
    for t in TYPES:
        all_s = acc[(t, "gs", True)] + acc[(t, "gs", False)]
        f = follow[t]
        sw = src[(t, "gw")]
        other = sum(sw.values()) - sw["kg"] - sw["memory"]
        lines.append(f"| {t} | {m(all_s)} | {m(acc[(t, 'gw', False)])} | {m(acc[(t, 'gw', True)])} | "
                     f"{f['Gw']} / {f['G*']} / {f['neither']} | {sw['kg']} / {sw['memory']} / {other} |")
    text = ("Scores: exact match (rel, yesno) or mean set F1 (lists); in brackets the number of questions.\n\n"
            + "\n".join(lines))
    (ctx.work / "results").mkdir(parents=True, exist_ok=True)
    (ctx.work / "results" / "solver_eval.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return text


def main(llms: dict | None = None, argv_args=None) -> None:
    args = argv_args or parse_args(__doc__, STAGES)
    ctx = setup(args, "primekg.solver_eval", llms)
    if selected(args, "run", STAGES):
        asyncio.run(stage_run(ctx))
    if selected(args, "report", STAGES):
        stage_report(ctx)


if __name__ == "__main__":
    main()
