"""Exp 3 report: per-round curves, KG error status, probe questions, transfer and the lesson libraries.

Usage:  python -m experiments.exp3.analyze --config configs/exp3.yaml
"""

from __future__ import annotations

import re
from collections import Counter

from experiments.common import parse_args, setup
from kgcoevo.runner import read_json, write_json

# lessons the library was NOT seeded with (Exp 2 error analysis): does the Curator find them?
UNSEEDED = {
    "single_valued_update": [r"\bupdate\b.*\b(single|one value|replace)", r"\breplace\b.*\b(wrong|old) value", r"instead of add"],
    "full_dates": [r"full date", r"yyyy-mm-dd", r"\bday\b.*\bmonth\b", r"year only|only the year"],
    "same_name_entity": [r"same name", r"ambiguous", r"several entities", r"\blink(ed)?\b"],
}


def _pc(k, n):
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "-"


def _md(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def fixed(status: dict, grp: str) -> tuple[int, int, int, int]:
    s = status.get(grp, {})
    tot = sum(s.values())
    f = s.get("delete_fixed", 0) + s.get("corrupt_fixed", 0)
    part = s.get("delete_partial", 0) + s.get("corrupt_partial", 0)
    return f, part, tot - f - part, tot


def main() -> None:
    args = parse_args(__doc__, ["all"])
    ctx = setup(args, "exp3.analyze")
    conf = ctx.cfg["exp3"]
    states = {}
    for c in conf["conditions"]:
        p = ctx.work / "exp3" / c / "state.json"
        if p.exists():
            states[c] = read_json(p)
    parts = ["# Exp 3 report", f"Conditions run: {', '.join(states) or 'none'}. Rounds: {conf['rounds']}, "
             f"{conf['per_round']['people']} loop people per round."]
    S: dict = {}

    # KG status: start, end
    rows = []
    for c, st in states.items():
        r0 = st["rounds"][0]["kg_before"] if st["rounds"] else {}
        fin = st.get("final_status", st["rounds"][-1]["kg_before"] if st["rounds"] else {})
        f0, _, _, tot = fixed(r0, "loop")
        f1, p1, o1, _ = fixed(fin, "loop")
        rows.append([c, tot, f1 - f0, p1, o1, len(st.get("harmful", [])), len(st.get("admitted", []))])
    S["kg"] = rows
    parts += ["## KG errors of the loop people after the last round",
              "fixed = the true fact is back and the wrong value gone; partial = the true fact is back but the wrong "
              "value stays; harmful = accepted edits that are not true in the true KG.",
              _md(["condition", "errors", "fixed", "partial", "still open", "harmful edits", "accepted edits"], rows)]

    # repair funnel: cases through a KG error vs cases where the KG is right, with and without lessons
    rows = []
    for c in states:
        G = Counter()
        for f in sorted((ctx.work / "exp3" / c).glob("r*_cases.json")):
            for r in read_json(f):
                g = "with lessons" if r["guided"] else "no lessons"
                adm = bool(r.get("admitted") and not r.get("dropped"))
                if r["truth"]["cls"].startswith("kg_error"):
                    G[g, "kge"] += 1
                    G[g, "exact"] += r["judged"]["exact"]
                    G[g, "bad_key"] += r["diagnosis"] == "bad_key"
                else:
                    G[g, "ok"] += 1
                    G[g, "ok_edit"] += adm
                G[g, "harmful"] += adm and r["judged"]["harmful"]
        for g in ("with lessons", "no lessons"):
            if G[g, "kge"] or G[g, "ok"]:
                rows.append([c, g, G[g, "kge"], _pc(G[g, "exact"], G[g, "kge"]), _pc(G[g, "bad_key"], G[g, "kge"]),
                             G[g, "ok"], _pc(G[g, "ok_edit"], G[g, "ok"]), G[g, "harmful"]])
    S["funnel"] = rows
    parts += ["## Curator decisions over all rounds",
              "KG error = the question goes through a KG error (the true KG answers differently); the cases with and "
              "without lessons are the within-condition split (guided_share).",
              _md(["condition", "cases", "KG error", "exact repair", "called bad_key", "KG right", "edited anyway",
                   "harmful edits"], rows)]
    if "none" in states:
        base = [s["exact_repairs"] for s in states["none"]["rounds"]]
        rows = []
        for c, st in states.items():
            if c == "none":
                continue
            d = [a - s["exact_repairs"] for a, s in zip(base, st["rounds"])]
            rows.append([c, sum(x > 0 for x in d), sum(x == 0 for x in d), sum(x < 0 for x in d)])
        S["paired_vs_none"] = rows
        parts += ["Exact repairs per round, paired with `none` (same people each round):",
                  _md(["condition", "rounds none repairs more", "equal", "rounds none repairs fewer"], rows)]

    # per-round curves
    for c, st in states.items():
        rr = []
        for s in st["rounds"]:
            rr.append([s["t"], s["tasks"], _pc(*s["key_accuracy"]), s["flagged"], s["accepted"], s["exact_repairs"],
                       s["harmful_edits"], s["edits_on_correct_kg"], _pc(*s["right_actions_guided"]),
                       _pc(*s["right_actions_unguided"]), _pc(*s["rechecks"]), s["library_size"]])
        parts += [f"## Rounds: {c}",
                  _md(["round", "questions", "key right", "failed", "accepted", "exact repairs", "harmful", "edits on correct KG",
                       "right actions (lessons)", "right actions (no lessons)", "re-check solved", "lessons"], rr)]

    # probe
    rows = []
    for c, st in states.items():
        for p in st.get("probes", []):
            rows.append([c, p["after_round"], _pc(*p["through_error"]), _pc(*p["clean"]), _pc(*p["all"])])
    S["probe"] = rows
    parts += ["## Probe: official questions about loop people, Solver on the current KG",
              _md(["condition", "after round", "through an error", "clean", "all"], rows)]

    # transfer
    rows = []
    for c, st in states.items():
        tr = st.get("transfer")
        if tr:
            rows.append([c, tr["tasks"], tr["flagged"], tr["accepted"], tr["exact_repairs"], tr["harmful_edits"],
                         tr["edits_on_correct_kg"], _pc(*tr["right_actions"])])
    S["transfer"] = rows
    parts += ["## Transfer: one round on test people with the frozen library",
              _md(["condition", "questions", "failed", "accepted", "exact repairs", "harmful", "edits on correct KG", "right actions"], rows)]

    # lessons
    for c, st in states.items():
        lib = st.get("library")
        if not lib:
            continue
        items = lib["items"]
        ops = [o for s in st["rounds"] for o in s.get("ops", [])]
        refused = Counter(o["refused"].split(" (")[0] for o in ops if o.get("refused"))
        found = {}
        for name, pats in UNSEEDED.items():
            hit = [x["id"] for x in items if x["origin"] == "learned" and any(re.search(p, x["text"].lower()) for p in pats)]
            found[name] = hit
        S[f"lessons_{c}"] = {"found_unseeded": found, "ops": Counter(o["op"] for o in ops if not o.get("refused")),
                             "refused": refused}
        rows = [[x["id"], x["origin"], x["status"], ", ".join(x["tags"]), x["uses"], x["good"], x["bad"], x["text"]] for x in items]
        parts += [f"## Lessons: {c}",
                  f"Accepted operations: {dict(Counter(o['op'] for o in ops if not o.get('refused')))}; refused: {dict(refused)}. "
                  f"Unseeded lessons found: " + "; ".join(f"{k}: {', '.join(v) or 'no'}" for k, v in found.items()) + ".",
                  _md(["id", "origin", "status", "applies when", "uses", "good", "bad", "text"], rows)]

    (ctx.work / "results").mkdir(parents=True, exist_ok=True)
    (ctx.work / "results" / "exp3_report.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    write_json(S, ctx.work / "results" / "exp3_summary.json")
    print(f"[analyze] wrote {ctx.work / 'results' / 'exp3_report.md'}")


if __name__ == "__main__":
    main()
