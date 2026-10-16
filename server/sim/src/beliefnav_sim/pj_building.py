"""Synthetic PJ-block-like building: floors 4 to 6 of a 7-floor block.

Follows the team's floor sketch (D-0061). Each floor is a double loop:
three horizontal corridors (top, middle, bottom) joined by two vertical
corridors. Classrooms line the top and bottom corridors, labs sit at the four
outer corners and face the vertical corridors, and two central blocks hold
the lecturers' cabins, with the department office on the middle corridor.
The floor is close to symmetric under a half turn about its centre, so a view
on one side looks like the view on the other side: look-alikes within a floor
as well as across floors. Large wall murals differ per floor and break the
symmetry where they are in view.

Two cases: ``worst`` has LAB 1 to LAB 5 on every floor; ``mild`` has them
only on floor 5, with classrooms CR f11 to f15 in their place elsewhere.
Assumptions not yet confirmed: a 60 m by 36 m floor, floor height 3.6 m,
ground floor numbered 0, the lift at the north entry and stairs at the west,
east and south entries. Cabin names and mural titles are invented, never
real staff or artwork (floor 5's "DATA" mural is seen in the team's video).

Map frame M (+y up, floor f at y = 3.6 f), x east, z south; corridor nodes
every 3 m. Run from ``server/``:  uv run python -m beliefnav_sim.pj_building
"""

from __future__ import annotations

import argparse
import hashlib
import math
from dataclasses import dataclass
from itertools import combinations, pairwise
from pathlib import Path

import numpy as np

from beliefnav_core.config import ActiveConfig, Config, RoutingConfig
from beliefnav_core.paths import fixtures_dir
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_core.text import normalise_text
from beliefnav_sim.bundle import (
    UPDATED,
    WEEKDAYS,
    WEEKDAYS_SAT,
    Building,
    Landmark,
    legibility_m,
    render,
    view_signatures,
)

_NAME_TEXT = (
    "ALPHA BRAVO CHARLIE DELTA ECHO FOXTROT GOLF HOTEL INDIA JULIETT KILO LIMA "
    "MIKE NOVEMBER OSCAR PAPA QUEBEC ROMEO SIERRA TANGO UNIFORM VICTOR WHISKEY "
    "XRAY YANKEE ZULU ASTER BIRCH CEDAR DAHLIA ELM FERN HAZEL IRIS JUNIPER LAUREL"
)
_NAMES = _NAME_TEXT.split()
CABINS_PER_FLOOR = 12
CABIN_NAMES = {
    f: _NAMES[i * CABINS_PER_FLOOR : (i + 1) * CABINS_PER_FLOOR]
    for i, f in enumerate((4, 5, 6))
}
# Invented mural titles, three per floor; floor 5's first is the team's "DATA".
MURALS = {
    4: ("SOLAR GRID", "BRIDGES", "ROBOT ARM"),
    5: ("DATA", "NETWORKS", "AI FOR GOOD"),
    6: ("SPACE", "OCEANS", "GENOMES"),
}


class PjBlockSpec(Config):
    """Every number of the synthetic PJ block. Its hash names the map version."""

    building_id: str = "pj_sim_worst"
    labs_on_every_floor: bool = True
    floors: tuple[int, ...] = (4, 5, 6)
    ise_floor: int = 5
    floor_height_m: float = 3.6
    width_m: float = 60.0
    depth_m: float = 36.0
    node_spacing_m: float = 3.0
    horizontal_z_m: tuple[float, ...] = (0.0, 18.0, 36.0)
    vertical_x_m: tuple[float, ...] = (15.0, 45.0)
    # Doors, as positions along their corridor. Classrooms: north side of the
    # top corridor, south side of the bottom one (the half-turn images).
    top_classroom_x_m: tuple[float, ...] = (6, 15, 24, 33, 51)
    bottom_classroom_x_m: tuple[float, ...] = (54, 45, 36, 27, 9)
    # Labs on the outer side of the vertical corridors: (corridor, z).
    lab_doors: tuple[tuple[int, float], ...] = (
        (0, 9),
        (1, 9),
        (0, 27),
        (1, 27),
        (0, 33),
    )
    # Cabins on the inner side of the vertical corridors and on the inner
    # side of the top and bottom corridors.
    cabin_vertical_z_m: tuple[float, ...] = (6, 12, 24, 30)
    cabin_horizontal_x_m: tuple[float, ...] = (24, 36)
    office_x_m: float = 30.0
    north_entry_x_m: float = 42.0
    south_entry_x_m: float = 18.0
    washroom_x_m: float = 45.0
    door_offset_m: float = 1.5
    room_depth_m: float = 3.5
    corridor_width_m: float = 2.6
    door_width_m: float = 1.0
    entry_offset_m: float = 3.0
    lift_offset_m: float = 2.5
    stairs_length_m: float = 7.0
    eye_height_m: float = 1.4
    plate_height_m: float = 1.6
    sign_height_m: float = 2.2
    mural_height_m: float = 1.8
    plate_char_m: float = 0.025
    cabin_char_m: float = 0.02
    lab_char_m: float = 0.04
    sign_char_m: float = 0.06
    exit_char_m: float = 0.08
    mural_char_m: float = 0.2
    mural_range_m: float = 25.0
    # Base descriptors have norm about sqrt(descriptor_dim) = 4.
    mural_weight: float = 5.0
    legibility_focal_px: float = 1500.0
    camera_half_fov_deg: float = 30.0
    descriptor_dim: int = 16
    floor_noise: float = 0.15
    # Local differences between a place and its half-turn twin (bins, racks).
    place_noise: float = 0.3
    alias_distance_m: float = 10.0
    # Wi-Fi: access points per floor, log-distance path loss.
    ap_xz_m: tuple[tuple[float, float], ...] = (
        (7.5, 0.0),
        (52.5, 0.0),
        (27.0, 18.0),
        (7.5, 36.0),
        (52.5, 36.0),
    )
    ap_height_m: float = 2.8
    ap_p0_dbm: float = -35.0
    ap_path_loss_exp: float = 2.7
    ap_floor_atten_db: float = 15.0
    ap_detect_dbm: float = -90.0
    ap_shadow_sd_db: float = 4.0
    # Mapping-time error of a fingerprint mean.
    wifi_map_noise_db: float = 2.0
    wifi_samples: int = 30
    max_aps_per_place: int = 20
    # Phone-side likelihood parameters shipped in calibration_client.json.
    ocr_eps_read: float = 0.05
    ocr_eps_mis: float = 0.05
    wifi_tau_db: float = 6.0
    floor_answer_reliability: float = 0.95
    seed: int = 20261011


WORST = PjBlockSpec()
MILD = PjBlockSpec(building_id="pj_sim_mild", labs_on_every_floor=False)
CASES = {"worst": WORST, "mild": MILD}


def floor_y(spec: PjBlockSpec, floor: int) -> float:
    return floor * spec.floor_height_m


def centre(spec: PjBlockSpec) -> tuple[float, float]:
    """Centre of the half-turn symmetry, in (x, z)."""
    return spec.width_m / 2.0, spec.depth_m / 2.0


def corridor_points(spec: PjBlockSpec) -> list[tuple[float, float]]:
    """Corridor node positions (x, z) in id order: the horizontal corridors
    from west to east, then the vertical corridors from north to south
    (their crossings belong to the horizontal corridors)."""
    step = spec.node_spacing_m
    xs = [k * step for k in range(round(spec.width_m / step) + 1)]
    zs = [k * step for k in range(round(spec.depth_m / step) + 1)]
    pts = [(x, z) for z in spec.horizontal_z_m for x in xs]
    pts += [
        (x, z) for x in spec.vertical_x_m for z in zs if z not in spec.horizontal_z_m
    ]
    return pts


def corridor_node_id(spec: PjBlockSpec, floor: int, x: float, z: float) -> str:
    k = corridor_points(spec).index((x, z))
    return f"F{floor}-C-{k:02d}"


@dataclass(frozen=True)
class Room:
    key: str  # unique per floor, used in ids
    label: str  # text on the plate
    kind: str  # "classroom", "cabin", "lab", "office"
    attach: tuple[float, float]  # corridor point (x, z) the door opens onto
    normal: tuple[float, float]  # from the corridor into the room
    char_m: float


def rooms(spec: PjBlockSpec, f: int) -> list[Room]:
    north, south, west, east = (0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)
    top, _, bottom = spec.horizontal_z_m
    left, right = spec.vertical_x_m
    out = []
    xs = [(x, top, north) for x in spec.top_classroom_x_m]
    xs += [(x, bottom, south) for x in spec.bottom_classroom_x_m]
    for i, (x, z, nrm) in enumerate(xs):
        out.append(
            Room(
                f"CR{f}{i + 1:02d}",
                f"CR {f}{i + 1:02d}",
                "classroom",
                (x, z),
                nrm,
                spec.plate_char_m,
            )
        )
    labs_here = spec.labs_on_every_floor or f == spec.ise_floor
    for i, (side, z) in enumerate(spec.lab_doors):
        x = spec.vertical_x_m[side]
        nrm = west if side == 0 else east
        if labs_here:
            out.append(
                Room(f"LAB{i + 1}", f"LAB {i + 1}", "lab", (x, z), nrm, spec.lab_char_m)
            )
        else:
            n = len(xs) + i + 1
            out.append(
                Room(
                    f"CR{f}{n:02d}",
                    f"CR {f}{n:02d}",
                    "classroom",
                    (x, z),
                    nrm,
                    spec.plate_char_m,
                )
            )
    spots = [(left, z, east) for z in spec.cabin_vertical_z_m]
    spots += [(right, z, west) for z in spec.cabin_vertical_z_m]
    spots += [(x, top, south) for x in spec.cabin_horizontal_x_m]
    spots += [(x, bottom, north) for x in spec.cabin_horizontal_x_m]
    for i, ((x, z, nrm), name) in enumerate(zip(spots, CABIN_NAMES[f], strict=True)):
        out.append(
            Room(f"CAB{i + 1}", f"DR. {name}", "cabin", (x, z), nrm, spec.cabin_char_m)
        )
    office = "ISE DEPARTMENT OFFICE" if f == spec.ise_floor else "DEPARTMENT OFFICE"
    out.append(
        Room(
            "OFFICE",
            office,
            "office",
            (spec.office_x_m, spec.horizontal_z_m[1]),
            north,
            0.04,
        )
    )
    return out


def _at(spec: PjBlockSpec, f: int, x: float, z: float, up: float = 0.0) -> list[float]:
    return [x, floor_y(spec, f) + up, z]


def _nav_graph(spec: PjBlockSpec, version: str) -> m.NavGraph:
    routing = RoutingConfig()
    nodes: list[m.NavNode] = []
    edges: list[m.NavEdge] = []

    def edge(u: m.NavNode, v: m.NavNode, kind=m.EdgeKind.WALK, **kw) -> None:
        length = kw.pop("length_m", float(np.linalg.norm(np.subtract(u.xyz, v.xyz))))
        edges.append(
            m.NavEdge(
                id=f"E-{u.id}-{v.id}",
                u=u.id,
                v=v.id,
                length_m=round(length, 6),
                accessible=kw.pop("accessible", True),
                width_m=kw.pop("width_m", spec.corridor_width_m),
                floor_change=v.floor - u.floor,
                kind=kind,
                L_mean=kw.pop("L_mean", 0.7),
            )
        )

    top, mid, bottom = spec.horizontal_z_m
    lifts: dict[int, m.NavNode] = {}
    stairs: dict[str, dict[int, m.NavNode]] = {"W": {}, "E": {}, "S": {}}
    for f in spec.floors:
        grid: dict[tuple[float, float], m.NavNode] = {}
        for k, (x, z) in enumerate(corridor_points(spec)):
            crossing = x in spec.vertical_x_m and z in spec.horizontal_z_m
            grid[(x, z)] = m.NavNode(
                id=f"F{f}-C-{k:02d}",
                floor=f,
                xyz=_at(spec, f, x, z),
                kind=m.NavNodeKind.JUNCTION if crossing else m.NavNodeKind.CORRIDOR,
            )
        nodes += list(grid.values())
        step = spec.node_spacing_m
        for (x, z), a in grid.items():
            for dx, dz in ((step, 0.0), (0.0, step)):
                b = grid.get((x + dx, z + dz))
                on_line = (dz == 0.0 and z in spec.horizontal_z_m) or (
                    dx == 0.0 and x in spec.vertical_x_m
                )
                if b is not None and on_line:
                    edge(a, b)
        for r in rooms(spec, f):
            ax, az = r.attach
            door = m.NavNode(
                id=f"F{f}-D-{r.key}",
                floor=f,
                xyz=_at(
                    spec,
                    f,
                    ax + r.normal[0] * spec.door_offset_m,
                    az + r.normal[1] * spec.door_offset_m,
                ),
                kind=m.NavNodeKind.DOOR,
                scene_node=f"F{f}-R-{r.key}",
            )
            nodes.append(door)
            edge(grid[r.attach], door, width_m=spec.door_width_m, L_mean=0.5)
        lobby = m.NavNode(
            id=f"F{f}-E-N",
            floor=f,
            xyz=_at(spec, f, spec.north_entry_x_m, top - spec.entry_offset_m),
            kind=m.NavNodeKind.ENTRANCE,
        )
        lifts[f] = m.NavNode(
            id=f"F{f}-LIFT",
            floor=f,
            xyz=_at(
                spec,
                f,
                spec.north_entry_x_m,
                top - spec.entry_offset_m - spec.lift_offset_m,
            ),
            kind=m.NavNodeKind.LIFT,
        )
        wash = m.NavNode(
            id=f"F{f}-N-WASH",
            floor=f,
            xyz=_at(spec, f, spec.washroom_x_m, top - spec.door_offset_m),
            kind=m.NavNodeKind.POI,
            scene_node=f"F{f}-P-WASH",
        )
        stairs["W"][f] = m.NavNode(
            id=f"F{f}-ST-W",
            floor=f,
            xyz=_at(spec, f, -spec.entry_offset_m, mid),
            kind=m.NavNodeKind.STAIRS,
        )
        stairs["E"][f] = m.NavNode(
            id=f"F{f}-ST-E",
            floor=f,
            xyz=_at(spec, f, spec.width_m + spec.entry_offset_m, mid),
            kind=m.NavNodeKind.STAIRS,
        )
        stairs["S"][f] = m.NavNode(
            id=f"F{f}-ST-S",
            floor=f,
            xyz=_at(spec, f, spec.south_entry_x_m, bottom + spec.entry_offset_m),
            kind=m.NavNodeKind.STAIRS,
        )
        nodes += [lobby, lifts[f], wash, stairs["W"][f], stairs["E"][f], stairs["S"][f]]
        edge(grid[(spec.north_entry_x_m, top)], lobby, width_m=2.0, L_mean=0.5)
        edge(lobby, lifts[f], width_m=1.6, L_mean=0.4)
        edge(
            grid[(spec.washroom_x_m, top)], wash, width_m=spec.door_width_m, L_mean=0.4
        )
        edge(grid[(0.0, mid)], stairs["W"][f], width_m=1.6, L_mean=0.5)
        edge(grid[(spec.width_m, mid)], stairs["E"][f], width_m=1.6, L_mean=0.5)
        edge(
            grid[(spec.south_entry_x_m, bottom)],
            stairs["S"][f],
            width_m=1.6,
            L_mean=0.5,
        )
    # Inter-floor edges (docs/08 §7): stairs join consecutive floors and are not
    # step-free; the lift is a clique whose cost is wait plus travel time as
    # metres at walking speed.
    for lo, hi in pairwise(spec.floors):
        for st in stairs.values():
            edge(
                st[lo],
                st[hi],
                m.EdgeKind.STAIRS,
                length_m=spec.stairs_length_m,
                accessible=False,
                width_m=1.6,
                L_mean=0.3,
            )
    for lo, hi in combinations(spec.floors, 2):
        lift_s = routing.lift_wait_s + routing.lift_s_per_floor * (hi - lo)
        edge(
            lifts[lo],
            lifts[hi],
            m.EdgeKind.LIFT,
            length_m=lift_s * routing.walk_speed_m_s,
            width_m=1.6,
            L_mean=0.0,
        )
    return m.NavGraph(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        floors=list(spec.floors),
        nodes=nodes,
        edges=edges,
    )


@dataclass(frozen=True)
class _Sign:
    text: str
    kind: m.TextKind
    xyz: tuple[float, float, float]
    normal: tuple[float, float, float]
    char_m: float


def _wall(
    spec: PjBlockSpec,
    f: int,
    x: float,
    z: float,
    normal: tuple[float, float],
    up: float,
    along: float = 0.0,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """A point on the corridor wall on the ``normal`` side of (x, z), and the
    wall's normal pointing back into the corridor."""
    half = spec.corridor_width_m / 2.0
    tx, tz = -normal[1], normal[0]
    xyz = (
        x + normal[0] * half + tx * along,
        floor_y(spec, f) + up,
        z + normal[1] * half + tz * along,
    )
    return xyz, (-normal[0], 0.0, -normal[1])


def murals(spec: PjBlockSpec, f: int) -> list[tuple[str, tuple, tuple]]:
    """(title, position, normal) of the floor's three murals: at the north
    end of the west vertical corridor, the south end of the east one, and the
    east end of the top corridor."""
    top, _, bottom = spec.horizontal_z_m
    left, right = spec.vertical_x_m
    spots = [
        _wall(spec, f, left, top, (0.0, -1.0), spec.mural_height_m),
        _wall(spec, f, right, bottom, (0.0, 1.0), spec.mural_height_m),
        _wall(spec, f, spec.width_m, top, (1.0, 0.0), spec.mural_height_m),
    ]
    return [(t, xyz, nrm) for t, (xyz, nrm) in zip(MURALS[f], spots, strict=True)]


def landmarks(spec: PjBlockSpec) -> list[Landmark]:
    return [
        Landmark(
            id=f"MURAL-{f}-{i}",
            floor=f,
            xyz=xyz,
            normal=nrm,
            range_m=spec.mural_range_m,
            weight=spec.mural_weight,
        )
        for f in spec.floors
        for i, (_, xyz, nrm) in enumerate(murals(spec, f))
    ]


def _signs(spec: PjBlockSpec, f: int) -> list[_Sign]:
    top, mid, bottom = spec.horizontal_z_m
    out = []
    for r in rooms(spec, f):
        kind = (
            m.TextKind.NAME if r.kind in ("cabin", "office") else m.TextKind.ROOM_CODE
        )
        # Plates sit on the corridor wall beside each door and face the corridor.
        xyz, nrm = _wall(spec, f, *r.attach, r.normal, spec.plate_height_m, along=0.6)
        out.append(_Sign(r.label, kind, xyz, nrm, r.char_m))
    for title, xyz, nrm in murals(spec, f):
        out.append(_Sign(title, m.TextKind.GENERIC, xyz, nrm, spec.mural_char_m))
    exits = [
        _wall(spec, f, 0.0, mid, (-1.0, 0.0), spec.sign_height_m),
        _wall(spec, f, spec.width_m, mid, (1.0, 0.0), spec.sign_height_m),
        _wall(spec, f, spec.south_entry_x_m, bottom, (0.0, 1.0), spec.sign_height_m),
    ]
    out += [
        _Sign("EXIT", m.TextKind.GENERIC, xyz, nrm, spec.exit_char_m)
        for xyz, nrm in exits
    ]
    lift_xyz, lift_n = _wall(
        spec, f, spec.north_entry_x_m, top, (0.0, -1.0), spec.sign_height_m
    )
    out.append(_Sign("LIFT", m.TextKind.NAME, lift_xyz, lift_n, spec.sign_char_m))
    wash_xyz, wash_n = _wall(
        spec, f, spec.washroom_x_m, top, (0.0, -1.0), 1.8, along=0.6
    )
    out.append(_Sign("WASHROOM", m.TextKind.NAME, wash_xyz, wash_n, 0.04))
    for x, z, nrm in ((27.0, mid, (0.0, 1.0)), (33.0, mid, (0.0, -1.0))):
        xyz, n = _wall(spec, f, x, z, nrm, 1.5)
        out.append(_Sign("FIRE EXTINGUISHER", m.TextKind.GENERIC, xyz, n, 0.03))
    return out


def _anchors(spec: PjBlockSpec, version: str) -> m.TextAnchorSet:
    anchors = []
    for f in spec.floors:
        for i, s in enumerate(_signs(spec, f)):
            anchors.append(
                m.TextAnchor(
                    id=f"TA-{f}-{i:03d}",
                    text_raw=s.text,
                    text_norm=normalise_text(s.text),
                    kind=s.kind,
                    floor=f,
                    xyz=[round(v, 6) for v in s.xyz],
                    normal=list(s.normal),
                    n_obs=10,
                    legibility_m=legibility_m(spec, s.char_m),
                    char_height_m=s.char_m,
                    ocr_conf=0.9,
                )
            )
    return m.TextAnchorSet(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        anchors=anchors,
    )


_ROOM_KNOWLEDGE = {
    "classroom": (["lecture", "seating", "projector"], "Classroom."),
    "lab": (["computers", "lab session", "printing"], "Computer lab."),
    "cabin": (["meet lecturer", "submit assignment"], "Lecturer's cabin."),
}


def _scene_graph(
    spec: PjBlockSpec, version: str, anchors: m.TextAnchorSet
) -> m.SceneGraph:
    plate = {(a.floor, a.text_raw): a.id for a in anchors.anchors}
    nodes = []
    cx, cz = centre(spec)
    for f in spec.floors:
        nodes.append(
            m.SceneNode(
                id=f"F{f}",
                kind=m.SceneKind.FLOOR,
                floor=f,
                xyz=_at(spec, f, cx, cz),
                nav_node=f"F{f}-C-00",
                label=f"Floor {f}",
                updated_at=UPDATED,
            )
        )
        for r in rooms(spec, f):
            depth = spec.door_offset_m + spec.room_depth_m
            xyz = _at(
                spec,
                f,
                r.attach[0] + r.normal[0] * depth,
                r.attach[1] + r.normal[1] * depth,
            )
            common = {
                "id": f"F{f}-R-{r.key}",
                "kind": m.SceneKind.ROOM,
                "parent": f"F{f}",
                "floor": f,
                "xyz": xyz,
                "nav_node": f"F{f}-D-{r.key}",
                "text_anchor_ids": [plate[(f, r.label)]],
                "verified": True,
                "verified_by": "generator",
                "updated_at": UPDATED,
            }
            if r.kind == "office":
                ise = f == spec.ise_floor
                nodes.append(
                    m.SceneNode(
                        **common,
                        label="ISE Department office" if ise else "Department office",
                        aliases=["HOD office", "ISE office"] if ise else ["Office"],
                        caption=(
                            "Department office: forms, certificates and the head of "
                            "department."
                        ),
                        affordances=["submit forms", "get certificate", "meet HOD"],
                        knowledge=m.Knowledge(
                            hours=[
                                m.OpeningHours(
                                    days=WEEKDAYS_SAT, open="09:00", close="17:00"
                                )
                            ],
                            services=["documents"],
                        ),
                    )
                )
                continue
            affordances, caption = _ROOM_KNOWLEDGE[r.kind]
            if r.kind == "classroom":
                knowledge = m.Knowledge(timetable_id=r.label)
            elif r.kind == "lab":
                knowledge = m.Knowledge(
                    timetable_id=f"F{f}-{r.key}", services=["computers"]
                )
            else:
                knowledge = m.Knowledge(
                    hours=[m.OpeningHours(days=WEEKDAYS, open="09:00", close="16:30")]
                )
            nodes.append(
                m.SceneNode(
                    **common,
                    extent=[3.0, 3.2, 2 * spec.room_depth_m],
                    label=r.label,
                    caption=caption,
                    affordances=affordances,
                    knowledge=knowledge,
                )
            )
        nodes.append(
            m.SceneNode(
                id=f"F{f}-P-WASH",
                kind=m.SceneKind.POI,
                parent=f"F{f}",
                floor=f,
                xyz=_at(spec, f, spec.washroom_x_m, spec.horizontal_z_m[0] - 3.0),
                nav_node=f"F{f}-N-WASH",
                label="Washroom",
                aliases=["Toilet", "Restroom"],
                affordances=["washroom", "drinking water"],
                text_anchor_ids=[plate[(f, "WASHROOM")]],
                verified=True,
                verified_by="generator",
                updated_at=UPDATED,
            )
        )
    return m.SceneGraph(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        nodes=nodes,
    )


@dataclass(frozen=True)
class AccessPoint:
    bssid_hash: str
    floor: int
    xyz: tuple[float, float, float]


def access_points(spec: PjBlockSpec) -> list[AccessPoint]:
    out = []
    for f in spec.floors:
        for i, (x, z) in enumerate(spec.ap_xz_m):
            h = hashlib.sha256(f"{spec.building_id}/{f}/{i}".encode()).hexdigest()[:12]
            out.append(AccessPoint(h, f, (x, floor_y(spec, f) + spec.ap_height_m, z)))
    return out


def mean_rssi(spec: PjBlockSpec, ap: AccessPoint, xyz: np.ndarray, floor: int) -> float:
    """Log-distance path loss with a fixed loss per floor crossed."""
    d = max(1.0, float(np.linalg.norm(np.asarray(ap.xyz) - xyz)))
    return (
        spec.ap_p0_dbm
        - 10.0 * spec.ap_path_loss_exp * math.log10(d)
        - spec.ap_floor_atten_db * abs(ap.floor - floor)
    )


def _wifi(spec: PjBlockSpec, version: str, nav: m.NavGraph) -> m.WifiFingerprintSet:
    aps = access_points(spec)
    rng = np.random.default_rng([spec.seed, 7])
    prints = []
    for n in nav.nodes:
        if n.kind not in (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION):
            continue
        eye = np.asarray(n.xyz) + np.array([0.0, spec.eye_height_m, 0.0])
        stats = []
        for ap in aps:
            mu = mean_rssi(spec, ap, eye, n.floor) + rng.normal(
                0.0, spec.wifi_map_noise_db
            )
            if mu >= spec.ap_detect_dbm:
                stats.append(
                    m.ApStat(
                        bssid_hash=ap.bssid_hash,
                        mean_rssi=round(mu, 2),
                        sd_rssi=spec.ap_shadow_sd_db,
                        n=spec.wifi_samples,
                    )
                )
        stats.sort(key=lambda s: -s.mean_rssi)
        prints.append(
            m.PlaceFingerprint(
                place_node=n.id, floor=n.floor, aps=stats[: spec.max_aps_per_place]
            )
        )
    return m.WifiFingerprintSet(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        max_aps_per_place=spec.max_aps_per_place,
        fingerprints=prints,
    )


def _rasters(spec: PjBlockSpec) -> dict[int, m.FloorRaster]:
    margin = spec.door_offset_m + spec.room_depth_m + spec.entry_offset_m + 4.0
    mpp = 0.1
    return {
        f: m.FloorRaster(
            floor=f,
            width_px=round((spec.width_m + 2 * margin) / mpp),
            height_px=round((spec.depth_m + 2 * margin) / mpp),
            metres_per_px=mpp,
            origin_x_m=-margin,
            origin_z_m=-margin,
            floor_y_m=floor_y(spec, f),
        )
        for f in spec.floors
    }


def appearance_key(spec: PjBlockSpec):
    """Views and their half-turn twins share one key: (x, z, bin) or its
    image (W - x, D - z, bin + half a turn), whichever is smaller."""
    bins = ActiveConfig().heading_bins

    def key(n: m.NavNode, b: int) -> tuple[int, ...]:
        x, z = round(n.xyz[0]), round(n.xyz[2])
        twin = (
            round(spec.width_m) - x,
            round(spec.depth_m) - z,
            (b + bins // 2) % bins,
        )
        return min((x, z, b), twin)

    return key


def along_corridor(spec: PjBlockSpec):
    """How much a view looks along the corridors through its node."""

    def along(n: m.NavNode, look: np.ndarray) -> float:
        x, z = n.xyz[0], n.xyz[2]
        out = 0.0
        if z in spec.horizontal_z_m:
            out = max(out, abs(float(look[0])))
        if x in spec.vertical_x_m:
            out = max(out, abs(float(look[2])))
        return out

    return along


def build(spec: PjBlockSpec = WORST) -> Building:
    version = f"{spec.building_id}_v0-{spec.config_hash()[:8]}"
    nav = _nav_graph(spec, version)
    anchors = _anchors(spec, version)
    scene = _scene_graph(spec, version, anchors)
    places = [
        m.PublicPlace(
            scene_node=n.id,
            name=n.label,
            aliases=n.aliases,
            kind=n.kind,
            categories=n.knowledge.services,
            floor=n.floor,
            nav_node=n.nav_node,
        )
        for n in scene.nodes
        if n.kind in (m.SceneKind.ROOM, m.SceneKind.POI)
    ]
    return Building(
        spec=spec,
        map_version=version,
        nav=nav,
        scene=scene,
        anchors=anchors,
        signatures=view_signatures(
            spec,
            version,
            nav,
            anchors,
            key=appearance_key(spec),
            along=along_corridor(spec),
            landmarks=landmarks(spec),
        ),
        places=m.PublicPlaceSet(
            schema_version=SCHEMA_VERSION,
            building_id=spec.building_id,
            map_version=version,
            places=places,
        ),
        rasters=_rasters(spec),
        calibration=m.ClientCalibration(
            schema_version=SCHEMA_VERSION,
            map_version=version,
            calibrator_version="synthetic-v0",
            ocr_eps_read=spec.ocr_eps_read,
            ocr_eps_mis=spec.ocr_eps_mis,
            wifi_tau_db=spec.wifi_tau_db,
            floor_answer_reliability=spec.floor_answer_reliability,
        ),
        wifi=_wifi(spec, version, nav),
    )


def case_dir(case: str) -> Path:
    return fixtures_dir() / "buildings" / f"pj_sim_{case}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root", type=Path, default=None, help="write under this folder"
    )
    args = parser.parse_args()
    for case, spec in CASES.items():
        out = args.root / f"pj_sim_{case}" if args.root else case_dir(case)
        for name, text in render(build(spec)).items():
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        print(out)


if __name__ == "__main__":
    main()
