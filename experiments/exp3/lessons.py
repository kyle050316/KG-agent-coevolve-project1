"""The Curator's lesson library (Exp 3), after Skill Self-Play's skill library, without any training.

A lesson is a short procedure with tags that say when it applies, plus usage statistics. Each case
retrieves the best matching lessons (utility, with priority for lessons used fewer than
``explore_bonus_uses`` times). After a round the Curator reflects on the round's cases and adds,
revises or deletes lessons; lessons with negative utility after ``min_uses`` uses are pruned. A
lesson may hold procedures only: entity names and specific values (three or more digits) are refused,
and so is a near-duplicate of an existing lesson.
"""

from __future__ import annotations

import re

from kgcoevo.llm.parsing import extract_json
from kgcoevo.llm.prompts import messages

CASE_TAGS = ("chain_question", "gap_question", "two_step", "kg_empty", "kg_differs", "kg_matches", "attr", "rel")

# Seed lessons: what Exp 1 showed about the Challenger's questions (the Curator should not trust them blindly).
# Exp 2's known edit errors (update vs add, full dates, same-name entities) are left out on purpose:
# does the Curator find them by itself?
# v1 (first pilot) stated Exp 1's wrong-key rates; with them the Curator called right keys wrong (bad_key) even
# when the cited passage stated the key's value. v2 keeps the warning but lets the passages decide both ways.
SEED_SETS = {
    "v1": [
        {"id": "S1", "name": "key_may_be_wrong", "tags": ["kg_differs"],
         "text": "The answer key was written by an automatic question writer and is wrong about one time in four or five. "
                 "When the KG answer differs from the key, check which value the passages state before editing; if a "
                 "passage states the KG's value, the key is wrong: make no edit."},
        {"id": "S2", "name": "two_step_key", "tags": ["two_step", "kg_differs"],
         "text": "In a two-step question whose key differs from the KG, the error is often in the first relation (the "
                 "middle entity), not in the final value. Check the first step against the passages before editing the "
                 "last fact."},
        {"id": "S3", "name": "gap_question_check", "tags": ["gap_question"],
         "text": "Questions written from reported gaps have a wrong key about half the time. Edit only if a passage "
                 "explicitly states the fact for this entity; otherwise make no edit."},
    ],
    "v2": [
        {"id": "S1", "name": "key_may_be_wrong", "tags": ["kg_differs"],
         "text": "The answer key comes from an automatic question writer and can be wrong, and so can the KG. When they "
                 "differ, let the passages decide: if a passage states the key's value for this entity, the KG is wrong, "
                 "so edit it; if a passage states the KG's value, the key is wrong, so make no edit; if no passage states "
                 "either, make no edit."},
        {"id": "S2", "name": "two_step_key", "tags": ["two_step", "kg_differs"],
         "text": "In a two-step question whose key differs from the KG, the error is often in the first relation (the "
                 "middle entity), not in the final value. Check the first step against the passages before editing the "
                 "last fact."},
        {"id": "S3", "name": "gap_question_check", "tags": ["gap_question"],
         "text": "Questions written from reported gaps carry a value the question writer read in a passage, sometimes "
                 "misread. Edit only if a shown passage explicitly states that fact for this entity; otherwise make no edit."},
    ],
}
SEED = SEED_SETS["v2"]

_WORD = re.compile(r"[a-z]+")
_DIGITS = re.compile(r"\d{3,}")


def case_tags(source: str, hops: int, program: list[dict], kg_vals: list[str], key_matches: bool) -> list[str]:
    """Label-free features of a case, known before the Curator answers."""
    tags = ["gap_question" if source == "gap" else "chain_question"]
    if hops >= 2:
        tags.append("two_step")
    tags.append("kg_empty" if not kg_vals else ("kg_matches" if key_matches else "kg_differs"))
    last = program[-1]["function"] if program else ""
    tags.append("attr" if last in ("QueryAttr", "QueryAttrQualifier") else "rel")
    return tags


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


class Library:
    def __init__(self, conf: dict, seed: bool = True, seed_set: str | None = None):
        self.conf = conf
        self.items: list[dict] = []
        self.next_id = 1
        if seed:
            for s in SEED_SETS[seed_set or conf.get("seed_set", "v2")]:
                self.items.append({**s, "origin": "seed", "added": 0, "uses": 0, "good": 0, "bad": 0, "status": "active"})

    # -- state ----------------------------------------------------------------------------------
    def to_json(self) -> dict:
        return {"items": self.items, "next_id": self.next_id}

    @classmethod
    def from_json(cls, conf: dict, js: dict) -> "Library":
        lib = cls(conf, seed=False)
        lib.items, lib.next_id = js["items"], js["next_id"]
        return lib

    def active(self) -> list[dict]:
        return [x for x in self.items if x["status"] == "active"]

    def get(self, lid: str) -> dict | None:
        return next((x for x in self.items if x["id"] == lid), None)

    @staticmethod
    def utility(x: dict) -> float:
        return (x["good"] - x["bad"]) / max(x["uses"], 1)

    # -- use --------------------------------------------------------------------------------------
    def retrieve(self, tags: list[str]) -> list[dict]:
        k, bonus_uses = self.conf["retrieve_top"], self.conf["explore_bonus_uses"]
        have = set(tags)
        cands = [x for x in self.active() if set(x["tags"]) - {"any"} <= have]
        score = lambda x: (self.utility(x) + (1.0 if x["uses"] < bonus_uses else 0.0) + 0.1 * len(x["tags"]))  # noqa: E731
        return sorted(cands, key=lambda x: (-score(x), x["id"]))[:k]

    @staticmethod
    def render(lessons: list[dict]) -> str:
        return "\n".join(f"- [{x['id']}] {x['text']}" for x in lessons)

    def record(self, lid: str, good: bool | None) -> None:
        x = self.get(lid)
        if x is None or good is None:
            return
        x["uses"] += 1
        x["good" if good else "bad"] += 1

    def prune(self, round_no: int) -> list[str]:
        p = self.conf["prune"]
        out = []
        for x in self.active():
            if x["origin"] == "seed" and round_no <= self.conf["protect_seed_rounds"]:
                continue
            if x["uses"] >= p["min_uses"] and self.utility(x) < p["utility_below"]:
                x["status"], x["removed"] = "pruned", round_no
                out.append(x["id"])
        return out

    # -- reflection -----------------------------------------------------------------------------
    def check_text(self, text: str, forbidden: set[str], exclude_id: str | None = None) -> str:
        """'' if the lesson text is acceptable, else the reason it is refused."""
        t = text.strip()
        if not t or len(t) > 400:
            return "empty or too long"
        if _DIGITS.search(t):
            return "contains a specific value"
        low = t.lower()
        for name in forbidden:
            if len(name) >= 4 and re.search(rf"\b{re.escape(name.lower())}\b", low):
                return f"names an entity ({name})"
        w = _words(t)
        for x in self.active():
            if x["id"] == exclude_id:
                continue
            o = _words(x["text"])
            if w and o and len(w & o) / len(w | o) >= self.conf["novelty_overlap_max"]:
                return f"near-duplicate of {x['id']}"
        return ""

    def apply_ops(self, ops: list, round_no: int, forbidden: set[str]) -> list[dict]:
        log = []
        protect = round_no <= self.conf["protect_seed_rounds"]
        for op in (ops or [])[: self.conf["max_ops_per_round"]]:
            if not isinstance(op, dict):
                continue
            kind, lid = str(op.get("op", "")).lower(), str(op.get("id", "") or "")
            x = self.get(lid) if lid else None
            entry = {"round": round_no, "op": kind, "id": lid, "text": op.get("text", ""), "tags": op.get("tags")}
            if kind == "delete":
                if x is None or x["status"] != "active":
                    entry["refused"] = "unknown id"
                elif x["origin"] == "seed" and protect:
                    entry["refused"] = "seed lesson protected"
                else:
                    x["status"], x["removed"] = "deleted", round_no
            elif kind == "revise":
                reason = "unknown id" if x is None or x["status"] != "active" else \
                    "seed lesson protected" if x["origin"] == "seed" and protect else \
                    self.check_text(str(op.get("text", "")), forbidden, exclude_id=lid)
                if reason:
                    entry["refused"] = reason
                else:
                    x["text"], x["revised"] = str(op["text"]).strip(), round_no
            elif kind == "add":
                tags = [t for t in (op.get("tags") or []) if t in CASE_TAGS] or ["any"]
                reason = "library full" if len(self.active()) >= self.conf["max_size"] else \
                    self.check_text(str(op.get("text", "")), forbidden)
                if reason:
                    entry["refused"] = reason
                else:
                    nid = f"L{self.next_id}"
                    self.next_id += 1
                    self.items.append({"id": nid, "name": "", "tags": tags, "text": str(op["text"]).strip(), "origin": "learned",
                                       "added": round_no, "uses": 0, "good": 0, "bad": 0, "status": "active"})
                    entry["id"] = nid
            else:
                entry["refused"] = "unknown op"
            log.append(entry)
        return log

    def library_text(self, round_no: int = 0) -> str:
        if not self.active():
            return "(no lessons yet)"
        fixed = lambda x: x["origin"] == "seed" and round_no <= self.conf["protect_seed_rounds"]  # noqa: E731
        return "\n".join(f"[{x['id']}]{' (fixed for now)' if fixed(x) else ''} applies when: {', '.join(x['tags'])} | "
                         f"{x['text']} | uses {x['uses']}, good {x['good']}, bad {x['bad']}" for x in self.active())


async def reflect(llm, lib: Library, cases_text: str, oracle: bool, seed: int | None = None, round_no: int = 0) -> dict:
    note = ("- \"truth\": whether the action was right, from the true KG (available in this run only)." if oracle else "")
    msgs = messages("curator_reflect", library=lib.library_text(round_no), cases=cases_text, feedback_note=note,
                    max_ops=lib.conf["max_ops_per_round"], tags=", ".join(CASE_TAGS))
    raw = await llm.chat(msgs, seed=seed)
    js = extract_json(raw) or {}
    ops = js.get("ops", [])
    return {"ops": ops if isinstance(ops, list) else [], "parse_ok": bool(js), "raw": raw}
