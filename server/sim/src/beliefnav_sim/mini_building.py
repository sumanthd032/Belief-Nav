"""Synthetic mini-building v0: two look-alike floors for tests and simulation.

Both floors have the same corridor, the same doors and the same generic
signs; only the floor digit of the room numbers and a few named places
differ. That is the aliasing BeliefNav is built for (docs/03 §2, C1).

Layout of each floor, in the map frame M (metres, +y up, origin at the main
entrance on floor 2, main corridor along +x):
- main corridor nodes every 4 m from x = 0 to 40, at z = 4;
- a side corridor at x = 20 going to z = 12;
- doors on both sides of the main corridor, rooms ISE-f01 to ISE-f08;
- a lift at the west end and stairs at the east end, joining the floors.

Run from ``server/``:  uv run python -m beliefnav_sim.mini_building
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import (
    ActiveConfig,
    BeliefConfig,
    Config,
    RoutingConfig,
)
from beliefnav_core.paths import fixtures_dir
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema


class MiniBuildingSpec(Config):
    """Every number of the synthetic building. Its hash names the map version."""

    building_id: str = "mini"
    floors: tuple[int, ...] = (2, 3)
    floor_height_m: float = 3.6
    corridor_z_m: float = 4.0
    corridor_length_m: float = 40.0
    node_spacing_m: float = 4.0
    side_corridor_x_m: float = 20.0
    side_corridor_length_m: float = 8.0
    door_offset_m: float = 1.5
    room_depth_m: float = 3.0
    corridor_width_m: float = 2.4
    door_width_m: float = 1.0
    stairs_length_m: float = 7.0
    eye_height_m: float = 1.4
    plate_height_m: float = 1.6
    # Legibility range = focal length * character height / min_char_px
    # (docs/07 §3.4a), for a 1080p stream.
    legibility_focal_px: float = 1500.0
    camera_half_fov_deg: float = 30.0
    descriptor_dim: int = 16
    # Same-place descriptors on two floors differ only by this noise.
    floor_noise: float = 0.15
    alias_distance_m: float = 10.0
    seed: int = 20261011


@dataclass
class Building:
    spec: MiniBuildingSpec
    map_version: str
    nav: m.NavGraph
    scene: m.SceneGraph
    anchors: m.TextAnchorSet
    signatures: m.ViewSignatureSet
    places: m.PublicPlaceSet
    rasters: dict[int, m.FloorRaster]
    calibration: m.ClientCalibration
    files: dict[str, str] = field(default_factory=dict)


UPDATED = datetime(2026, 10, 11, tzinfo=UTC)
WEEKDAYS = [1, 2, 3, 4, 5]
WEEKDAYS_SAT = [1, 2, 3, 4, 5, 6]


def _y(spec: MiniBuildingSpec, floor: int) -> float:
    return (floor - spec.floors[0]) * spec.floor_height_m


def _room_code(floor: int, n: int) -> str:
    return f"ISE-{floor}{n:02d}"


def _doors(spec: MiniBuildingSpec) -> list[tuple[int, float, float]]:
    """(room number, x, side) with side -1 south of the corridor, +1 north."""
    xs = np.arange(spec.node_spacing_m, spec.corridor_length_m, spec.node_spacing_m)
    xs = [x for x in xs if not math.isclose(x, spec.side_corridor_x_m)]
    return [(i + 1, float(x), -1.0 if i % 2 == 0 else 1.0) for i, x in enumerate(xs)]


def _nav_graph(spec: MiniBuildingSpec, version: str) -> m.NavGraph:
    routing = RoutingConfig()
    nodes: list[m.NavNode] = []
    edges: list[m.NavEdge] = []
    cz = spec.corridor_z_m
    n_main = round(spec.corridor_length_m / spec.node_spacing_m)
    n_side = round(spec.side_corridor_length_m / spec.node_spacing_m)
    k_side = round(spec.side_corridor_x_m / spec.node_spacing_m)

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

    stairs: dict[int, m.NavNode] = {}
    lifts: dict[int, m.NavNode] = {}
    for f in spec.floors:
        y = _y(spec, f)
        main = [
            m.NavNode(
                id=f"F{f}-C-{k:02d}",
                floor=f,
                xyz=[k * spec.node_spacing_m, y, cz],
                kind=m.NavNodeKind.JUNCTION if k == k_side else m.NavNodeKind.CORRIDOR,
            )
            for k in range(n_main + 1)
        ]
        nodes += main
        for a, b in pairwise(main):
            edge(a, b)
        side = [
            m.NavNode(
                id=f"F{f}-S-{k}",
                floor=f,
                xyz=[spec.side_corridor_x_m, y, cz + k * spec.node_spacing_m],
                kind=m.NavNodeKind.CORRIDOR,
            )
            for k in range(1, n_side + 1)
        ]
        nodes += side
        for a, b in zip([main[k_side], *side], side, strict=False):
            edge(a, b, L_mean=0.6)
        for n, x, side_sign in _doors(spec):
            code = _room_code(f, n)
            door = m.NavNode(
                id=f"F{f}-D-{code[4:]}",
                floor=f,
                xyz=[x, y, cz + side_sign * spec.door_offset_m],
                kind=m.NavNodeKind.DOOR,
                scene_node=f"F{f}-R-{code[4:]}",
            )
            nodes.append(door)
            edge(
                main[round(x / spec.node_spacing_m)],
                door,
                width_m=spec.door_width_m,
                L_mean=0.5,
            )
        end = side[-1]
        poi = m.NavNode(
            id=f"F{f}-P-END",
            floor=f,
            xyz=[end.xyz[0], y, end.xyz[2] + 1.0],
            kind=m.NavNodeKind.POI,
            scene_node=f"F{f}-P-{'XEROX' if f == spec.floors[0] else 'LIBRARY'}",
        )
        wash = m.NavNode(
            id=f"F{f}-P-WASH",
            floor=f,
            xyz=[spec.side_corridor_x_m + 1.2, y, side[0].xyz[2]],
            kind=m.NavNodeKind.POI,
            scene_node=f"F{f}-P-WASH",
        )
        nodes += [poi, wash]
        edge(end, poi, width_m=spec.door_width_m, L_mean=0.5)
        edge(side[0], wash, width_m=spec.door_width_m, L_mean=0.4)
        lifts[f] = m.NavNode(
            id=f"F{f}-LIFT", floor=f, xyz=[0.0, y, cz + 2.0], kind=m.NavNodeKind.LIFT
        )
        stairs[f] = m.NavNode(
            id=f"F{f}-ST",
            floor=f,
            xyz=[spec.corridor_length_m + 2.0, y, cz],
            kind=m.NavNodeKind.STAIRS,
        )
        nodes += [lifts[f], stairs[f]]
        edge(main[0], lifts[f], width_m=1.2, L_mean=0.4)
        edge(main[-1], stairs[f], width_m=1.6, L_mean=0.5)
    entrance = m.NavNode(
        id="F2-ENT",
        floor=spec.floors[0],
        xyz=[0.0, 0.0, 0.0],
        kind=m.NavNodeKind.ENTRANCE,
    )
    nodes.append(entrance)
    edge(entrance, nodes[0], L_mean=0.6)
    # Inter-floor edges (docs/08 §7): stairs are not step-free; the lift costs
    # its wait and travel time as metres at walking speed.
    for lo, hi in pairwise(spec.floors):
        edge(
            stairs[lo],
            stairs[hi],
            m.EdgeKind.STAIRS,
            length_m=spec.stairs_length_m,
            accessible=False,
            width_m=1.6,
            L_mean=0.3,
        )
        lift_s = routing.lift_wait_s + routing.lift_s_per_floor * (hi - lo)
        edge(
            lifts[lo],
            lifts[hi],
            m.EdgeKind.LIFT,
            length_m=lift_s * routing.walk_speed_m_s,
            width_m=1.2,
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
    char_height_m: float


def _signs(spec: MiniBuildingSpec, f: int) -> list[_Sign]:
    y = _y(spec, f)
    cz = spec.corridor_z_m
    out = []
    for n, x, side in _doors(spec):
        # Plates sit on the corridor wall next to each door and face the corridor.
        out.append(
            _Sign(
                _room_code(f, n),
                m.TextKind.ROOM_CODE,
                (x + 0.6, y + spec.plate_height_m, cz + side * spec.door_offset_m),
                (0.0, 0.0, -side),
                0.025,
            )
        )
    end_z = cz + spec.side_corridor_length_m + 1.5
    name = "XEROX" if f == spec.floors[0] else "LIBRARY"
    out += [
        _Sign(
            "EXIT",
            m.TextKind.GENERIC,
            (spec.corridor_length_m + 1.0, y + 2.2, cz),
            (-1.0, 0.0, 0.0),
            0.08,
        ),
        _Sign("EXIT", m.TextKind.GENERIC, (-1.0, y + 2.2, cz), (1.0, 0.0, 0.0), 0.08),
        _Sign(
            "FIRE EXTINGUISHER",
            m.TextKind.GENERIC,
            (spec.side_corridor_x_m + 2.0, y + 1.5, cz - spec.door_offset_m),
            (0.0, 0.0, 1.0),
            0.03,
        ),
        _Sign(
            name,
            m.TextKind.NAME,
            (spec.side_corridor_x_m, y + 2.1, end_z),
            (0.0, 0.0, -1.0),
            0.06,
        ),
        _Sign(
            "WASHROOM",
            m.TextKind.NAME,
            (spec.side_corridor_x_m + 1.2, y + 1.8, cz + spec.node_spacing_m),
            (-1.0, 0.0, 0.0),
            0.04,
        ),
    ]
    return out


def _normalise(text: str) -> str:
    """docs/08 §5: upper case, no spaces or hyphens in codes."""
    return "".join(ch for ch in text.upper() if ch.isalnum())


def _anchors(spec: MiniBuildingSpec, version: str) -> m.TextAnchorSet:
    min_px = BeliefConfig().text.min_char_px
    anchors = []
    for f in spec.floors:
        for i, s in enumerate(_signs(spec, f)):
            anchors.append(
                m.TextAnchor(
                    id=f"TA-{f}-{i:03d}",
                    text_raw=s.text,
                    text_norm=_normalise(s.text),
                    kind=s.kind,
                    floor=f,
                    xyz=list(s.xyz),
                    normal=list(s.normal),
                    n_obs=10,
                    legibility_m=round(
                        spec.legibility_focal_px * s.char_height_m / min_px, 6
                    ),
                    char_height_m=s.char_height_m,
                    ocr_conf=0.9,
                )
            )
    return m.TextAnchorSet(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        anchors=anchors,
    )


def view_direction(yaw: float) -> np.ndarray:
    """Viewing direction in M of an upright camera with this yaw.

    The C_gl camera looks down its -z axis.
    """
    return fr.rot_y(yaw) @ np.array([0.0, 0.0, -1.0])


def legible_anchors(
    spec: MiniBuildingSpec,
    anchors: list[m.TextAnchor],
    floor: int,
    eye: np.ndarray,
    yaw: float,
) -> list[str]:
    """Anchors within range, inside the field of view and facing the camera."""
    look = view_direction(yaw)
    max_facing = math.radians(BeliefConfig().text.max_facing_deg)
    half_fov = math.radians(spec.camera_half_fov_deg)
    out = []
    for a in anchors:
        if a.floor != floor:
            continue
        to = np.asarray(a.xyz) - eye
        dist = float(np.linalg.norm(to))
        if dist == 0.0 or dist > a.legibility_m:
            continue
        u = to / dist
        if math.acos(np.clip(u @ look, -1.0, 1.0)) > half_fov:
            continue
        if math.acos(np.clip(-u @ np.asarray(a.normal), -1.0, 1.0)) > max_facing:
            continue
        out.append(a.id)
    return out


def _signatures(
    spec: MiniBuildingSpec, version: str, nav: m.NavGraph, anchors: m.TextAnchorSet
) -> m.ViewSignatureSet:
    bins = ActiveConfig().heading_bins
    places = [
        n
        for n in nav.nodes
        if n.kind in (m.NavNodeKind.CORRIDOR, m.NavNodeKind.JUNCTION)
    ]
    rows = []
    for n in places:
        eye = np.asarray(n.xyz) + np.array([0.0, spec.eye_height_m, 0.0])
        for b in range(bins):
            yaw = fr.wrap_angle(2.0 * math.pi * b / bins)
            # The view at a place looks the same on both floors: the base
            # descriptor depends only on (x, z, bin); each floor adds small noise.
            ix, iz = round(n.xyz[0]), round(n.xyz[2])
            base = np.random.default_rng([spec.seed, ix, iz, b]).normal(
                size=spec.descriptor_dim
            )
            noise = np.random.default_rng([spec.seed, ix, iz, b, n.floor]).normal(
                size=spec.descriptor_dim
            )
            vec = base + spec.floor_noise * noise
            vec /= np.linalg.norm(vec)
            look = view_direction(yaw)
            along = abs(look[0])  # 1 when looking along the corridor, 0 at a wall
            text = legible_anchors(spec, anchors.anchors, n.floor, eye, yaw)
            loc = min(0.95, 0.35 + 0.45 * along + 0.1 * len(text))
            rows.append((n, b, vec, text, loc))
    vecs = np.array([r[2] for r in rows])
    sims = vecs @ vecs.T
    pos = np.array([r[0].xyz for r in rows])
    floors = np.array([r[0].floor for r in rows])
    dist = np.linalg.norm(pos[:, None, [0, 2]] - pos[None, :, [0, 2]], axis=2)
    other = (floors[:, None] != floors[None, :]) | (dist > spec.alias_distance_m)
    sims[~other] = -1.0
    alias = sims.max(axis=1)
    signatures = [
        m.ViewSignature(
            node=n.id,
            bin=b,
            descriptor=[int(v) for v in np.clip(np.round(vec * 127.0), -128, 127)],
            localizability=round(loc, 6),
            alias_score=round(float(a), 6),
            text_ids=text,
            n_points=round(400 * loc),
        )
        for (n, b, vec, text, loc), a in zip(rows, alias, strict=True)
    ]
    return m.ViewSignatureSet(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        heading_bins=bins,
        descriptor_dim=spec.descriptor_dim,
        signatures=signatures,
    )


def _scene_graph(
    spec: MiniBuildingSpec, version: str, anchors: m.TextAnchorSet
) -> m.SceneGraph:
    plates = {
        a.text_raw: a.id for a in anchors.anchors if a.kind is m.TextKind.ROOM_CODE
    }
    named = {
        (a.floor, a.text_raw): a.id
        for a in anchors.anchors
        if a.kind is m.TextKind.NAME
    }
    cz = spec.corridor_z_m
    nodes = []
    for f in spec.floors:
        y = _y(spec, f)
        nodes.append(
            m.SceneNode(
                id=f"F{f}",
                kind=m.SceneKind.FLOOR,
                floor=f,
                xyz=[spec.corridor_length_m / 2, y, cz],
                nav_node=f"F{f}-C-00",
                label=f"Floor {f}",
                updated_at=UPDATED,
            )
        )
        for n, x, side in _doors(spec):
            code = _room_code(f, n)
            hod = f == spec.floors[0] and n == len(_doors(spec))
            nodes.append(
                m.SceneNode(
                    id=f"F{f}-R-{code[4:]}",
                    kind=m.SceneKind.ROOM,
                    parent=f"F{f}",
                    floor=f,
                    xyz=[x, y, cz + side * (spec.door_offset_m + spec.room_depth_m)],
                    extent=[6.0, 3.2, 5.0],
                    nav_node=f"F{f}-D-{code[4:]}",
                    label=code,
                    aliases=["HOD Office", "ISE HOD"] if hod else [],
                    caption="Office of the head of the ISE department."
                    if hod
                    else "Classroom.",
                    affordances=["meet the HOD", "submit forms"]
                    if hod
                    else ["lecture", "seating"],
                    text_anchor_ids=[plates[code]],
                    knowledge=m.Knowledge(
                        hours=[
                            m.OpeningHours(days=WEEKDAYS, open="10:00", close="16:30")
                        ],
                        access=m.Access.STAFF,
                    )
                    if hod
                    else m.Knowledge(timetable_id=code),
                    verified=True,
                    verified_by="generator",
                    updated_at=UPDATED,
                )
            )
        end_xyz = [spec.side_corridor_x_m, y, cz + spec.side_corridor_length_m + 1.0]
        if f == spec.floors[0]:
            nodes.append(
                m.SceneNode(
                    id=f"F{f}-P-XEROX",
                    kind=m.SceneKind.POI,
                    parent=f"F{f}",
                    floor=f,
                    xyz=end_xyz,
                    nav_node=f"F{f}-P-END",
                    label="Xerox counter",
                    aliases=["Printing", "Photocopy"],
                    caption="A counter that prints, photocopies and scans documents.",
                    affordances=["print", "photocopy", "scan"],
                    text_anchor_ids=[named[(f, "XEROX")]],
                    knowledge=m.Knowledge(
                        hours=[
                            m.OpeningHours(
                                days=WEEKDAYS_SAT, open="08:30", close="17:00"
                            )
                        ],
                        services=["printing", "photocopy"],
                        availability_prior=0.9,
                    ),
                    verified=True,
                    verified_by="generator",
                    updated_at=UPDATED,
                )
            )
        else:
            nodes.append(
                m.SceneNode(
                    id=f"F{f}-P-LIBRARY",
                    kind=m.SceneKind.POI,
                    parent=f"F{f}",
                    floor=f,
                    xyz=end_xyz,
                    nav_node=f"F{f}-P-END",
                    label="Library reading room",
                    aliases=["Library", "Reading room"],
                    caption=(
                        "A quiet reading room with desks, charging points "
                        "and a printer."
                    ),
                    affordances=["study", "quiet", "charge phone", "print"],
                    text_anchor_ids=[named[(f, "LIBRARY")]],
                    knowledge=m.Knowledge(
                        hours=[
                            m.OpeningHours(
                                days=WEEKDAYS_SAT, open="08:00", close="20:00"
                            )
                        ],
                        services=["printing", "charging"],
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
                xyz=[spec.side_corridor_x_m + 1.2, y, cz + spec.node_spacing_m],
                nav_node=f"F{f}-P-WASH",
                label="Washroom",
                aliases=["Toilet", "Restroom"],
                affordances=["washroom", "drinking water"],
                text_anchor_ids=[named[(f, "WASHROOM")]],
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


def _public_places(
    spec: MiniBuildingSpec, version: str, scene: m.SceneGraph
) -> m.PublicPlaceSet:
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
    return m.PublicPlaceSet(
        schema_version=SCHEMA_VERSION,
        building_id=spec.building_id,
        map_version=version,
        places=places,
    )


def _rasters(spec: MiniBuildingSpec) -> dict[int, m.FloorRaster]:
    margin, mpp = 2.0, 0.1
    width = round((spec.corridor_length_m + 2 * margin + 2.0) / mpp)
    height = round(
        (spec.corridor_z_m + spec.side_corridor_length_m + 2 * margin + 1.0) / mpp
    )
    return {
        f: m.FloorRaster(
            floor=f,
            width_px=width,
            height_px=height,
            metres_per_px=mpp,
            origin_x_m=-margin,
            origin_z_m=-margin,
            floor_y_m=_y(spec, f),
        )
        for f in spec.floors
    }


def build(spec: MiniBuildingSpec | None = None) -> Building:
    spec = spec or MiniBuildingSpec()
    version = f"{spec.building_id}_v0-{spec.config_hash()[:8]}"
    nav = _nav_graph(spec, version)
    anchors = _anchors(spec, version)
    scene = _scene_graph(spec, version, anchors)
    return Building(
        spec=spec,
        map_version=version,
        nav=nav,
        scene=scene,
        anchors=anchors,
        signatures=_signatures(spec, version, nav, anchors),
        places=_public_places(spec, version, scene),
        rasters=_rasters(spec),
        calibration=m.ClientCalibration(
            schema_version=SCHEMA_VERSION,
            map_version=version,
            calibrator_version="synthetic-v0",
            ocr_eps_read=0.05,
            ocr_eps_mis=0.01,
            floor_answer_reliability=0.95,
        ),
    )


def _dump(model: Schema) -> str:
    return json.dumps(model.to_json_dict(), indent=1) + "\n"


def render(b: Building) -> dict[str, str]:
    """File name to text, including the bundle manifest with file hashes."""
    files = {
        "spec.json": json.dumps(b.spec.model_dump(mode="json"), indent=1) + "\n",
        "nav_graph.json": _dump(b.nav),
        "scene_graph.json": _dump(b.scene),
        "text_anchors.json": _dump(b.anchors),
        "view_signatures.json": _dump(b.signatures),
        "poi_public.json": _dump(b.places),
        "calibration_client.json": _dump(b.calibration),
        **{f"floors/{f}.json": _dump(r) for f, r in b.rasters.items()},
    }
    hashes = {
        name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in files.items()
    }
    manifest = m.BundleManifest(
        schema_version=SCHEMA_VERSION,
        building_id=b.spec.building_id,
        map_version=b.map_version,
        created_at=UPDATED,
        floors=list(b.spec.floors),
        files=hashes,
        size_bytes=sum(len(t.encode("utf-8")) for t in files.values()),
    )
    return {**files, "manifest.json": _dump(manifest)}


def default_dir() -> Path:
    return fixtures_dir() / "buildings" / "mini_v0"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=default_dir())
    args = parser.parse_args()
    for name, text in render(build()).items():
        path = args.out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
