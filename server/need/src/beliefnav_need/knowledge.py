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
