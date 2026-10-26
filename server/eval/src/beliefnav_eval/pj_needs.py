"""Model-drafted needs on the PJ map (S12.3, D-0203).

The resident model drafts requests with their intended places from the map
the need service serves: named-place requests for each public room (by code,
staff name, role), requests for each kind of need the seed affordances cover
(D-0207), requests to meet a teacher by research area (from the faculty
pages in the captions), and requests the building cannot satisfy (printing,
canteen), whose answer is the help desk. The intended places come from the
map, not from the model: a need's relevant places are those that offer its
affordance (or the named room and its other doors, or the rooms whose
caption names the area); its satisfying places are those also open at its
time (D-0206 hours).

The team marks each draft right or wrong on ``sheet.csv`` and corrects the
place where needed; until then the drafts are provisional labels.

Run from ``server/`` (vLLM service running):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.pj_needs --bundle MAP/bundle --out DIR
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config
from beliefnav_core.schemas import maps as m
from beliefnav_need.availability import within_hours
from beliefnav_need.cards import PlaceCard, cards
from beliefnav_need.hf import parse_list
from beliefnav_need.model import PromptTemplate
from beliefnav_need.vllm import VllmModel, VllmModelConfig

# (key, what the person needs, affordance or None for "not in the building",
# need class of the simulator's taxonomy).
NEED_GROUPS: tuple[tuple[str, str, str | None, str], ...] = (
    ("washroom", "a washroom or toilet", "washroom", "basic"),
    (
        "accessible_washroom",
        "an accessible washroom for a wheelchair user",
        "accessible washroom",
        "basic",
    ),
    ("water", "drinking water or a place to fill a bottle", "drinking water", "basic"),
    ("sit", "somewhere to sit down and wait", "seating", "basic"),
    ("lift", "a lift", "lift", "basic"),
    ("stairs", "the stairs", "stairs", "basic"),
    (
        "free_classroom",
        "an empty classroom to study in or to hold a short meeting",
        "free classroom",
        "academic_admin",
    ),
    ("computers", "a computer lab to use a computer", "computers", "academic_admin"),
    (
        "office",
        "the department office, to submit a form or ask about admissions or fees",
        "submit forms",
        "academic_admin",
    ),
    (
        "hod",
        "the head of a department",
        "meet the head of department",
        "academic_admin",
    ),
    (
        "seminar",
        "the seminar hall, for a talk or an event",
        "seminars",
        "academic_admin",
    ),
    (
        "placement",
        "placement statistics or placement news",
        "placement information",
        "academic_admin",
    ),
    (
        "notices",
        "a notice board, to check notices or announcements",
        "notices",
        "comfort",
    ),
    ("fire", "a fire extinguisher", "fire extinguisher", "medical_urgent"),
    ("print", "a printer, to print a document", None, "academic_admin"),
    ("photocopy", "a photocopy or xerox shop", None, "academic_admin"),
    ("first_aid", "first aid or a sick room", None, "medical_urgent"),
    ("canteen", "food, tea or the canteen", None, "comfort"),
    ("charge", "a place to charge a phone or laptop", None, "comfort"),
)

# Other doors of one room carry this suffix in their label.
OTHER_DOOR = re.compile(r",\s*(second|east) door$", re.IGNORECASE)
# Research areas follow the degree on a faculty page line.
AREAS = re.compile(r"Ph\.D,\s*([^;|]+)|M\.Tech(?: \(Ph\.D\))?,\s*([^;|]+)")


class PjNeedsConfig(Config):
    named_per_room: int = 3
    per_group: int = 12
    per_area: int = 3
    # Areas named on at least this many faculty pages, at most this many.
    area_min_rooms: int = 2
    max_areas: int = 20
    # Drafting wants variety; the service itself scores at temperature 0.
    temperature: float = 0.8
    max_tokens: int = 600
    concurrency: int = 8
    # Request times: weekdays in office hours, with this share outside them.
    off_hours_share: float = 0.2
    week_start: str = "2026-10-26"  # a Monday
    seed: int = 12
    # Ids of a second draw must not clash with the first set's (D-0222).
    id_prefix: str = "pj"


def base_label(label: str) -> str:
    return OTHER_DOOR.sub("", label).strip()


def areas_of(caption: str) -> list[str]:
    out = []
    for mt in AREAS.finditer(caption):
        text = mt.group(1) or mt.group(2) or ""
        out += [a.strip().lower() for a in text.split(",") if a.strip()]
    return out


def split_of(key: str) -> str:
    """One group's phrasings stay in one split (no leakage of wording)."""
    return "dev" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 else "cal"


def request_time(rng: np.random.Generator, cfg: PjNeedsConfig) -> datetime:
    if rng.random() < cfg.off_hours_share:
        day = int(rng.integers(0, 7))
        hour = float(rng.choice([7.5, 18.5, 20.0])) if day < 6 else 11.0
    else:
        day = int(rng.integers(0, 6))
        hour = float(rng.uniform(9.5, 16.5))
    return datetime.fromisoformat(cfg.week_start) + timedelta(days=day, hours=hour)


class Drafter:
    def __init__(self, model: VllmModel, cfg: PjNeedsConfig):
        self.model, self.cfg = model, cfg
        self.named = PromptTemplate.load("draft-named")
        self.need = PromptTemplate.load("draft-need")

    def _ask(self, messages: list[dict], n: int) -> list[str]:
        out = self.model._chat(
            messages, max_tokens=self.cfg.max_tokens, temperature=self.cfg.temperature
        )
        return parse_list(out["choices"][0]["message"]["content"], n)

    def named_place(self, place: PlaceCard) -> list[str]:
        n = self.cfg.named_per_room
        return self._ask(self.named.messages(place=place.describe(), n=n), n)

    def need_text(self, need: str, n: int) -> list[str]:
        return self._ask(self.need.messages(need=need, n=n), n)


def jobs(scene: m.SceneGraph, cfg: PjNeedsConfig) -> list[dict]:
    """What to draft: per job a prompt input, the intended places and labels."""
    places = cards(scene)
    by_base: dict[str, list[PlaceCard]] = {}
    for p in places:
        if p.kind == m.SceneKind.ROOM.value:
            by_base.setdefault(base_label(p.label), []).append(p)
    out = []
    for base, ps in sorted(by_base.items()):
        main = next((p for p in ps if p.label == base), ps[0])
        out.append(
            {
                "intent": f"room:{main.id}",
                "need_class": "named_place",
                "place": main,
                "relevant": [p.id for p in ps],
            }
        )
    for key, need, aff, cls in NEED_GROUPS:
        rel = [p.id for p in places if aff is not None and aff in p.affordances]
        out.append(
            {
                "intent": key,
                "need_class": cls,
                "need": need,
                "n": cfg.per_group,
                "relevant": rel,
            }
        )
    count: dict[str, list[str]] = {}
    for p in places:
        for a in set(areas_of(p.caption)):
            count.setdefault(a, []).append(p.id)
    common = sorted(
        (a for a, ids in count.items() if len(ids) >= cfg.area_min_rooms),
        key=lambda a: (-len(count[a]), a),
    )[: cfg.max_areas]
    for a in common:
        out.append(
            {
                "intent": f"area:{a}",
                "need_class": "academic_admin",
                "need": f"to talk to a teacher who works on {a}",
                "n": cfg.per_area,
                "relevant": sorted(count[a]),
            }
        )
    return out


def draft(scene: m.SceneGraph, drafter: Drafter, cfg: PjNeedsConfig) -> list[dict]:
    todo = jobs(scene, cfg)
    nodes = {n.id: n for n in scene.nodes}
    starts = [n.nav_node for n in scene.nodes if n.kind == m.SceneKind.POI]

    def run(job: dict) -> list[str]:
        if "place" in job:
            return drafter.named_place(job["place"])
        return drafter.need_text(job["need"], job["n"])

    with ThreadPoolExecutor(cfg.concurrency) as pool:
        texts = list(pool.map(run, todo))
    rng = np.random.default_rng(cfg.seed)
    rows = []
    for job, ts in zip(todo, texts, strict=True):
        for k, text in enumerate(dict.fromkeys(ts)):
            t = request_time(rng, cfg)
            rel = job["relevant"]
            named = job["need_class"] == "named_place"
            sat = [i for i in rel if named or within_hours(nodes[i], t)]
            start = starts[int(rng.integers(len(starts)))]
            rows.append(
                {
                    "need_id": f"{cfg.id_prefix}-{len(rows):04d}",
                    "text": text,
                    "intent": job["intent"],
                    "need_class": job["need_class"],
                    "split": split_of(job["intent"]),
                    "template": k,
                    "time_local": t.isoformat(),
                    "start_floor": nodes_floor(scene, start),
                    "start_node": start,
                    "relevant": rel,
                    "satisfying": sat,
                }
            )
    return rows


def nodes_floor(scene: m.SceneGraph, nav_node: str) -> int:
    return next(n.floor for n in scene.nodes if n.nav_node == nav_node)


def write_sheet(rows: list[dict], scene: m.SceneGraph, path: Path) -> None:
    lab = {n.id: n.label for n in scene.nodes}
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "need_id",
                "request",
                "kind",
                "intended places",
                "right? (y or n)",
                "correct place if n",
            ]
        )
        for r in rows:
            places = "; ".join(sorted({lab[i] for i in r["relevant"]})) or (
                "none in the building (help desk)"
            )
            w.writerow([r["need_id"], r["text"], r["intent"], places, "", ""])


def config_from(sets: list[str]) -> PjNeedsConfig:
    """The defaults with ``FIELD=VALUE`` overrides; an unknown field fails."""
    base = PjNeedsConfig().model_dump()
    over = dict(kv.split("=", 1) for kv in sets)
    unknown = set(over) - set(base)
    if unknown:
        raise ValueError(f"no PjNeedsConfig field {sorted(unknown)}")
    return PjNeedsConfig.model_validate({**base, **over})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    ap.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="override a PjNeedsConfig field, e.g. seed=13 (a further draw)",
    )
    a = ap.parse_args(argv)
    cfg = config_from(a.set)
    scene = m.SceneGraph.model_validate_json(
        (a.bundle / "scene_graph.json").read_text()
    )
    model = VllmModel(VllmModelConfig(timeout_s=180.0))
    rows = draft(scene, Drafter(model, cfg), cfg)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "drafts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    write_sheet(rows, scene, a.out / "sheet.csv")
    by = {}
    for r in rows:
        by[r["need_class"]] = by.get(r["need_class"], 0) + 1
    print(
        len(rows),
        "drafts",
        by,
        {s: sum(r["split"] == s for r in rows) for s in ("dev", "cal")},
    )
    if a.exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                a.exp_id,
                {"pj_needs": cfg, "vllm": model.cfg},
                extra={
                    "bundle": str(a.bundle),
                    "map_version": scene.map_version,
                    "templates": {
                        t: PromptTemplate.load(t).sha256
                        for t in ("draft-named", "draft-need")
                    },
                },
            ),
            a.out,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
