"""Publish a finished mapping run as a map version (S7.8; docs/08 §6, §9).

The client bundle gets the navigation graph, the text anchors, a minimal
place graph (rooms from plate-anchored doors, places from the operator's
taps: the "minimum viable place graph" of docs/08 §6), the public place
list, the minimap rasters, the client calibration (priors until Step 9)
and, when the run has them, the view signatures. The server side gets the
COLMAP model moved into M, the features, the keyframes with their poses in
M, and the same product files.

The map version is ``<building_id>_<label>-<8 hex>``, named from the
content (D-0118).
"""

from __future__ import annotations

import io
import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from beliefnav_core import mapstore
from beliefnav_core.config import PublishConfig
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_core.text import normalise_text
from beliefnav_map import features, keyframes

DRAFT = "draft"


def room_alias(text_raw: str) -> str | None:
    """ "ISE - UG - CR 504" gives "CR 504": the last letters-then-digits pair."""
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", text_raw.upper()) if t]
    if not tokens:
        return None
    last = tokens[-1]
    split = re.fullmatch(r"([A-Z]+)(\d{2,4}[A-Z]?)", last)
    if split:
        return f"{split.group(1)} {split.group(2)}"
    if (
        len(tokens) > 1
        and re.fullmatch(r"\d{2,4}[A-Z]?", last)
        and re.fullmatch(r"[A-Z]+", tokens[-2])
    ):
        return f"{tokens[-2]} {last}"
    return None


def place_graph(
    nav: m.NavGraph,
    labels: dict[str, str],
    anchors: list[m.TextAnchor],
    building_id: str,
    version: str,
    when: datetime,
    positions: dict[str, list[float]] | None = None,
) -> tuple[m.SceneGraph, m.PublicPlaceSet]:
    """The place graph. ``positions`` puts a tapped place on its object
    (the navigation graph stage's ``positions.json``); it stays reached
    through its graph node."""
    by_norm: dict[str, list[str]] = {}
    for a in anchors:
        by_norm.setdefault(a.text_norm, []).append(a.id)
    scene = []
    for f in nav.floors:
        ys = [n.xyz[1] for n in nav.nodes if n.floor == f]
        first = next(n for n in nav.nodes if n.floor == f)
        scene.append(
            m.SceneNode(
                id=f"floor_{f}",
                kind=m.SceneKind.FLOOR,
                floor=f,
                xyz=[0.0, float(np.median(ys)), 0.0],
                nav_node=first.id,
                label=f"Floor {f}",
                updated_at=when,
            )
        )
    for n in nav.nodes:
        label = labels.get(n.id)
        if label is None:
            continue
        if n.kind == m.NavNodeKind.DOOR:
            kind = m.SceneKind.ROOM
            alias = room_alias(label)
            aliases = [alias] if alias and alias != label else []
            text_ids = by_norm.get(normalise_text(label), [])
        elif n.kind in (m.NavNodeKind.POI, m.NavNodeKind.LIFT, m.NavNodeKind.STAIRS):
            kind = m.SceneKind.POI
            label = label[:1].upper() + label[1:]
            aliases, text_ids = [], []
        else:
            continue
        sid = f"s_{n.id}"
        scene.append(
            m.SceneNode(
                id=sid,
                kind=kind,
                parent=f"floor_{n.floor}",
                floor=n.floor,
                xyz=(positions or {}).get(n.id, n.xyz)
                if kind == m.SceneKind.POI
                else n.xyz,
                nav_node=n.id,
                label=label,
                aliases=aliases,
                text_anchor_ids=text_ids,
                updated_at=when,
            )
        )
    head = {"schema_version": SCHEMA_VERSION, "building_id": building_id}
    graph = m.SceneGraph(**head, map_version=version, nodes=scene)
    return graph, mapstore.public_places(graph)


def raster(
    mask: np.ndarray, origin: list[float], f: int
) -> tuple[bytes, m.FloorRaster]:
    """A minimap PNG (walkable white, the rest transparent) and its frame."""
    from PIL import Image

    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[mask] = (255, 255, 255, 255)
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", optimize=True)
    ox, oz, cell, y = origin
    return buf.getvalue(), m.FloorRaster(
        floor=f,
        width_px=mask.shape[1],
        height_px=mask.shape[0],
        metres_per_px=cell,
        origin_x_m=ox,
        origin_z_m=oz,
        floor_y_m=y,
    )


def _with_version(model, version: str):
    return model.model_copy(update={"map_version": version})


def bundle_files(
    run_dir: Path, building_id: str, version: str, when: datetime, cfg: PublishConfig
) -> tuple[dict[str, bytes], list[int]]:
    stages = run_dir / "stages"
    nav = m.NavGraph.model_validate_json(
        (stages / "navgraph" / "nav_graph.json").read_bytes()
    ).model_copy(update={"building_id": building_id, "map_version": version})
    labels = json.loads((stages / "navgraph" / "labels.json").read_text())
    anchors = [
        m.TextAnchor.model_validate(a)
        for a in json.loads((stages / "anchors" / "text_anchors.json").read_text())[
            "anchors"
        ]
    ]
    head = {"schema_version": SCHEMA_VERSION, "map_version": version}
    anchor_set = m.TextAnchorSet(**head, building_id=building_id, anchors=anchors)
    pos_file = stages / "navgraph" / "positions.json"
    positions = json.loads(pos_file.read_text()) if pos_file.exists() else {}
    scene, places = place_graph(
        nav, labels, anchors, building_id, version, when, positions
    )
    cal = m.ClientCalibration(
        **head,
        calibrator_version=cfg.calibrator_version,
        ocr_eps_read=cfg.ocr_eps_read,
        ocr_eps_mis=cfg.ocr_eps_mis,
        floor_answer_reliability=cfg.floor_answer_reliability,
    )
    files = {
        "nav_graph.json": mapstore.dump(nav),
        "text_anchors.json": mapstore.dump(anchor_set),
        "scene_graph.json": mapstore.dump(scene),
        "poi_public.json": mapstore.dump(places),
        "calibration_client.json": mapstore.dump(cal),
    }
    sig = stages / "localizability" / "view_signatures.json"
    if sig.exists():
        files["view_signatures.json"] = mapstore.dump(
            _with_version(
                m.ViewSignatureSet.model_validate_json(sig.read_bytes()), version
            ).model_copy(update={"building_id": building_id})
        )
    for f in nav.floors:
        z = np.load(stages / "navgraph" / f"floor_{f}.npz")
        png, fr_ = raster(z["mask"], list(z["origin"]), f)
        files[f"floors/{f}.png"] = png
        files[f"floors/{f}.json"] = mapstore.dump(fr_)
    return files, nav.floors


def server_files(run_dir: Path) -> dict[str, bytes]:
    """The model in M, features and keyframes with their poses in M."""
    import pycolmap

    stages = run_dir / "stages"
    t = np.asarray(
        json.loads((stages / "frame" / "frame.json").read_text())["T_M_from_model"]
    )
    rec = pycolmap.Reconstruction(str(stages / "reconstruct" / "model"))
    rec.transform(pycolmap.Sim3d(1.0, pycolmap.Rotation3d(t[:3, :3]), t[:3, 3]))
    out: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as tmp:
        rec.write(tmp)
        for p in sorted(Path(tmp).iterdir()):
            out[f"sfm/{p.name}"] = p.read_bytes()
    kfs = keyframes.read(stages / "keyframes" / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    by_name = dict(zip(names, kfs, strict=True))
    rows = []
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        cfw = img.cam_from_world()
        t_cam = np.eye(4)
        t_cam[:3, :3] = cfw.rotation.matrix().T
        t_cam[:3, 3] = img.projection_center()
        rows.append(
            {
                "id": k.id,
                "image": img.name,
                "session": k.session,
                "floor": k.floor,
                "T_M_cam_cv": t_cam.reshape(-1).tolist(),
                "intrinsics": [k.fx, k.fy, k.cx, k.cy, k.w, k.h],
                "sharpness": k.sharpness,
                "t_ns": k.t_ns,
            }
        )
    out["keyframes.jsonl"] = "".join(json.dumps(r) + "\n" for r in rows).encode()
    out["features/local.h5"] = (stages / "features" / "local.h5").read_bytes()
    out["features/global.npy"] = (stages / "features" / "global.npy").read_bytes()
    out["features/keyframe_ids.json"] = mapstore.json_bytes([k.id for k in kfs])
    loc = stages / "localizability" / "localizability.jsonl"
    if loc.exists():
        out["localizability.jsonl"] = loc.read_bytes()
    out["frame.json"] = (stages / "frame" / "frame.json").read_bytes()
    out["qa.json"] = (stages / "qa" / "qa.json").read_bytes()
    if (run_dir / "run.json").exists():
        out["run.json"] = (run_dir / "run.json").read_bytes()
    return out


def publish(
    run_dir: Path,
    store_root: Path,
    building_id: str,
    label: str,
    cfg: PublishConfig | None = None,
    when: datetime | None = None,
) -> tuple[str, Path]:
    cfg = cfg or PublishConfig()
    when = when or datetime.now(UTC)
    draft, _ = bundle_files(run_dir, building_id, DRAFT, when, cfg)
    version = mapstore.map_version(building_id, label, draft)
    files, floors = bundle_files(run_dir, building_id, version, when, cfg)
    bundle = mapstore.render_bundle(files, building_id, version, floors, when)
    server = server_files(run_dir)
    for name in ("nav_graph.json", "text_anchors.json", "scene_graph.json"):
        server[name] = files[name]
    manifest = m.MapManifest(
        schema_version=SCHEMA_VERSION,
        building_id=building_id,
        map_version=version,
        created_at=when,
        floors=floors,
        files={n: mapstore.sha256(d) for n, d in sorted(server.items())},
        models=cfg.models,
        calibrators={"client": cfg.calibrator_version},
    )
    d = mapstore.MapStore(store_root).write(
        building_id, version, bundle, server, manifest
    )
    return version, d
