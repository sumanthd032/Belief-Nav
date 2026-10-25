"""Building knowledge for the need service (S12.3, docs/08 §8): opening
hours, access and seed affordances attached to scene nodes by rules.

A rules file per building (``server/need/configs/<building_id>.json``) names
the help desk and lists rules. A rule matches places by kind and by regular
expressions on the label and the caption, and sets what it names: ``hours``,
``access``, ``affordances`` (added to those already there). Every matching
rule applies, in file order, so a later rule can refine an earlier one.
Rule-set affordances are seeds for Map Studio's review (S12.2): the places
they touch stay unverified.

Applied to a map as a Studio draft by ``python -m beliefnav_api.knowledge``.
"""

from __future__ import annotations

import itertools
import math
import re
from pathlib import Path

from pydantic import Field

from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema


class Match(Schema):
    kinds: list[m.SceneKind] = Field(default_factory=list)
    label: str | None = None
    caption: str | None = None
    exclude_label: str | None = None

    def hits(self, n: m.SceneNode) -> bool:
        if self.kinds and n.kind not in self.kinds:
            return False
        if self.label and not re.search(self.label, n.label, re.IGNORECASE):
            return False
        if self.caption and not re.search(self.caption, n.caption, re.IGNORECASE):
            return False
        return not (self.exclude_label and re.search(self.exclude_label, n.label, re.I))


class Rule(Schema):
    name: str
    match: Match
    hours: list[m.OpeningHours] | None = None
    access: m.Access | None = None
    affordances: list[str] = Field(default_factory=list)


class KnowledgeRules(Schema):
    building_id: str
    help_desk: str = Field(description="scene node id of the help desk")
    source: str = ""
    rules: list[Rule]

    @classmethod
    def load(cls, path: Path | str) -> KnowledgeRules:
        return cls.model_validate_json(Path(path).read_text())


def apply(scene: m.SceneGraph, rules: KnowledgeRules) -> tuple[m.SceneGraph, dict]:
    """The scene with the rules applied, and per rule the nodes it touched."""
    if rules.building_id != scene.building_id:
        raise ValueError("the rules are for another building")
    if rules.help_desk not in {n.id for n in scene.nodes}:
        raise ValueError(f"no help desk {rules.help_desk} in the scene graph")
    touched: dict[str, list[str]] = {r.name: [] for r in rules.rules}
    nodes = []
    for n in scene.nodes:
        k = n.knowledge
        aff = list(n.affordances)
        for r in rules.rules:
            if not r.match.hits(n):
                continue
            touched[r.name].append(n.id)
            upd = {}
            if r.hours is not None:
                upd["hours"] = r.hours
            if r.access is not None:
                upd["access"] = r.access
            if upd:
                k = k.model_copy(update=upd)
            aff += [a for a in r.affordances if a not in aff]
        nodes.append(n.model_copy(update={"knowledge": k, "affordances": aff}))
    return scene.model_copy(update={"nodes": nodes}), touched


def kind_key(label: str) -> str:
    """A label without numbers, case and punctuation: "Drinking water 507"
    and "Drinking water" are one kind; so are "Shoe racks" and "Shoe rack"."""
    words = re.sub(r"[^a-z ]", " ", re.sub(r"\d+", " ", label.lower())).split()
    return " ".join(w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words)


def merge_duplicates(
    scene: m.SceneGraph, radius_m: float, never: tuple[str, ...]
) -> tuple[m.SceneGraph, list[tuple[str, list[str]]]]:
    """Points of interest of one kind (equal kind keys, or one inside the
    other) within ``radius_m`` on one floor, joined transitively, become one:
    the scan tap (``s_n*``) is kept over a proposal, then the longer name;
    the others' labels, aliases and affordances join it. Rooms, and labels in
    ``never``, are left alone."""
    pois = [
        n
        for n in scene.nodes
        if n.kind == m.SceneKind.POI and kind_key(n.label) not in never
    ]
    group = {n.id: n.id for n in pois}

    def root(i: str) -> str:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for a, b in itertools.combinations(pois, 2):
        ka, kb = kind_key(a.label), kind_key(b.label)
        same_kind = ka == kb or ka in kb or kb in ka
        d = math.dist((a.xyz[0], a.xyz[2]), (b.xyz[0], b.xyz[2]))
        if a.floor == b.floor and same_kind and d <= radius_m:
            group[root(a.id)] = root(b.id)
    clusters: dict[str, list[m.SceneNode]] = {}
    for n in pois:
        clusters.setdefault(root(n.id), []).append(n)
    replace: dict[str, m.SceneNode] = {}
    gone: set[str] = set()
    merged = []
    for members in clusters.values():
        if len(members) < 2:
            continue
        keep = max(
            members,
            key=lambda n: (n.id.startswith("s_n"), len(kind_key(n.label)), n.n_obs),
        )
        others = [n for n in members if n is not keep]
        aliases = list(keep.aliases)
        for n in others:
            for a in (n.label, *n.aliases):
                if a != keep.label and a not in aliases:
                    aliases.append(a)
        aff = list(keep.affordances)
        aff += [a for n in others for a in n.affordances if a not in aff]
        caption = keep.caption or next((n.caption for n in others if n.caption), "")
        replace[keep.id] = keep.model_copy(
            update={"aliases": aliases, "affordances": aff, "caption": caption}
        )
        gone |= {n.id for n in others}
        merged.append((keep.id, sorted(n.id for n in others)))
    nodes = [replace.get(n.id, n) for n in scene.nodes if n.id not in gone]
    return scene.model_copy(update={"nodes": nodes}), merged
