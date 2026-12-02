"""Exp 3: lesson library units and a two-round loop on the fixture KB with a scripted LLM."""

import json
import re
import sys

import yaml

from experiments.exp3.lessons import SEED, Library, case_tags
from kgcoevo.eval.checks import answer_forms
from kgcoevo.eval.compare import mentions
from kgcoevo.llm.client import MockLLM
from kgcoevo.llm.prompts import task_of
from kgcoevo.runner import read_json
from tests.test_pipeline import _make_run

CONF = yaml.safe_load(open("configs/exp3.yaml"))["exp3"]


def test_library_retrieve_and_filters():
    lib = Library(CONF["lessons"], seed=True)
    assert [x["id"] for x in lib.active()] == [s["id"] for s in SEED]
    tags = case_tags("chain", 2, [{"function": "Relate"}, {"function": "QueryAttr"}], ["1900-01-01"], False)
    assert set(tags) == {"chain_question", "two_step", "kg_differs", "attr"}
    assert {x["id"] for x in lib.retrieve(tags)} == {"S1", "S2"}          # S3 is for gap questions only
    log = lib.apply_ops([{"op": "add", "tags": ["kg_empty"], "text": "Barack Obama was born in Honolulu."},
                         {"op": "add", "tags": ["kg_empty"], "text": "Never write a date like 1961 as a full date."},
                         {"op": "revise", "id": "S1", "text": "Trust the key."}], round_no=1, forbidden={"Barack Obama"})
    assert [e.get("refused", "").split(" (")[0] for e in log] == ["names an entity", "contains a specific value", "seed lesson protected"]
    log = lib.apply_ops([{"op": "add", "tags": ["kg_empty", "bogus"], "text": "When the KG returns nothing, add the missing fact only if a passage states it."},
                         {"op": "add", "tags": ["kg_empty"], "text": "When the KG returns nothing, add the missing fact only if a passage states it clearly."}],
                        round_no=4, forbidden=set())
    assert "refused" not in log[0] and log[1]["refused"].startswith("near-duplicate")
    new = lib.get(log[0]["id"])
    assert new["tags"] == ["kg_empty"] and new["origin"] == "learned"
    for _ in range(5):
        lib.record(new["id"], False)
    assert lib.prune(round_no=5) == [new["id"]] and new["status"] == "pruned"
    assert lib.prune(round_no=2) == []                                     # seed lessons are protected early
    for _ in range(5):
        lib.record("S3", False)
    assert "S3" not in lib.prune(round_no=2) and "S3" in lib.prune(round_no=4)
    assert Library.from_json(CONF["lessons"], lib.to_json()).to_json() == lib.to_json()


class Script:
    """Generic scripted model: enough to drive every Exp 3 stage."""

    def __call__(self, msgs, seed):
        text = msgs[-1]["content"]
        t = task_of(msgs)
        pids = re.findall(r"\[(Q\d+:\d+:\d+)\]", text)
        names = (re.search(r"The question must name: (.*)", text) or [None, ""])[1].replace("'", "")
        if t == "challenger_mode_a":
            if "two-step" in text and pids and len(text) % 2:
                return json.dumps({"decision": "correct", "question": f"What does the chain from {names} return?",
                                   "answer": "1961-08-04", "suspect_facts": [{"fact_index": 0, "evidence_id": pids[0]}]})
            return json.dumps({"decision": "accept", "question": f"What does the chain from {names} return?",
                               "answer": "unknown value", "suspect_facts": []})
        if t == "challenger_mode_b":
            return json.dumps({"gaps": [{"key": "date of birth", "kg_value": "", "claimed_value": "1961-08-04", "label": "conflict",
                                         "evidence_id": pids[0] if pids else "x"}]})
        if t == "verbalize":
            return json.dumps({"question": f"What is the value asked about {names}?"})
        if t == "solver_parse":
            return json.dumps({"program": [{"function": "Find", "inputs": ["Barack Obama"]},
                                           {"function": "QueryAttr", "inputs": ["date of birth"]}]})
        if t == "solver_answer":
            res = text.split("Execution result: ")[1].split("\n")[0]
            try:
                vals = json.loads(res)
            except json.JSONDecodeError:
                vals = []
            return json.dumps({"answer": vals[0] if vals else "unknown", "source": "kg"})
        if t == "curator":
            cur = re.search(r"Barack Obama \| date of birth: (\S+)", text)
            if not pids:
                return json.dumps({"diagnosis": "non_kg", "edit": None})
            return json.dumps({"diagnosis": "wrong_fact" if cur else "missing_fact", "evidence_id": pids[0],
                               "located_fact": {"subject": "Barack Obama", "key": "date of birth"},
                               "edit": {"op": "update" if cur else "add", "subject": "Barack Obama", "key": "date of birth",
                                        "old_value": cur.group(1) if cur else "", "new_value": "1961-08-04", "evidence_id": pids[0]}})
        if t == "curator_decide":
            return json.dumps({"decision": "commit", "diagnosis": "wrong_fact", "edit": None})
        if t == "verify_entailment":
            passage = text.split('"""')[1]
            value = re.split(r" is |: ", text.split("Claim: ")[1].split("\n")[0])[-1].rstrip(".")
            return json.dumps({"entails": any(mentions(passage, f) for f in answer_forms(value))})
        if t == "curator_reflect":
            return json.dumps({"ops": [{"op": "add", "tags": ["kg_differs"],
                                        "text": "Before editing a value, check that a passage states it for this entity."}]})
        raise AssertionError(f"unexpected task {t}")


def test_exp3_loop(tmp_path):
    from experiments.exp1 import prepare as p1
    from experiments.exp3 import analyze, prepare, run

    def mutate(cfg):
        cfg["exp3"] = json.loads(json.dumps(CONF))
        cfg["exp3"].update({"split": {"loop": 1, "test": 1}, "rounds": 2,
                            "per_round": {"people": 1, "chains_per_person": 3, "gap_people": 1, "gap_tasks_per_person": 2,
                                          "solver_k": 2, "recheck_k": 1},
                            "keys": {"min_facts": 1, "min_support_rate": 0.0},
                            "probe": {"error_questions": 3, "clean_questions": 3, "every": 1, "solver_k": 1},
                            "transfer": {"people": 1, "gap_people": 1}})
        cfg["exp3"]["conditions"] = {k: v for k, v in CONF["conditions"].items() if k in ("none", "learn", "oracle")}
        cfg["exp3"]["lessons"]["protect_seed_rounds"] = 0
        cfg["exp3"]["curator"]["evidence_k"] = 4

    d = _make_run(tmp_path, mutate)
    sys.argv = ["prepare", "--config", str(d / "cfg.yaml"), "--stages", "kilt", "region", "passages", "support"]
    p1.main()
    sys.argv = ["prepare", "--config", str(d / "cfg.yaml")]
    prepare.main()
    assert read_json(d / "run" / "data" / "exp3_split.json")["schedule"]
    script = Script()
    llms = {r: MockLLM(script, r) for r in ("challenger", "solver", "curator", "judge")}
    run.main(["--config", str(d / "cfg.yaml"), "--condition", "all"], llms=llms)   # all conditions, one process
    for cond in ("none", "learn", "oracle"):
        st = read_json(d / "run" / "exp3" / cond / "state.json")
        assert st["done"] == 2 and len(st["rounds"]) == 2 and "transfer" in st and "final_status" in st
        assert [p["after_round"] for p in st["probes"]] == ["0", "1", "2"]
        assert all("kg_before" in s and "key_accuracy" in s for s in st["rounds"])
        if cond == "none":
            assert st["library"] is None
        else:
            assert len(st["library"]["items"]) >= len(SEED)
    learned = [x for x in read_json(d / "run" / "exp3" / "learn" / "state.json")["library"]["items"] if x["origin"] == "learned"]
    assert learned, "the reflection added a lesson"
    # resumable: a second call finds every round done
    run.main(["--config", str(d / "cfg.yaml"), "--condition", "none"], llms={r: MockLLM(script, r) for r in
                                                                             ("challenger", "solver", "curator", "judge")})
    sys.argv = ["x", "--config", str(d / "cfg.yaml")]
    analyze.main()
    rep = (d / "run" / "results" / "exp3_report.md").read_text()
    for section in ("KG errors of the loop people", "Rounds: learn", "Probe", "Transfer", "Lessons: learn"):
        assert section in rep, section
