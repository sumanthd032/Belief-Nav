"""Synthetic PJ-block-like building (D-0042): floors 4 to 6 of a 7-floor block.

The real block has the ISE department on the 5th floor with classrooms
CR 501 to CR 510, labs LAB 1 to LAB 5 and named lecturers' cabins in the
middle. Its neighbouring floors are not surveyed yet, so two cases exist:
- ``worst``: every floor has the same layout and its own LAB 1 to LAB 5, so
  lab signs say nothing about the floor;
- ``mild``: only floor 5 has LAB 1 to LAB 5; floors 4 and 6 have classrooms
  CR f11 to f15 in their place.
Assumptions not yet confirmed by the team: ground floor numbered 0, floor
height 3.6 m, a straight 66 m corridor, one lift and two staircases, no
floor-number signs. Cabin names are invented (NATO alphabet), never real staff.

Layout of each floor in the map frame M (+y up, floor f at y = 3.6 f):
- corridor nodes every 3 m from x = 0 to 66 at z = 0;
- classrooms CR f01 to f10 at x = 3 to 30, doors on alternating sides;
- six cabins at x = 33 to 48; five labs (or CR f11 to f15) at x = 51 to 63;
- west lobby at x = 0 with the lift (north) and a washroom (south);
- department office at the east end; staircases at both ends.

Run from ``server/``:  uv run python -m beliefnav_sim.pj_building
"""

from __future__ import annotations

import argparse
import hashlib
import math
from dataclasses import dataclass
from itertools import combinations, pairwise
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config, RoutingConfig
from beliefnav_core.paths import fixtures_dir
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_sim.bundle import (
    UPDATED,
    WEEKDAYS,
    WEEKDAYS_SAT,
    Building,
    legibility_m,
    normalise_text,
    render,
    view_signatures,
)

CABIN_NAMES = {
    4: ["ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT"],
    5: ["GOLF", "HOTEL", "INDIA", "JULIETT", "KILO", "LIMA"],
    6: ["MIKE", "NOVEMBER", "OSCAR", "PAPA", "QUEBEC", "ROMEO"],
}


class PjBlockSpec(Config):
    """Every number of the synthetic PJ block. Its hash names the map version."""

    building_id: str = "pj_sim_worst"
    labs_on_every_floor: bool = True
    floors: tuple[int, ...] = (4, 5, 6)
    ise_floor: int = 5
    floor_height_m: float = 3.6
    corridor_length_m: float = 66.0
    node_spacing_m: float = 3.0
    classroom_x_m: tuple[float, ...] = (3, 6, 9, 12, 15, 18, 21, 24, 27, 30)
    cabin_x_m: tuple[float, ...] = (33, 36, 39, 42, 45, 48)
    lab_x_m: tuple[float, ...] = (51, 54, 57, 60, 63)
    door_offset_m: float = 1.5
    room_depth_m: float = 3.5
    corridor_width_m: float = 2.6
    door_width_m: float = 1.0
    lobby_offset_m: float = 2.5
    stairs_offset_m: float = 2.0
    stairs_length_m: float = 7.0
    eye_height_m: float = 1.4
    plate_height_m: float = 1.6
    sign_height_m: float = 2.2
    plate_char_m: float = 0.025
    cabin_char_m: float = 0.02
    lab_char_m: float = 0.04
    sign_char_m: float = 0.06
    exit_char_m: float = 0.08
    legibility_focal_px: float = 1500.0
    camera_half_fov_deg: float = 30.0
    descriptor_dim: int = 16
    floor_noise: float = 0.15
    alias_distance_m: float = 10.0
    # Wi-Fi: access points per floor along the corridor, log-distance path loss.
    ap_x_m: tuple[float, ...] = (8.0, 25.0, 42.0, 59.0)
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


def _side(i: int) -> float:
    """Doors alternate: south (-1) first, then north (+1)."""
    return -1.0 if i % 2 == 0 else 1.0


@dataclass(frozen=True)
class Room:
    key: str  # unique per floor, used in ids
    label: str  # text on the plate
    kind: str  # "classroom", "cabin", "lab"
    x: float
    side: float
    char_m: float


def rooms(spec: PjBlockSpec, f: int) -> list[Room]:
    out = [
        Room(
            f"CR{f}{i + 1:02d}",
            f"CR {f}{i + 1:02d}",
            "classroom",
            x,
            _side(i),
            spec.plate_char_m,
        )
        for i, x in enumerate(spec.classroom_x_m)
    ]
    out += [
        Room(f"CAB{i + 1}", f"DR. {name}", "cabin", x, _side(i), spec.cabin_char_m)
        for i, (x, name) in enumerate(zip(spec.cabin_x_m, CABIN_NAMES[f], strict=True))
    ]
    labs_here = spec.labs_on_every_floor or f == spec.ise_floor
    for i, x in enumerate(spec.lab_x_m):
        if labs_here:
            out.append(
                Room(f"LAB{i + 1}", f"LAB {i + 1}", "lab", x, _side(i), spec.lab_char_m)
            )
        else:
            n = len(spec.classroom_x_m) + i + 1
            out.append(
                Room(
                    f"CR{f}{n:02d}",
                    f"CR {f}{n:02d}",
                    "classroom",
                    x,
                    _side(i),
                    spec.plate_char_m,
                )
            )
    return out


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

    n_main = round(spec.corridor_length_m / spec.node_spacing_m)
    lifts: dict[int, m.NavNode] = {}
    stairs_w: dict[int, m.NavNode] = {}
    stairs_e: dict[int, m.NavNode] = {}
    for f in spec.floors:
        y = floor_y(spec, f)
        main = [
            m.NavNode(
                id=f"F{f}-C-{k:02d}",
                floor=f,
                xyz=[k * spec.node_spacing_m, y, 0.0],
                kind=m.NavNodeKind.CORRIDOR,
            )
            for k in range(n_main + 1)
        ]
        nodes += main
        for a, b in pairwise(main):
            edge(a, b)
        for r in rooms(spec, f):
            door = m.NavNode(
                id=f"F{f}-D-{r.key}",
                floor=f,
                xyz=[r.x, y, r.side * spec.door_offset_m],
                kind=m.NavNodeKind.DOOR,
                scene_node=f"F{f}-R-{r.key}",
            )
            nodes.append(door)
            edge(
                main[round(r.x / spec.node_spacing_m)],
                door,
                width_m=spec.door_width_m,
                L_mean=0.5,
            )
        lifts[f] = m.NavNode(
            id=f"F{f}-LIFT",
            floor=f,
            xyz=[0.0, y, spec.lobby_offset_m],
            kind=m.NavNodeKind.LIFT,
        )
        wash = m.NavNode(
            id=f"F{f}-N-WASH",
            floor=f,
            xyz=[0.0, y, -spec.lobby_offset_m],
            kind=m.NavNodeKind.POI,
            scene_node=f"F{f}-P-WASH",
        )
        office = m.NavNode(
            id=f"F{f}-D-OFFICE",
            floor=f,
            xyz=[spec.corridor_length_m, y, spec.door_offset_m],
            kind=m.NavNodeKind.DOOR,
            scene_node=f"F{f}-R-OFFICE",
        )
        stairs_w[f] = m.NavNode(
            id=f"F{f}-ST-W",
            floor=f,
            xyz=[-spec.stairs_offset_m, y, 0.0],
            kind=m.NavNodeKind.STAIRS,
        )
        stairs_e[f] = m.NavNode(
            id=f"F{f}-ST-E",
            floor=f,
            xyz=[spec.corridor_length_m + spec.stairs_offset_m, y, 0.0],
            kind=m.NavNodeKind.STAIRS,
        )
        nodes += [lifts[f], wash, office, stairs_w[f], stairs_e[f]]
        edge(main[0], lifts[f], width_m=1.6, L_mean=0.4)
        edge(main[0], wash, width_m=spec.door_width_m, L_mean=0.4)
        edge(main[-1], office, width_m=spec.door_width_m, L_mean=0.5)
        edge(main[0], stairs_w[f], width_m=1.6, L_mean=0.5)
        edge(main[-1], stairs_e[f], width_m=1.6, L_mean=0.5)
    # Inter-floor edges (docs/08 §7): stairs join consecutive floors and are not
    # step-free; the lift is a clique whose cost is wait plus travel time as
    # metres at walking speed.
    for lo, hi in pairwise(spec.floors):
        for st in (stairs_w, stairs_e):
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


def _signs(spec: PjBlockSpec, f: int) -> list[_Sign]:
    y = floor_y(spec, f)
    out = []
    for r in rooms(spec, f):
        kind = m.TextKind.NAME if r.kind == "cabin" else m.TextKind.ROOM_CODE
        # Plates sit on the corridor wall next to each door and face the corridor.
        out.append(
            _Sign(
                r.label,
                kind,
                (r.x + 0.6, y + spec.plate_height_m, r.side * spec.door_offset_m),
                (0.0, 0.0, -r.side),
                r.char_m,
            )
        )
    office = "ISE DEPARTMENT OFFICE" if f == spec.ise_floor else "DEPARTMENT OFFICE"
    end = spec.corridor_length_m
    out += [
        _Sign(
            "EXIT",
            m.TextKind.GENERIC,
            (-1.0, y + spec.sign_height_m, 0.0),
            (1.0, 0.0, 0.0),
            spec.exit_char_m,
        ),
        _Sign(
            "EXIT",
            m.TextKind.GENERIC,
            (end + 1.0, y + spec.sign_height_m, 0.0),
            (-1.0, 0.0, 0.0),
            spec.exit_char_m,
        ),
        _Sign(
            "LIFT",
            m.TextKind.NAME,
            (0.0, y + spec.sign_height_m, 1.5),
            (0.0, 0.0, -1.0),
            spec.sign_char_m,
        ),
        _Sign("WASHROOM", m.TextKind.NAME, (0.6, y + 1.8, -1.5), (0.0, 0.0, 1.0), 0.04),
        _Sign(
            office, m.TextKind.NAME, (end - 0.6, y + 1.8, 1.5), (0.0, 0.0, -1.0), 0.04
        ),
        _Sign(
            "FIRE EXTINGUISHER",
            m.TextKind.GENERIC,
            (28.5, y + 1.5, -1.5),
            (0.0, 0.0, 1.0),
            0.03,
        ),
        _Sign(
            "FIRE EXTINGUISHER",
            m.TextKind.GENERIC,
            (55.5, y + 1.5, 1.5),
            (0.0, 0.0, -1.0),
            0.03,
        ),
    ]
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
                    xyz=list(s.xyz),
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


def _scene_graph(
    spec: PjBlockSpec, version: str, anchors: m.TextAnchorSet
) -> m.SceneGraph:
    plate = {(a.floor, a.text_raw): a.id for a in anchors.anchors}
    nodes = []
    for f in spec.floors:
        y = floor_y(spec, f)
        nodes.append(
            m.SceneNode(
                id=f"F{f}",
                kind=m.SceneKind.FLOOR,
                floor=f,
                xyz=[spec.corridor_length_m / 2, y, 0.0],
                nav_node=f"F{f}-C-00",
                label=f"Floor {f}",
                updated_at=UPDATED,
            )
        )
        for r in rooms(spec, f):
            if r.kind == "classroom":
                extra = {
                    "affordances": ["lecture", "seating", "projector"],
                    "knowledge": m.Knowledge(timetable_id=r.label),
                }
                caption = "Classroom."
            elif r.kind == "lab":
                extra = {
                    "affordances": ["computers", "lab session", "printing"],
                    "knowledge": m.Knowledge(
                        timetable_id=f"F{f}-{r.key}", services=["computers"]
                    ),
                }
                caption = "Computer lab."
            else:
                extra = {
                    "affordances": ["meet lecturer", "submit assignment"],
                    "knowledge": m.Knowledge(
                        hours=[
                            m.OpeningHours(days=WEEKDAYS, open="09:00", close="16:30")
                        ]
                    ),
                }
                caption = "Lecturer's cabin."
            nodes.append(
                m.SceneNode(
                    id=f"F{f}-R-{r.key}",
                    kind=m.SceneKind.ROOM,
                    parent=f"F{f}",
                    floor=f,
                    xyz=[r.x, y, r.side * (spec.door_offset_m + spec.room_depth_m)],
                    extent=[3.0, 3.2, 2 * spec.room_depth_m],
                    nav_node=f"F{f}-D-{r.key}",
                    label=r.label,
                    caption=caption,
                    text_anchor_ids=[plate[(f, r.label)]],
                    verified=True,
                    verified_by="generator",
                    updated_at=UPDATED,
                    **extra,
                )
            )
        office = "ISE DEPARTMENT OFFICE" if f == spec.ise_floor else "DEPARTMENT OFFICE"
        nodes.append(
            m.SceneNode(
                id=f"F{f}-R-OFFICE",
                kind=m.SceneKind.ROOM,
                parent=f"F{f}",
                floor=f,
                xyz=[spec.corridor_length_m, y, spec.door_offset_m + spec.room_depth_m],
                nav_node=f"F{f}-D-OFFICE",
                label="ISE Department office"
                if f == spec.ise_floor
                else "Department office",
                aliases=["HOD office", "ISE office"]
                if f == spec.ise_floor
                else ["Office"],
                caption=(
                    "Department office: forms, certificates and the head of department."
                ),
                affordances=["submit forms", "get certificate", "meet HOD"],
                text_anchor_ids=[plate[(f, office)]],
                knowledge=m.Knowledge(
                    hours=[
                        m.OpeningHours(days=WEEKDAYS_SAT, open="09:00", close="17:00")
                    ],
                    services=["documents"],
                ),
                verified=True,
                verified_by="generator",
                updated_at=UPDATED,
            )
        )
        nodes.append(
            m.SceneNode(
                id=f"F{f}-P-WASH",
                kind=m.SceneKind.POI,
                parent=f"F{f}",
                floor=f,
                xyz=[0.0, y, -spec.lobby_offset_m - 1.0],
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
        for i, x in enumerate(spec.ap_x_m):
            h = hashlib.sha256(f"{spec.building_id}/{f}/{i}".encode()).hexdigest()[:12]
            out.append(
                AccessPoint(h, f, (x, floor_y(spec, f) + spec.ap_height_m, _side(i)))
            )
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
        if n.kind is not m.NavNodeKind.CORRIDOR:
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
    margin, mpp = 4.0, 0.1
    return {
        f: m.FloorRaster(
            floor=f,
            width_px=round((spec.corridor_length_m + 2 * margin) / mpp),
            height_px=round(
                (2 * (spec.door_offset_m + spec.room_depth_m) + 2 * margin) / mpp
            ),
            metres_per_px=mpp,
            origin_x_m=-margin,
            origin_z_m=-(spec.door_offset_m + spec.room_depth_m + margin),
            floor_y_m=floor_y(spec, f),
        )
        for f in spec.floors
    }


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
        signatures=view_signatures(spec, version, nav, anchors),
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
