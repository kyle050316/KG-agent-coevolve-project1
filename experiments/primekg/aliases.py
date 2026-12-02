"""Disease aliases for the PrimeKG sandbox: KG name, Mondo name and EXACT synonyms, MeSH heading and entry
terms (via the CRC project's Mondo -> MeSH map). Used to find literature-stated facts (S) and to score claims
by disease identity instead of the exact KG name.

An alias is kept for text matching only if it is specific: at least 4 characters, not an inverted MeSH form
("abdomen, acute"), not a generic word, and not shared by two KG diseases (unless it is one disease's KG name).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

GENERIC = {"cancer", "cancers", "tumor", "tumors", "tumour", "neoplasm", "neoplasms", "disease", "diseases",
           "syndrome", "disorder", "disorders", "infection", "infections", "pain", "carcinoma", "lymphoma",
           "leukemia", "inflammation", "fever", "toxicity", "lesion", "lesions", "deficiency", "allergy",
           "poisoning", "injury", "injuries", "hypersensitivity", "shock", "seizures", "seizure", "edema"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


def mondo_ids(eid: str) -> set[str]:
    """Sandbox disease id (MONDO_5044 or a grouped MONDO_1200_1134) -> Mondo CURIEs."""
    return {f"MONDO:{int(x):07d}" for x in eid.replace("MONDO_", "").split("_") if x.isdigit()}


def load_mondo(path: Path):
    """is_a parents and names (name + EXACT synonyms) per Mondo CURIE."""
    parents, names = defaultdict(set), defaultdict(set)
    cur = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line == "[Term]":
            cur = None
        elif line.startswith("id: "):
            cur = line[4:] if line.startswith("id: MONDO:") else None
        elif cur and line.startswith("name: "):
            names[cur].add(norm(line[6:]))
        elif cur and line.startswith("synonym: ") and "EXACT" in line:
            m = re.match(r'synonym: "(.*?)"', line)
            if m:
                names[cur].add(norm(m.group(1)))
        elif cur and line.startswith("is_a: MONDO:"):
            parents[cur].add(line.split()[1])
    return parents, names


def near(a: set[str], b: set[str], parents, depth: int = 3) -> bool:
    """Mondo ancestor or descendant within ``depth`` is_a steps (either direction)."""
    def up(ids: set[str]) -> set[str]:
        seen, front = set(ids), set(ids)
        for _ in range(depth):
            front = {p for i in front for p in parents.get(i, ())} - seen
            seen |= front
        return seen
    return bool(up(a) & b) or bool(up(b) & a)


def build_aliases(xname: dict[str, str], src: Path, mondo_names) -> dict:
    """``xname``: sandbox disease id -> KG name. Returns {"aliases": {eid: [...]}, "mesh": {eid: [...]}}."""
    work = src / "work"
    dmap = json.loads((work / "disease_map.json").read_text())
    mesh_name = json.loads((work / "mesh_names.json").read_text())
    entry = defaultdict(set)
    for n, uis in json.loads((work / "disease_name2ui.json").read_text()).items():
        if len(uis) == 1:
            entry[uis[0]].add(norm(n))
    cand, mesh = {}, {}
    for eid, kgname in xname.items():
        names = {norm(kgname)}
        for cu in mondo_ids(eid):
            names |= mondo_names.get(cu, set())
        uis = dmap.get(eid.replace("MONDO_", ""), [])
        mesh[eid] = sorted(uis)
        for ui in uis:
            if ui in mesh_name:
                names.add(norm(mesh_name[ui]))
            names |= entry.get(ui, set())
        cand[eid] = names
    owners = defaultdict(set)
    for eid, names in cand.items():
        for n in names:
            owners[n].add(eid)
    kgn = {eid: norm(n) for eid, n in xname.items()}
    out = {}
    for eid, names in cand.items():
        keep = []
        for n in sorted(names):
            if n == kgn[eid]:
                keep.append(n)
            elif len(n) >= 4 and ", " not in n and n not in GENERIC and len(owners[n]) == 1:
                keep.append(n)
        out[eid] = keep
    return {"aliases": out, "mesh": mesh}


class DiseaseResolver:
    """Claimed disease name -> KG disease ids, by KG name or unambiguous alias (case-insensitive)."""

    def __init__(self, aliases: dict[str, list[str]], kg_names: dict[str, str]):
        self.idx = defaultdict(set)
        for eid, names in aliases.items():
            for n in names:
                self.idx[n].add(eid)
        for eid, n in kg_names.items():
            self.idx[norm(n)].add(eid)

    def __call__(self, name: str) -> set[str]:
        n = norm(name)
        if n in self.idx:
            return set(self.idx[n])
        n2 = re.sub(r"[^a-z0-9 ]", " ", n)
        n2 = re.sub(r"\s+", " ", n2).strip()
        return set(self.idx.get(n2, set()))
