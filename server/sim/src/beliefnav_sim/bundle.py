"""Pieces shared by the synthetic building generators: the bundle container,
text legibility, view signatures and writing a bundle with its manifest."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import ActiveConfig, BeliefConfig
from beliefnav_core.schemas import SCHEMA_VERSION
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema

UPDATED = datetime(2026, 10, 11, tzinfo=UTC)
WEEKDAYS = [1, 2, 3, 4, 5]
WEEKDAYS_SAT = [1, 2, 3, 4, 5, 6]


@dataclass
class Building:
    """A synthetic building in client-bundle form, plus the generating spec."""

    spec: Any
    map_version: str
    nav: m.NavGraph
    scene: m.SceneGraph
    anchors: m.TextAnchorSet
    signatures: m.ViewSignatureSet
    places: m.PublicPlaceSet
    rasters: dict[int, m.FloorRaster]
    calibration: m.ClientCalibration
    wifi: m.WifiFingerprintSet | None = None


def normalise_text(text: str) -> str:
    """docs/08 §5: upper case, no spaces or hyphens in codes."""
    return "".join(ch for ch in text.upper() if ch.isalnum())


def legibility_m(spec: Any, char_height_m: float) -> float:
    """Reading range at the mapping resolution (docs/07 §3.4a)."""
    min_px = BeliefConfig().text.min_char_px
    return round(spec.legibility_focal_px * char_height_m / min_px, 6)


def view_direction(yaw: float) -> np.ndarray:
    """Viewing direction in M of an upright camera with this yaw.

    The C_gl camera looks down its -z axis.
    """
    return fr.rot_y(yaw) @ np.array([0.0, 0.0, -1.0])


def legible_anchors(
    spec: Any,
    anchors: list[m.TextAnchor],
    floor: int,
    eye: np.ndarray,
    yaw: float,
    range_scale: float = 1.0,
) -> list[str]:
    """Anchors within range, inside the field of view and facing the camera.

    ``range_scale`` scales every anchor's legibility range (for example for a
    lower-resolution frame).
    """
    look = view_direction(yaw)
    max_facing = math.radians(BeliefConfig().text.max_facing_deg)
    half_fov = math.radians(spec.camera_half_fov_deg)
    out = []
    for a in anchors:
        if a.floor != floor:
            continue
        to = np.asarray(a.xyz) - eye
        dist = float(np.linalg.norm(to))
        if dist == 0.0 or dist > a.legibility_m * range_scale:
            continue
        u = to / dist
        if math.acos(np.clip(u @ look, -1.0, 1.0)) > half_fov:
            continue
        if math.acos(np.clip(-u @ np.asarray(a.normal), -1.0, 1.0)) > max_facing:
            continue
        out.append(a.id)
    return out


def view_signatures(
    spec: Any, version: str, nav: m.NavGraph, anchors: m.TextAnchorSet
) -> m.ViewSignatureSet:
    """Synthetic view signatures for every corridor node and heading bin.

    The view at a place looks the same on every floor: the base descriptor
    depends only on (x, z, bin), and each floor adds small noise. Views along
    the corridor are more localizable than views of a wall, and legible text
    adds to it.
    """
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
            ix, iz = round(n.xyz[0]), round(n.xyz[2])
            # Seed sequences need non-negative entries: corridors lie at x, z >= 0.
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


def dump(model: Schema) -> str:
    return json.dumps(model.to_json_dict(), indent=1) + "\n"


def render(b: Building) -> dict[str, str]:
    """File name to text, including the bundle manifest with file hashes."""
    files = {
        "spec.json": json.dumps(b.spec.model_dump(mode="json"), indent=1) + "\n",
        "nav_graph.json": dump(b.nav),
        "scene_graph.json": dump(b.scene),
        "text_anchors.json": dump(b.anchors),
        "view_signatures.json": dump(b.signatures),
        "poi_public.json": dump(b.places),
        "calibration_client.json": dump(b.calibration),
        **{f"floors/{f}.json": dump(r) for f, r in b.rasters.items()},
    }
    if b.wifi is not None:
        files["wifi_fingerprints.json"] = dump(b.wifi)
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
    return {**files, "manifest.json": dump(manifest)}
