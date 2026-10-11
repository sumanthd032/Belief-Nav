"""Synthetic need world for Step 3 (S3.1): places, objects, timetables and needs.

Built on the worst-case PJ building. It adds everyday objects and services
(printers, a copy counter, water dispensers, benches, a charging station,
first-aid kits, notice boards), weekly timetables for classrooms and labs,
and a generator of needs with every place that satisfies them at a given
local time. Clearly synthetic: real needs come from the formative study
(Step 6) and NeedQA (Step 13).

Splits are by phrasing template (docs/07 §9, data hygiene): a template's
needs never appear in two splits.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np

from beliefnav_core.config.base import Config
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema
from beliefnav_need.availability import Slot, Timetable, is_available
from beliefnav_sim import pj_building as pj
from beliefnav_sim.bundle import UPDATED, WEEKDAYS, WEEKDAYS_SAT

IST = timezone(timedelta(hours=5, minutes=30))
WEEK_START = datetime(2026, 10, 12, tzinfo=IST)
NEED_CLASSES = ("basic", "academic_admin", "medical_urgent", "comfort", "named_place")
SPLITS = ("train", "cal1", "cal2", "test")


class NeedWorldConfig(Config):
    """Ground-truth parameters of the synthetic world (not known to the service)."""

    seed: int = 20261011
    timetable_busy_prob: float = 0.6
    # Every place is out of order now and then (a broken printer, a locked
    # room): alternating up and down periods with exponential lengths, so
    # that the long-run share of up time equals the place's prior.
    outage_mean_h: float = 3.0
    default_prior: float = 0.95
    named_share: float = 0.15


@dataclass(frozen=True)
class Intent:
    name: str
    need_class: str
    affordance: str
    templates: tuple[str, ...]


INTENTS: tuple[Intent, ...] = (
    Intent(
        "drink_water",
        "basic",
        "drinking water",
        (
            "Where can I get drinking water?",
            "I am thirsty",
            "I need to refill my water bottle",
            "Is there a water dispenser nearby?",
            "where can i drink some water",
            "Need water please",
            "My bottle is empty, where is water?",
            "Any water cooler on this floor?",
        ),
    ),
    Intent(
        "washroom",
        "basic",
        "washroom",
        (
            "Where is the washroom?",
            "I need to use the toilet",
            "restroom please",
            "Where are the toilets?",
            "I need the loo",
            "washroom nearest to me",
            "Where can I wash my hands?",
            "Is there a restroom here?",
        ),
    ),
    Intent(
        "sit_down",
        "basic",
        "seating",
        (
            "I need to sit down for a while",
            "Where can I sit and wait?",
            "Is there a bench nearby?",
            "I am tired, any place to sit?",
            "somewhere to sit",
            "I want to rest my legs",
            "Seating area please",
            "Where can I wait for my friend?",
        ),
    ),
    Intent(
        "print",
        "academic_admin",
        "print",
        (
            "I need to print my assignment",
            "Where can I take a printout?",
            "printer",
            "I want to print a few pages",
            "I need a hard copy of my report",
            "where do I print my lab record",
            "Print shop on campus?",
            "Need to print before class",
        ),
    ),
    Intent(
        "photocopy",
        "academic_admin",
        "photocopy",
        (
            "I need to photocopy my notes",
            "Where is the xerox?",
            "I want copies of this document",
            "photocopy counter",
            "Need two copies of my ID card",
            "Where can I get a Xerox done?",
            "copy these pages",
            "I have to make photocopies",
        ),
    ),
    Intent(
        "submit_form",
        "academic_admin",
        "submit forms",
        (
            "Where do I submit this form?",
            "I need to hand in my scholarship form",
            "submit leave letter",
            "Where is the department office?",
            "I have to get a document signed",
            "office for forms",
            "Where do I give my application?",
            "I need a bonafide certificate",
        ),
    ),
    Intent(
        "free_classroom",
        "academic_admin",
        "free classroom",
        (
            "Is there an empty classroom to study?",
            "I need a free room for a group discussion",
            "Which classroom is free now?",
            "empty class to sit",
            "Find me an unused classroom",
            "We need a room for project work",
            "free class",
            "Where can our team meet right now?",
        ),
    ),
    Intent(
        "use_computer",
        "academic_admin",
        "computers",
        (
            "I need to use a computer",
            "Where can I check my email on a PC?",
            "lab with free systems",
            "I want to run my code on a lab machine",
            "computer lab",
            "Any free desktop to use?",
            "I need a PC for my test",
            "Where are the computers?",
        ),
    ),
    Intent(
        "first_aid",
        "medical_urgent",
        "first aid",
        (
            "I cut my finger, where is first aid?",
            "first aid kit",
            "Someone fainted, I need help",
            "I need a bandage",
            "I am feeling dizzy",
            "medical help please",
            "Where is the first aid box?",
            "I hurt my knee",
        ),
    ),
    Intent(
        "charge_phone",
        "comfort",
        "charging",
        (
            "My phone is dying",
            "Where can I charge my phone?",
            "charging point",
            "I need to charge my laptop",
            "battery low, need a socket",
            "Is there a power outlet?",
            "phone charger place",
            "Where can I plug in?",
        ),
    ),
    Intent(
        "quiet_study",
        "comfort",
        "quiet",
        (
            "I need a quiet place to study",
            "somewhere calm to read",
            "Where can I study without noise?",
            "quiet corner",
            "I want to revise for my exam in peace",
            "silent study area",
            "A calm spot to read my notes",
            "Where can I concentrate?",
        ),
    ),
    Intent(
        "exam_notices",
        "comfort",
        "exam schedule",
        (
            "Where can I see the exam timetable?",
            "notice board",
            "I want to check the exam schedule",
            "Where are circulars posted?",
            "exam dates notice",
            "Where is the notice board on this floor?",
            "I need to see the timetable",
            "Any notices about the internals?",
        ),
    ),
)


@dataclass(frozen=True)
class Place:
    """A place or object the need service can recommend."""

    node: m.SceneNode
    affordances: frozenset[str]


@dataclass
class NeedWorld:
    scene: m.SceneGraph
    nav: m.NavGraph
    timetables: dict[str, Timetable]
    places: dict[str, Place]
    help_desk: str
    # Down periods per place, as (start, end) hours since WEEK_START.
    outages: dict[str, list[tuple[float, float]]]
    cfg: NeedWorldConfig

    def available(self, place_id: str, t: datetime) -> bool:
        """Open at local time ``t`` (hours), and for timetabled rooms, free."""
        return is_available(self.places[place_id].node, self.timetables, t)

    def working(self, place_id: str, t: datetime) -> bool:
        """Not in one of the place's down periods (hidden from the service)."""
        h = (t - WEEK_START).total_seconds() / 3600.0
        return not any(a <= h < b for a, b in self.outages.get(place_id, ()))

    def prior(self, place_id: str) -> float:
        p = self.places[place_id].node.knowledge.availability_prior
        return self.cfg.default_prior if p is None else p

    def relevant(self, intent: Intent) -> list[str]:
        """Places of the right kind, whatever the time."""
        return sorted(
            pid for pid, p in self.places.items() if intent.affordance in p.affordances
        )

    def satisfying(self, intent: Intent, t: datetime) -> list[str]:
        """Places of the right kind that are open, free and working at ``t``."""
        return [
            pid
            for pid in self.relevant(intent)
            if self.available(pid, t) and self.working(pid, t)
        ]


def _obj(
    pid: str,
    floor: int,
    xyz,
    nav: str,
    label: str,
    aliases,
    affordances,
    hours=None,
    prior=None,
    services=(),
):
    return m.SceneNode(
        id=pid,
        kind=m.SceneKind.OBJECT,
        parent=f"F{floor}",
        floor=floor,
        xyz=list(xyz),
        nav_node=nav,
        label=label,
        aliases=list(aliases),
        caption=f"{label}.",
        affordances=list(affordances),
        knowledge=m.Knowledge(
            hours=hours, services=list(services), availability_prior=prior
        ),
        verified=True,
        verified_by="generator",
        updated_at=UPDATED,
    )


def _hours(days, open_, close):
    return [m.OpeningHours(days=days, open=open_, close=close)]


def _place_rng(seed: int, key: str) -> np.random.Generator:
    h = int(hashlib.sha256(f"{seed}/{key}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng(h)


def _outages(
    prior: float, mean_down_h: float, rng: np.random.Generator
) -> list[tuple[float, float]]:
    """Down periods over one week of an alternating renewal process."""
    if prior >= 1.0:
        return []
    mean_up = mean_down_h * prior / (1.0 - prior)
    week = 7 * 24.0
    t = 0.0
    up = rng.random() < prior
    out = []
    while t < week:
        length = rng.exponential(mean_up if up else mean_down_h)
        if not up:
            out.append((t, min(t + length, week)))
        t += length
        up = not up
    return out


def _timetables(
    spec: pj.PjBlockSpec, rooms: list[m.SceneNode], seed: int, busy: float
) -> dict[str, Timetable]:
    """One-hour periods 09:00 to 16:00, Monday to Saturday."""
    out = {}
    for r in rooms:
        tid = r.knowledge.timetable_id
        if not tid:
            continue
        rng = _place_rng(seed, tid)
        slots = []
        for day in WEEKDAYS_SAT:
            for hour in range(9, 16):
                if rng.random() < busy:
                    activity = "lab session" if r.label.startswith("LAB") else "lecture"
                    slots.append(
                        Slot(
                            day=day,
                            start=f"{hour:02d}:00",
                            end=f"{hour + 1:02d}:00",
                            activity=activity,
                        )
                    )
        out[tid] = Timetable(id=tid, slots=slots)
    return out


def build(cfg: NeedWorldConfig | None = None) -> NeedWorld:
    """The need world on the worst-case PJ building."""
    cfg = cfg or NeedWorldConfig()
    seed = cfg.seed
    spec = pj.WORST
    b = pj.build(spec)
    base = [n for n in b.scene.nodes if n.kind is not m.SceneKind.FLOOR]
    nodes = list(b.scene.nodes)
    objects: list[m.SceneNode] = []
    for f in spec.floors:
        y = pj.floor_y(spec, f)
        objects += [
            _obj(
                f"F{f}-O-WATER",
                f,
                (43.5, y, -1.6),
                f"F{f}-N-WASH",
                "Water dispenser",
                ["water cooler", "drinking water"],
                ["drinking water", "refill bottle"],
                prior=0.85,
            ),
            _obj(
                f"F{f}-O-BENCH",
                f,
                (24.0, y, 19.3),
                pj.corridor_node_id(spec, f, 24.0, 18.0),
                "Corridor bench",
                ["bench", "seats"],
                ["seating", "wait"],
                prior=0.9,
            ),
            _obj(
                f"F{f}-O-NOTICE",
                f,
                (1.5, y, -1.3),
                pj.corridor_node_id(spec, f, 0.0, 0.0),
                "Notice board",
                ["circulars", "exam notices"],
                ["exam schedule", "notices"],
                prior=1.0,
            ),
            _obj(
                f"F{f}-O-FIRSTAID",
                f,
                (30.0, y, 13.0),
                f"F{f}-D-OFFICE",
                "First-aid kit in the office",
                ["first aid box"],
                ["first aid", "bandage"],
                hours=_hours(WEEKDAYS_SAT, "09:00", "17:00"),
                prior=0.95,
            ),
        ]
    objects += [
        _obj(
            "F4-O-COPY",
            4,
            (39.0, 14.4, -2.5),
            "F4-E-N",
            "Print and copy counter",
            ["xerox", "printout shop"],
            ["print", "photocopy", "scan"],
            hours=_hours(WEEKDAYS_SAT, "08:30", "17:30"),
            prior=0.9,
            services=["printing", "photocopy"],
        ),
        _obj(
            "F5-O-PRINTER-OFFICE",
            5,
            (30.0, 18.0, 13.5),
            "F5-D-OFFICE",
            "Office printer",
            ["department printer"],
            ["print"],
            hours=_hours(WEEKDAYS, "09:00", "17:00"),
            prior=0.7,
            services=["printing"],
        ),
        _obj(
            "F5-O-CHARGE",
            5,
            (42.0, 18.0, -5.0),
            "F5-LIFT",
            "Charging station",
            ["phone charging", "power sockets"],
            ["charging"],
            prior=0.8,
        ),
        _obj(
            "F6-O-READING",
            6,
            (36.0, 21.6, 19.5),
            pj.corridor_node_id(spec, 6, 36.0, 18.0),
            "Reading corner",
            ["study corner", "quiet area"],
            ["quiet", "study", "seating", "charging"],
            hours=_hours(WEEKDAYS_SAT, "08:00", "19:00"),
            prior=0.9,
        ),
    ]
    places: dict[str, Place] = {}
    floors = [n for n in nodes if n.kind is m.SceneKind.FLOOR]
    for n in base + objects:
        aff = set(n.affordances)
        if n.kind is m.SceneKind.ROOM and n.label.startswith("CR"):
            aff |= {"free classroom"}
        if n.kind is m.SceneKind.ROOM and n.label.startswith("LAB"):
            aff |= {"computers", "print", "charging"}
        if n.kind is m.SceneKind.ROOM and n.id.endswith("-R-OFFICE"):
            aff |= {"submit forms", "first aid"}
        if n.id.endswith("-P-WASH"):
            aff |= {"washroom"}
        # The scene graph carries the affordances, so the need service sees
        # exactly what the generator used.
        node = n.model_copy(update={"affordances": sorted(aff)})
        places[n.id] = Place(node, frozenset(aff))
    scene = m.SceneGraph(
        schema_version=b.scene.schema_version,
        building_id=b.scene.building_id,
        map_version=b.scene.map_version,
        nodes=floors + [p.node for p in places.values()],
    )
    timetables = _timetables(
        spec,
        [n for n in base if n.kind is m.SceneKind.ROOM],
        seed,
        cfg.timetable_busy_prob,
    )
    outages = {}
    for pid, p in places.items():
        prior = p.node.knowledge.availability_prior
        prior = cfg.default_prior if prior is None else prior
        outages[pid] = _outages(
            prior, cfg.outage_mean_h, _place_rng(seed, "down/" + pid)
        )
    return NeedWorld(
        scene=scene,
        nav=b.nav,
        timetables=timetables,
        places=places,
        help_desk="F5-R-OFFICE",
        outages=outages,
        cfg=cfg,
    )


class Need(Schema):
    need_id: str
    text: str
    intent: str
    need_class: str
    split: str
    template: int
    time_local: datetime
    start_floor: int
    start_node: str
    # Places of the right kind whatever the time, and those also open and free.
    relevant: list[str]
    satisfying: list[str]


def _named_intents(world: NeedWorld) -> list[tuple[str, str, tuple[str, ...]]]:
    """(place id, label, phrasings) for named-place needs."""
    out = []
    for pid, p in world.places.items():
        n = p.node
        if n.kind is not m.SceneKind.ROOM:
            continue
        lab = n.label
        out.append(
            (
                pid,
                lab,
                (
                    f"Take me to {lab}",
                    f"Where is {lab}?",
                    f"I need to go to {lab}",
                    f"{lab} please",
                    f"How do I get to {lab}?",
                    f"find {lab}",
                    f"Directions to {lab}",
                    f"{lab} on floor {n.floor}",
                ),
            )
        )
    return out


def split_of(template: int) -> str:
    """Templates 0-2 train, 3-4 cal1, 5 cal2, 6-7 test."""
    return ("train", "train", "train", "cal1", "cal1", "cal2", "test", "test")[
        template % 8
    ]


PREFIXES = ("", "", "", "Hi, ", "Excuse me, ", "Sorry, ")
SUFFIXES = ("", "", "", " please", " now", " quickly")
LOWERCASE_SHARE = 0.2


def _surface(text: str, rng: np.random.Generator) -> str:
    """Small surface variation, so that no two needs share an exact string."""
    pre = PREFIXES[int(rng.integers(len(PREFIXES)))]
    suf = SUFFIXES[int(rng.integers(len(SUFFIXES)))]
    if suf.strip() and suf.strip() in re.findall(r"[a-z]+", text.lower()):
        suf = ""
    keep_case = text.startswith("I ") or text[:2].isupper()
    core = text[0].lower() + text[1:] if pre and not keep_case else text
    if suf and core[-1] in "?.!":
        core = core[:-1] + suf + core[-1]
    else:
        core += suf
    out = pre + core
    return out.lower() if rng.random() < LOWERCASE_SHARE else out


def generate(world: NeedWorld, n: int, seed: int) -> list[Need]:
    """``n`` needs with context times in working hours (Mon to Sat, 08:30 to 18:30)."""
    rng = np.random.default_rng(seed)
    named = _named_intents(world)
    n_corridor = len(pj.corridor_points(pj.WORST))
    out = []
    monday = WEEK_START
    for i in range(n):
        day = int(rng.integers(0, 6))
        minutes = int(rng.integers(8 * 60 + 30, 18 * 60 + 30))
        t = monday + timedelta(days=day, minutes=minutes)
        floor = int(rng.choice(pj.WORST.floors))
        start = f"F{floor}-C-{int(rng.integers(0, n_corridor)):02d}"
        k = int(rng.integers(0, 8))
        if rng.random() < world.cfg.named_share:
            pid, _, phrasings = named[int(rng.integers(len(named)))]
            out.append(
                Need(
                    need_id=f"n{seed}-{i:05d}",
                    text=_surface(phrasings[k], rng),
                    intent="named_place",
                    need_class="named_place",
                    split=split_of(k),
                    template=k,
                    time_local=t,
                    start_floor=floor,
                    start_node=start,
                    relevant=[pid],
                    satisfying=[pid],
                )
            )
            continue
        intent = INTENTS[int(rng.integers(len(INTENTS)))]
        out.append(
            Need(
                need_id=f"n{seed}-{i:05d}",
                text=_surface(intent.templates[k], rng),
                intent=intent.name,
                need_class=intent.need_class,
                split=split_of(k),
                template=k,
                time_local=t,
                start_floor=floor,
                start_node=start,
                relevant=world.relevant(intent),
                satisfying=world.satisfying(intent, t),
            )
        )
    return out


def resplit(needs: list[Need], seed: int) -> list[Need]:
    """Reassign templates to splits at random, per intent, keeping the shares
    of ``split_of`` (3 train, 2 cal1, 1 cal2, 2 test of 8)."""
    rng = np.random.default_rng(seed)
    perm = {}
    for intent in sorted({n.intent for n in needs}):
        perm[intent] = rng.permutation(8)
    return [
        n.model_copy(update={"split": split_of(int(perm[n.intent][n.template]))})
        for n in needs
    ]
