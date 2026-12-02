"""Exp 3 data preparation (CPU only). Needs the regions, passages and S of ``prepare2`` (region B = 1,000).

Stages
  split    region B -> loop people (lessons are learned there) and test people (transfer); a per-round
           schedule of loop people, each used once before any repeats
  defects  errors in the facts Wikipedia states about all region-B people (rate and seed from ``defects``);
           the KG with errors is written like Exp 1's (data/gw/<tag>/kb.json, defects.jsonl, self-check)
  keys     keys Wikipedia usually states (S statistics): the first fact of a Mode A chain uses one of them
  probe    fixed official KQA Pro questions about loop people: some pass through an error, some do not

Usage:  python -m experiments.exp3.prepare --config configs/exp3.yaml [--stages ...]
"""

from __future__ import annotations

import random
from collections import Counter

from experiments.common import parse_args, selected, setup
from kgcoevo.context import Context, rate_tag
from kgcoevo.data.defects import build_gw, inject_defects, self_check
from kgcoevo.eval.compare import answers_equal
from kgcoevo.kb.executor import Executor
from kgcoevo.kb.store import KBStore
from kgcoevo.kb.trace import trace
from kgcoevo.runner import read_json, read_jsonl, write_json, write_jsonl

STAGES = ["split", "defects", "keys", "probe"]


def X(ctx: Context) -> dict:
    return ctx.cfg["exp3"]


def tag(ctx: Context) -> str:
    return rate_tag(ctx.cfg["defects"]["rate"], ctx.cfg["defects"]["seeds"][0])


def split_path(ctx: Context):
    return ctx.data / "exp3_split.json"


def stage_split(ctx: Context) -> None:
    conf = X(ctx)
    people = sorted(ctx.region["B"])
    rng = random.Random(ctx.cfg["seed"] + 3)
    rng.shuffle(people)
    n_loop = min(conf["split"]["loop"], len(people) - 1)
    loop, test = sorted(people[:n_loop]), sorted(people[n_loop: n_loop + conf["split"]["test"]])
    order = loop[:]
    random.Random(ctx.cfg["seed"] + 4).shuffle(order)
    per = conf["per_round"]["people"]
    schedule = [[order[(t * per + i) % len(order)] for i in range(per)] for t in range(conf["rounds"])]
    tr = test[:]
    random.Random(ctx.cfg["seed"] + 5).shuffle(tr)
    write_json({"loop": loop, "test": test, "schedule": schedule, "transfer": tr[: conf["transfer"]["people"]]},
               split_path(ctx))
    print(f"[split] loop={len(loop)} test={len(test)} rounds={len(schedule)}x{per}")


def stage_defects(ctx: Context) -> None:
    d = ctx.cfg["defects"]
    seed = d["seeds"][0]
    out = ctx.gw_dir(d["rate"], seed)
    defects = inject_defects(ctx.gs, ctx.support, rate=d["rate"], seed=seed * 1000 + 3, scope=sorted(ctx.region["B"]),
                             delete_frac=d["delete_frac"], similar_frac=d["similar_frac"], prefix="e")
    kb = build_gw(ctx.gs, defects)
    write_json(kb, out / "kb.json")
    write_jsonl([x.to_json() for x in defects], out / "defects.jsonl")
    gw = KBStore(kb, normalized=True)
    check = self_check(ctx.gs, gw, Executor.from_store(gw), defects)
    write_json(check, out / "selfcheck.json")
    ops = Counter(x.op for x in defects)
    print(f"[defects] {tag(ctx)}: {len(defects)} errors ({dict(ops)}), self-check failures={check['n_failed']}")
    if check["n_failed"]:
        raise SystemExit("self-check failed: see selfcheck.json")


def stage_keys(ctx: Context) -> None:
    conf = X(ctx)["keys"]
    B = set(ctx.region["B"])
    n, s = Counter(), Counter()
    for r in ctx.support:
        if r["subject"] in B and r["kind"] in ("attr", "rel"):
            n[r["key"]] += 1
            s[r["key"]] += bool(r["supported"])
    keys = sorted(k for k in n if n[k] >= conf["min_facts"] and s[k] / n[k] >= conf["min_support_rate"])
    write_json({"keys": keys, "stats": {k: [s[k], n[k]] for k in sorted(n)}}, ctx.data / "exp3_keys.json")
    print(f"[keys] {len(keys)} keys Wikipedia usually states: {keys[:12]}{' ...' if len(keys) > 12 else ''}")


def stage_probe(ctx: Context) -> None:
    conf = X(ctx)["probe"]
    split = read_json(split_path(ctx))
    loop = set(split["loop"])
    err_cids = {d["cid_before"] for d in read_jsonl(ctx.gw_dir(ctx.cfg["defects"]["rate"], ctx.cfg["defects"]["seeds"][0])
                                                     / "defects.jsonl") if d["subject"] in loop}
    rows = []
    for sp in ("train", "val"):
        for i, q in enumerate(ctx.questions(sp)):
            prog = q.get("program")
            if not prog or not any(s["function"] == "Find" and set(ctx.gs.name_to_ids.get(s["inputs"][0], [])) & loop
                                   for s in prog):
                continue
            tr = trace(ctx.gs_exec, prog)
            if not (tr.ok and len(tr.answers) == 1 and tr.facts and answers_equal(tr.answers[0], q["answer"])):
                continue
            rows.append({"qid": f"{sp}:{i}", "question": q["question"], "answer": q["answer"],
                         "program": [{"function": s["function"], "inputs": s.get("inputs", [])} for s in prog],
                         "touches_error": bool(set(tr.cids) & err_cids)})
    rng = random.Random(ctx.cfg["seed"] + 6)
    rng.shuffle(rows)
    probe = ([r for r in rows if r["touches_error"]][: conf["error_questions"]]
             + [r for r in rows if not r["touches_error"]][: conf["clean_questions"]])
    write_jsonl(probe, ctx.data / "exp3_probe.jsonl")
    print(f"[probe] {len(rows)} traceable questions on loop people; kept {sum(r['touches_error'] for r in probe)} "
          f"through an error + {sum(not r['touches_error'] for r in probe)} clean")


def main(argv_args=None) -> None:
    args = argv_args or parse_args(__doc__, STAGES)
    ctx = setup(args, "exp3.prepare")
    for st in STAGES:
        if selected(args, st, STAGES):
            globals()[f"stage_{st}"](ctx)


if __name__ == "__main__":
    main()
