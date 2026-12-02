"""Exp 3 loop for one condition: Challenger -> Solver -> Curator over many small rounds; training-free.

Each round, on the current KG (the KG with errors plus every edit accepted so far):
  1. chains from this round's loop people (first fact of a key Wikipedia usually states), Mode A with
     Wikipedia passages found by BM25 and fixed rules (a correction must cite a passage, else reject);
     Mode B gap reports (a gap must cite a passage) compiled into questions;
  2. the Solver answers every question k times; last round's questions with an accepted edit are asked again;
  3. failed questions (wrong answer, or the KG query misses the key) go to the Exp 2 Curator, with up to
     three lessons from the library for ``guided_share`` of the cases;
  4. structure checks on accepted edits; accepted edits are written into the KG for the next round;
  5. lesson statistics are updated from label-free signals (true-KG outcomes in the oracle condition),
     the Curator reflects on the round (learning conditions), and lessons with negative utility are pruned.
The true KG is used only to score the round. After the last round, one transfer round on test people
uses the frozen library. Every step is resumable (per-round jsonl files and state.json).

Usage:  python -m experiments.exp3.run --config configs/exp3.yaml --condition learn
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
from collections import Counter, defaultdict

from experiments.common import setup
from experiments.exp2.analyze import consistent_with_gstar, exact_repair
from experiments.exp2.build_cases import _pick_traj, grounded
from experiments.exp2.run import curate_case, curator_tools, kg_answer_text
from experiments.exp3.lessons import Library, case_tags, reflect
from experiments.exp3.prepare import split_path
from kgcoevo.agents import challenger
from kgcoevo.agents import curator as C
from kgcoevo.agents.evidence import EvidenceBuilder
from kgcoevo.context import Context
from kgcoevo.eval.checks import rule_checks
from kgcoevo.eval.compare import answers_equal, match_any
from kgcoevo.eval.discovery import KeyResolver
from kgcoevo.kb.executor import Executor
from kgcoevo.kb.paths import PathSampler
from kgcoevo.kb.store import Edit, EditError, KBStore, _apply_one
from kgcoevo.kb.values import value_str
from kgcoevo.runner import read_json, read_jsonl, run_jsonl, write_json

RULES_A = ("If you correct the answer, the new final answer must be stated in a passage: cite that passage id as "
           "evidence_id in suspect_facts; if no passage states it, choose \"reject\". In a two-step path, if the middle "
           "entity looks wrong, choose \"reject\" instead of changing the final answer.")
RULES_B = "Report a gap only if a passage states it explicitly; cite that passage id and quote it."
CHAIN_TYPES = {"attr": 0.35, "rel": 0.2, "rel_attr": 0.3, "rel_rel": 0.15}


def X(ctx: Context) -> dict:
    return ctx.cfg["exp3"]


def h(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


def outdir(ctx: Context, cond: str):
    d = ctx.work / "exp3" / cond
    d.mkdir(parents=True, exist_ok=True)
    return d


class KeySampler(PathSampler):
    """Single-target chains whose first fact uses a key Wikipedia usually states."""

    def __init__(self, store: KBStore, ex: Executor, seed: int, keys: set[str]):
        super().__init__(store, ex, seed=seed, single_target=True)
        self.keys = keys

    def candidates(self, a, ptype, first_ok=None):
        return super().candidates(a, ptype, first_ok or (lambda f: f.key in self.keys))


class CurrentKG:
    """The KG with errors plus the accepted edits, rebuilt once per round."""

    def __init__(self, ctx: Context, admitted: list[dict]):
        d = ctx.cfg["defects"]
        base = ctx.gw(d["rate"], d["seeds"][0])
        kb = copy.deepcopy(base.kb)
        self.failed = []
        for e in admitted:
            try:
                _apply_one(kb, Edit.from_json(e), base.has_mirrors)
            except EditError as err:
                self.failed.append({"edit": e, "error": str(err)})
        self.store = KBStore(kb, normalized=True)
        self.ex = Executor.from_store(self.store)
        self._objtypes: dict[str, set] = {}

    def object_types(self, key: str) -> set[str]:
        """Concepts shared by at least 20% of the objects of relation ``key`` (label-free type check)."""
        if key not in self._objtypes:
            cnt, n = Counter(), 0
            for f in self.store.facts.values():
                if f.kind == "rel" and f.key == key:
                    n += 1
                    cnt.update(self.store.all_concepts(f.value))
            self._objtypes[key] = {c for c, v in cnt.items() if n and v / n >= 0.2}
        return self._objtypes[key]


def defect_status(store: KBStore, d: dict) -> str:
    s, k = d["subject"], d["key"]
    if d["kind"] == "rel":
        present = store.find_fact("rel", s, k, d["before"]) is not None
        wrong = bool(d["after"]) and store.find_fact("rel", s, k, d["after"]) is not None
    else:
        vals = [f.vstr for f in store.attr_facts(s, k)]
        present = any(answers_equal(v, d["before"]) for v in vals)
        wrong = bool(d["after"]) and any(answers_equal(v, d["after"]) for v in vals)
    return "fixed" if present and not wrong else "partial" if present else "open"


def structural_checks(ctx: Context, kg: CurrentKG, rec: dict, functional: dict) -> list[str]:
    """Label-free checks on an accepted edit (signals for the lessons, not a gate)."""
    e = Edit.from_json(rec["final_edit"])
    out = []
    if e.op == "add" and functional.get(e.key):
        if [c for c in C.live_entries(kg.ex, [], e.subject, e.key) if c["kind"] == e.kind]:
            out.append("single_valued_duplicate")
    if e.kind == "attr" and kg.ex.kb.key_type.get(e.key) == "date" and isinstance(e.new_value, dict) \
            and e.new_value.get("type") == "year":
        out.append("date_precision")
    if e.kind == "rel" and e.new_value in kg.store.entities:
        exp = kg.object_types(e.key)
        if exp and not set(kg.store.all_concepts(e.new_value)) & exp:
            out.append("object_type")
        ids = ctx.gs.name_to_ids.get(ctx.gs.name(e.new_value), [])
        if len(ids) > 1:
            js = (rec.get("second") or {}).get("edit") or rec["first"].get("edit") or {}
            p = ctx.index.by_id.get(C.resolve_citation(js.get("evidence_id", ""), rec.get("shown", [])))
            linked = {a[2] for a in (p.anchors if p else [])}
            if linked & set(ids) and e.new_value not in linked:
                out.append("name_collision")
    return out


def outcome(rec: dict) -> str:
    if rec.get("admitted"):
        return "accepted" + (" (check failed: " + ", ".join(rec["checks"]) + ")" if rec.get("checks") else "")
    if not rec.get("final_edit"):
        return "no edit" if not rec.get("proposed") else "withdrawn or could not apply"
    if not rec.get("cited_ok"):
        return "no citation"
    if rec.get("verified") is False:
        return "not stated"
    if rec.get("kg_supported"):
        return "kept KG value"
    return "refused"


def label_free_good(rec: dict) -> bool | None:
    o = outcome(rec)
    if o == "accepted":
        return True
    if o.startswith("accepted") or o in ("not stated", "no citation", "withdrawn or could not apply"):
        return False
    return None  # no edit, or the evidence kept the KG value: not judged without the truth


def truth(ctx: Context, kg: CurrentKG, task: dict) -> dict:
    gs = ctx.gs_exec.run(task["program"])
    kgr = kg.ex.run(task["program"])
    gs_vals = gs.answers if gs.ok else []
    kg_vals = kgr.answers if kgr.ok else []
    key_ok = bool(gs_vals) and match_any(task["key"], gs_vals)
    kg_ok = bool(gs_vals) and len(kg_vals) == len(gs_vals) and all(match_any(v, gs_vals) for v in kg_vals)
    cls = ("kg_error" if key_ok else "kg_error_key_wrong") if not kg_ok else ("solver_error" if key_ok else "bad_key")
    return {"cls": cls, "key_ok": key_ok, "kg_ok": kg_ok, "gs_answers": gs_vals}


def judge_action(ctx: Context, rec: dict, defects_by_sk: dict) -> dict:
    e = rec.get("final_edit") if rec.get("admitted") else None
    exact = bool(e) and any(exact_repair(e, d) for d in defects_by_sk.get((e["subject"], e["key"]), []))
    harmful = bool(e) and not consistent_with_gstar(ctx, e)
    if rec["truth"]["cls"].startswith("kg_error"):
        right = exact
        text = ("the KG was wrong here and the accepted edit restores the true fact" if exact else
                "the KG was wrong here and no correct edit was made" + (" (the accepted edit is itself wrong)" if harmful else ""))
    else:
        right = not e
        why = "the Solver erred" if rec["truth"]["cls"] == "solver_error" else "the answer key was wrong"
        text = f"the KG was right ({why}); " + ("making no edit was right" if not e else "the accepted edit was not needed"
                                                + (" and made the KG wrong" if harmful else ""))
    return {"exact": exact, "harmful": harmful, "right": right, "text": text}


def cases_text(ctx: Context, recs: list[dict], rechecks: list[dict], n: int, oracle: bool) -> tuple[str, set[str]]:
    """Up to ``n`` cases for the reflection, spread over outcomes; also the entity names they show."""
    groups = defaultdict(list)
    for r in sorted(recs, key=lambda r: h(r["case_id"])):
        o = outcome(r)
        groups["check" if o.startswith("accepted (") else o].append(r)
    order = ["check", "not stated", "no citation", "withdrawn or could not apply", "kept KG value", "accepted", "no edit", "refused"]
    picked = []
    while len(picked) < n and any(groups[g] for g in order):
        for g in order:
            if groups[g] and len(picked) < n:
                picked.append(groups[g].pop())
    names, lines = set(), []
    for i, r in enumerate(picked, 1):
        e = r.get("final_edit")
        if e:
            new = ctx.gs.name(e["new_value"]) if e["kind"] == "rel" and e["new_value"] in ctx.gs.entities else value_str(e["new_value"])
            old = (ctx.gs.name(e["value"]) if e["kind"] == "rel" and e.get("value") in ctx.gs.entities else
                   value_str(e["value"]) if e.get("value") else "")
            edit = f"{e['op']} {ctx.gs.name(e['subject'])} | {e['key']}: {old or '(none)'} -> {new}"
            names.update({ctx.gs.name(e["subject"]), new})
        else:
            edit = "none"
        lines.append(f"[c{i}] question: {r['question']} | answer key: {r['key']} | KG answer: {', '.join(r['kg_answer']) or '(none)'} "
                     f"| applies-when tags: {', '.join(r['tags'])} | lessons used: {', '.join(r['lessons_used']) or 'none'}\n"
                     f"     diagnosis: {r['diagnosis']} | edit: {edit} | outcome: {outcome(r)}")
        if oracle:
            lines.append(f"     truth: {r['judged']['text']}")
        names.update(ctx.gs.name(x) for x in r.get("path", []) if x in ctx.gs.entities)
    for i, q in enumerate(rechecks[:6], 1):
        lines.append(f"[r{i}] re-check of an accepted edit (lessons used: {', '.join(q['lessons_used']) or 'none'}): "
                     f"question: {q['question']} | {'solved' if q['solved'] else 'still failing'}")
    return "\n".join(lines) or "(no cases)", names


async def run_round(ctx: Context, cond: str, tag: str, t: int, kg: CurrentKG, lib: Library | None, people: list[str],
                    gap_people: list[str], prev_recheck: list[dict], tools: dict, defects: list[dict],
                    learn: bool, oracle: bool, loop_names: set[str]) -> dict:
    conf = X(ctx)
    pr = conf["per_round"]
    d = outdir(ctx, cond)
    split = read_json(split_path(ctx))
    keys = set(read_json(ctx.data / "exp3_keys.json")["keys"])
    llm_ch, solver = ctx.llm("challenger"), tools["solver"]
    conc = llm_ch.cfg.concurrency
    base = ctx.cfg["seed"] + 1009 * t
    store, ex = kg.store, kg.ex
    defects_by_sk = defaultdict(list)
    for x in defects:
        defects_by_sk[(x["subject"], x["key"])].append(x)

    # 1. Challenger: chains (Mode A) and gap reports (Mode B), fixed rules enforced in code
    sampler = KeySampler(store, ex, seed=base, keys=keys)
    paths = {p.path_id: p.to_json() for p in sampler.sample(people, len(people) * pr["chains_per_person"],
                                                            conf.get("chain_types", CHAIN_TYPES))}
    evb = EvidenceBuilder(ctx.gs, store, ctx.index, k_per_fact=3, mode_b_distractors=conf["challenger"]["mode_b_passages"],
                          vocab_entities=split["loop"])
    rules = conf["challenger"].get("fixed_rules", True)

    async def wa(it: dict) -> dict:
        r = await challenger.mode_a(llm_ch, it["path"], conf["challenger"]["evidence"], evb, store,
                                    seed=base + h(it["path"]["path_id"]) % 9973, extra_rules=RULES_A if rules else "")
        r.pop("evidence_text", None)
        if rules and r["decision"] == "correct":
            cited = [C.resolve_citation(sf.get("evidence_id", ""), r["shown_pids"]) for sf in r["suspect_facts"] if isinstance(sf, dict)]
            if not any(c in r["shown_pids"] for c in cited):
                r["decision"], r["enforced"] = "reject", "correction without a cited passage"
        return r

    ra = await run_jsonl([{"path": p} for p in paths.values()], wa, d / f"{tag}_mode_a.jsonl",
                         key=lambda it: it["path"]["path_id"], concurrency=conc, desc=f"{cond} {tag} mode_a")

    async def wb(it: dict) -> dict:
        r = await challenger.mode_b(llm_ch, it["eid"], conf["challenger"]["evidence"], evb, store,
                                    seed=base + h(it["eid"]) % 9973, extra_rules=RULES_B if rules else "")
        if rules:
            r["gaps"] = [g for g in r["gaps"] if isinstance(g, dict)
                         and C.resolve_citation(g.get("evidence_id", ""), r["shown_pids"]) in r["shown_pids"]]
        return r

    rb = await run_jsonl([{"eid": e} for e in gap_people], wb, d / f"{tag}_mode_b.jsonl", key=lambda it: it["eid"],
                         concurrency=conc, desc=f"{cond} {tag} mode_b")
    resolver = KeyResolver(ctx.gs)
    specs = []
    for r in rb:
        if "error" in r:
            continue
        for k, sp in enumerate(challenger.gap_task_specs(store, ctx.gs, resolver, r["entity"], r["gaps"],
                                                         pr["gap_tasks_per_person"], seed=base)):
            if sp["claimed_resolvable"]:
                specs.append({"task_id": f"G|{r['entity']}|{k}", "entity": r["entity"], "spec": sp})

    async def wv(it: dict) -> dict:
        return {**it, "question": await challenger.verbalize(llm_ch, it["spec"], store, seed=base)}

    rv = await run_jsonl(specs, wv, d / f"{tag}_verbalize.jsonl", key=lambda it: it["task_id"], concurrency=conc,
                         desc=f"{cond} {tag} verbalize")

    tasks = []
    for r in ra:
        p = paths.get(r.get("path_id"))
        if "error" in r or p is None or r["decision"] not in ("accept", "correct") or not r["question"] or not r["answer"]:
            continue
        if not rule_checks(r["question"], r["answer"], [store.name(e) for e in p["mention"]],
                           [store.name(e) for e in p["hidden"]]).get("e3_rules", True):
            continue
        tasks.append({"task_id": f"A|{p['path_id']}", "source": "chain", "question": r["question"], "key": r["answer"],
                      "program": p["program"], "hops": p["hops"], "decision": r["decision"], "anchor": p["anchor"]})
    for r in rv:
        sp = r.get("spec") or {}
        if "error" in r or not r.get("question"):
            continue
        if not rule_checks(r["question"], sp["answer"], [store.name(e) for e in sp["mention"]],
                           [store.name(e) for e in sp["hidden"]]).get("e3_rules", True):
            continue
        tasks.append({"task_id": r["task_id"], "source": "gap", "question": r["question"], "key": sp["answer"],
                      "program": sp["program"], "decision": "gap", "anchor": r["entity"],
                      "hops": sum(s["function"] == "Relate" for s in sp["program"]) + 1})
    for tk in tasks:
        tk["truth"] = truth(ctx, kg, tk)

    # 2. Solver on new questions; re-check last round's questions with an accepted edit
    items = [{"t": tk, "j": j, "re": False} for tk in tasks for j in range(pr["solver_k"])]
    items += [{"t": q, "j": j, "re": True} for q in prev_recheck for j in range(pr["recheck_k"])]

    async def ws(it: dict) -> dict:
        tk = it["t"]
        res = await solver.solve(tk["question"], ex, None, seed=base + 104729 * it["j"] + h(tk["task_id"]) % 997)
        return {"task_id": tk["task_id"], "j": it["j"], "re": it["re"], "correct": match_any(res["answer"], [tk["key"]]),
                "grounded": grounded(res, tk["key"]), "traj": res}

    rs = await run_jsonl(items, ws, d / f"{tag}_solver.jsonl", key=lambda it: f"{'R' if it['re'] else 'T'}|{it['t']['task_id']}|{it['j']}",
                         concurrency=conc, desc=f"{cond} {tag} solver")
    by, by_re = defaultdict(list), defaultdict(list)
    for r in rs:
        if "error" not in r:
            (by_re if r["re"] else by)[r["task_id"]].append(r)
    rechecks = [{**q, "solved": any(s["correct"] and s["grounded"] for s in by_re[q["task_id"]])} for q in prev_recheck]
    flagged = []
    for tk in tasks:
        s = by[tk["task_id"]]
        if not s:
            continue
        acc, gr = sum(x["correct"] for x in s) / len(s), sum(x["grounded"] for x in s) / len(s)
        t1, t2 = acc <= 0.25, gr <= 0.25
        tk.update(solver_acc=acc, solver_grounded=gr, t1=t1, t2=t2)
        if t1 or t2:
            flagged.append(tk | {"case_id": tk["task_id"], "program_gold": tk["program"], "traj": _pick_traj(s, t1)})

    # 3. Curator, with lessons for the guided share of the cases
    lconf = conf["lessons"]

    async def wc(it: dict) -> dict:
        case = it["case"]
        kg_vals, _ = kg_answer_text(ex.run(case["program_gold"]))
        tags = case_tags(case["source"], case["hops"], case["program_gold"], kg_vals,
                         bool(kg_vals) and match_any(case["key"], kg_vals))
        guided = lib is not None and (h(f"{cond}|{case['case_id']}") % 1000) / 1000 < lconf["guided_share"]
        used = lib.retrieve(tags) if guided else []
        rec = await curate_case(ctx, tools, case, ex, [], evidence_k=conf["curator"]["evidence_k"],
                                j=h(case["case_id"]) % 7, lessons=Library.render(used))
        rec.update(task_id=case["task_id"], question=case["question"], key=case["key"], source=case["source"],
                   hops=case["hops"], tags=tags, guided=guided, lessons_used=[x["id"] for x in used], truth=case["truth"])
        rec["checks"] = structural_checks(ctx, kg, rec, tools["functional"]) if rec.get("admitted") else []
        return rec

    recs = await run_jsonl([{"case": c} for c in flagged], wc, d / f"{tag}_curator.jsonl", key=lambda it: it["case"]["case_id"],
                           concurrency=tools["llm"].cfg.concurrency, desc=f"{cond} {tag} curator")
    recs = [r for r in recs if "error" not in r]
    for r in recs:
        r["judged"] = judge_action(ctx, r, defects_by_sk)

    # 4. accepted edits for the next round (one per subject/key, and only if they apply)
    new_edits, seen = [], set()
    for r in sorted(recs, key=lambda r: r["case_id"]):
        if not (r.get("admitted") and r.get("final_edit")):
            continue
        e = r["final_edit"]
        if (e["subject"], e["key"]) in seen:
            r["dropped"] = "another edit of this fact in the round"
            continue
        try:
            with ex.patched([Edit.from_json(x) for x in new_edits] + [Edit.from_json(e)]):
                pass
        except Exception as err:  # noqa: BLE001 - an edit that does not apply is not written
            r["dropped"] = f"does not apply: {err}"
            continue
        seen.add((e["subject"], e["key"]))
        new_edits.append(e)

    # 5. lessons: statistics, reflection, pruning
    ops_log, pruned, refl = [], [], None
    if lib is not None:
        for r in recs:
            good = r["judged"]["right"] if oracle else label_free_good(r)
            for lid in r["lessons_used"]:
                lib.record(lid, good)
        if not oracle:
            for q in rechecks:
                for lid in q["lessons_used"]:
                    lib.record(lid, q["solved"])
        if learn:
            text, names = cases_text(ctx, recs, rechecks, lconf["reflect_cases"], oracle)
            refl = await reflect(tools["llm"], lib, text, oracle, seed=base + 7, round_no=t)
            ops_log = lib.apply_ops(refl["ops"], t, names | loop_names)
        pruned = lib.prune(t)

    # 6. score the round with the true KG
    adm = [r for r in recs if r.get("admitted") and not r.get("dropped")]
    summ = {
        "condition": cond, "round": tag, "t": t, "paths": len(paths), "tasks": len(tasks),
        "tasks_by_source": dict(Counter(tk["source"] for tk in tasks)),
        "decisions": dict(Counter(r.get("decision") for r in ra if "error" not in r)),
        "enforced_rejects": sum(bool(r.get("enforced")) for r in ra),
        "key_accuracy": [sum(tk["truth"]["key_ok"] for tk in tasks), len(tasks)],
        "flagged": len(flagged), "flagged_by_truth": dict(Counter(f["truth"]["cls"] for f in flagged)),
        "curated": len(recs), "accepted": len(adm), "exact_repairs": sum(r["judged"]["exact"] for r in adm),
        "harmful_edits": sum(r["judged"]["harmful"] for r in adm),
        "edits_on_correct_kg": sum(not r["truth"]["cls"].startswith("kg_error") for r in adm),
        "right_actions": [sum(r["judged"]["right"] for r in recs), len(recs)],
        "right_actions_guided": [sum(r["judged"]["right"] for r in recs if r["guided"]), sum(r["guided"] for r in recs)],
        "right_actions_unguided": [sum(r["judged"]["right"] for r in recs if not r["guided"]), sum(not r["guided"] for r in recs)],
        "outcomes": dict(Counter(outcome(r).split(" (")[0] for r in recs)),
        "checks_failed": dict(Counter(c for r in adm for c in r["checks"])),
        "rechecks": [sum(q["solved"] for q in rechecks), len(rechecks)],
        "library_size": len(lib.active()) if lib else 0, "ops": ops_log, "pruned": pruned,
        "reflect_parse_ok": refl["parse_ok"] if refl else None, "kg_rebuild_failures": len(kg.failed),
    }
    write_json([{k: v for k, v in r.items() if k != "traj"} for r in recs], d / f"{tag}_cases.json")
    next_recheck = [{"task_id": r["task_id"], "question": r["question"], "key": r["key"], "lessons_used": r["lessons_used"]}
                    for r in adm]
    return {"summary": summ, "new_edits": new_edits, "next_recheck": next_recheck,
            "new_harmful": [r["final_edit"] for r in adm if r["judged"]["harmful"]]}


def kg_status(store: KBStore, defects: list[dict], loop: set[str], test: set[str]) -> dict:
    st = {"loop": Counter(), "test": Counter()}
    for x in defects:
        grp = "loop" if x["subject"] in loop else "test" if x["subject"] in test else None
        if grp:
            st[grp][f"{x['op']}_{defect_status(store, x)}"] += 1
    return {g: dict(v) for g, v in st.items()}


async def probe(ctx: Context, cond: str, label: str, kg: CurrentKG, solver) -> dict:
    conf = X(ctx)["probe"]
    qs = read_jsonl(ctx.data / "exp3_probe.jsonl")
    items = [{"q": q, "j": j} for q in qs for j in range(conf["solver_k"])]

    async def w(it: dict) -> dict:
        res = await solver.solve(it["q"]["question"], kg.ex, None, seed=ctx.cfg["seed"] + 31 * it["j"])
        return {"qid": it["q"]["qid"], "j": it["j"], "touches_error": it["q"]["touches_error"],
                "correct": match_any(res["answer"], [it["q"]["answer"]])}

    rs = await run_jsonl(items, w, outdir(ctx, cond) / f"probe_{label}.jsonl", key=lambda it: f"{it['q']['qid']}|{it['j']}",
                         concurrency=ctx.llm("solver").cfg.concurrency, desc=f"{cond} probe {label}")
    rs = [r for r in rs if "error" not in r]
    acc = lambda xs: [sum(r["correct"] for r in xs), len(xs)]  # noqa: E731
    return {"after_round": label, "all": acc(rs), "through_error": acc([r for r in rs if r["touches_error"]]),
            "clean": acc([r for r in rs if not r["touches_error"]])}


async def run_condition(ctx: Context, cond: str) -> None:
    conf = X(ctx)
    ccfg = conf["conditions"][cond]
    d = outdir(ctx, cond)
    split = read_json(split_path(ctx))
    loop, test = set(split["loop"]), set(split["test"])
    dd = ctx.cfg["defects"]
    defects = read_jsonl(ctx.gw_dir(dd["rate"], dd["seeds"][0]) / "defects.jsonl")
    loop_names = {ctx.gs.name(e) for e in loop | test}
    tools = curator_tools(ctx)
    sp = d / "state.json"
    state = read_json(sp) if sp.exists() else {"done": 0, "admitted": [], "recheck": [], "harmful": [],
                                               "library": Library(conf["lessons"], seed=True, seed_set=ccfg.get("seed_set")).to_json()
                                               if ccfg["lessons"] else None,
                                               "rounds": [], "probes": []}
    lib = Library.from_json(conf["lessons"], state["library"]) if state["library"] else None
    every = conf["probe"]["every"]
    for t in range(state["done"] + 1, conf["rounds"] + 1):
        kg = await asyncio.to_thread(CurrentKG, ctx, state["admitted"])  # CPU-bound: let other conditions' calls run
        status = kg_status(kg.store, defects, loop, test)
        if (t - 1) % every == 0 and not any(p["after_round"] == str(t - 1) for p in state["probes"]):
            state["probes"].append(await probe(ctx, cond, str(t - 1), kg, tools["solver"]))
        people = split["schedule"][t - 1]
        res = await run_round(ctx, cond, f"r{t:02d}", t, kg, lib, people, people[: conf["per_round"]["gap_people"]],
                              state["recheck"], tools, defects, ccfg["learn"], ccfg.get("oracle_feedback", False), loop_names)
        summ = res["summary"] | {"kg_before": status, "harmful_total_before": len(state["harmful"])}
        print(f"[{cond} r{t:02d}] tasks={summ['tasks']} flagged={summ['flagged']} accepted={summ['accepted']} "
              f"exact={summ['exact_repairs']} harmful={summ['harmful_edits']} library={summ['library_size']}")
        state["admitted"] += res["new_edits"]
        state["harmful"] += res["new_harmful"]
        state["recheck"] = res["next_recheck"]
        state["rounds"].append(summ)
        state["library"] = lib.to_json() if lib else None
        state["done"] = t
        write_json(state, sp)
        if lib:
            write_json(lib.to_json(), d / f"library_r{t:02d}.json")
        del kg
    kg = await asyncio.to_thread(CurrentKG, ctx, state["admitted"])
    state["final_status"] = kg_status(kg.store, defects, loop, test)
    label = str(conf["rounds"])
    if not any(p["after_round"] == label for p in state["probes"]):
        state["probes"].append(await probe(ctx, cond, label, kg, tools["solver"]))
    write_json(state, sp)
    if "transfer" not in state:   # one round on test people with the frozen library (no reflection, edits not kept)
        tp = split["transfer"]
        frozen = Library.from_json(conf["lessons"], copy.deepcopy(state["library"])) if state["library"] else None
        res = await run_round(ctx, cond, "transfer", conf["rounds"] + 1, kg, frozen, tp, tp[: conf["transfer"]["gap_people"]],
                              [], tools, defects, False, False, loop_names)
        state["transfer"] = res["summary"]
        write_json(state, sp)
    print(f"[{cond}] done: final {state['final_status']}")


def main(argv=None, llms: dict | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--condition", required=True, help="a condition of exp3.conditions, or 'all' (one process, shared index)")
    args = ap.parse_args(argv)
    ctx = setup(args, f"exp3.run.{args.condition}", llms)
    conds = list(X(ctx)["conditions"]) if args.condition == "all" else [args.condition]
    if any(c not in X(ctx)["conditions"] for c in conds):
        raise SystemExit(f"unknown condition {args.condition}")
    d = ctx.cfg["defects"]
    ctx.gw(d["rate"], d["seeds"][0]), ctx.gs_exec, ctx.index  # load shared state once, before any thread uses it

    async def all_conds() -> None:
        await asyncio.gather(*(run_condition(ctx, c) for c in conds))

    asyncio.run(all_conds())


if __name__ == "__main__":
    main()
