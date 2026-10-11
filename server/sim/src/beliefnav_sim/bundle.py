"""Pieces shared by the synthetic building generators: the bundle container,
text legibility, view signatures and writing a bundle with its manifest."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Sequence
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


def view_direction(heading: float) -> np.ndarray:
    """Horizontal viewing direction in M for a camera heading."""
    return fr.view_direction(heading)


def _in_view(
    eye: np.ndarray,
    look: np.ndarray,
    xyz: Any,
    normal: Any,
    max_range: float,
    half_fov: float,
    max_facing: float,
) -> bool:
    to = np.asarray(xyz) - eye
    dist = float(np.linalg.norm(to))
    if dist == 0.0 or dist > max_range:
        return False
    u = to / dist
    if math.acos(np.clip(u @ look, -1.0, 1.0)) > half_fov:
        return False
    return math.acos(np.clip(-u @ np.asarray(normal), -1.0, 1.0)) <= max_facing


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
    return [
        a.id
        for a in anchors
        if a.floor == floor
        and _in_view(
            eye,
            look,
            a.xyz,
            a.normal,
            a.legibility_m * range_scale,
            half_fov,
            max_facing,
        )
    ]


@dataclass(frozen=True)
class Landmark:
    """A large, distinctive wall feature (a mural or plaque). It is visible
    from far away and unique, so every view that contains it looks unlike
    any other view."""

    id: str
    floor: int
    xyz: tuple[float, float, float]
    normal: tuple[float, float, float]
    range_m: float
    weight: float


def visible_landmarks(
    spec: Any, landmarks: Sequence[Landmark], floor: int, eye: np.ndarray, yaw: float
) -> list[Landmark]:
    look = view_direction(yaw)
    max_facing = math.radians(BeliefConfig().text.max_facing_deg)
    half_fov = math.radians(spec.camera_half_fov_deg)
    return [
        lm
        for lm in landmarks
        if lm.floor == floor
        and _in_view(eye, look, lm.xyz, lm.normal, lm.range_m, half_fov, max_facing)
    ]


def _seed_of(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def _grid_key(n: m.NavNode, b: int) -> tuple[int, ...]:
    return (round(n.xyz[0]), round(n.xyz[2]), b)


def _along_x(n: m.NavNode, look: np.ndarray) -> float:
    return abs(float(look[0]))


def view_signatures(
    spec: Any,
    version: str,
    nav: m.NavGraph,
    anchors: m.TextAnchorSet,
    key: Callable[[m.NavNode, int], tuple[int, ...]] = _grid_key,
    along: Callable[[m.NavNode, np.ndarray], float] = _along_x,
    landmarks: Sequence[Landmark] = (),
) -> m.ViewSignatureSet:
    """Synthetic view signatures for every corridor node and heading bin.

    Views with the same appearance ``key`` share a base descriptor: by
    default the key is the position and heading bin, so a place looks the
    same on every floor. Each floor adds small noise, ``spec.place_noise``
    (when present) adds local details shared by the floors, and visible
    landmarks add a strong unique component. Views along a corridor are more
    localizable than views of a wall; legible text and landmarks add to it.
    """
    bins = ActiveConfig().heading_bins
    place_noise = float(getattr(spec, "place_noise", 0.0))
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
            base = np.random.default_rng([spec.seed, *key(n, b)]).normal(
                size=spec.descriptor_dim
            )
            noise = np.random.default_rng([spec.seed, ix, iz, b, n.floor]).normal(
                size=spec.descriptor_dim
            )
            vec = base + spec.floor_noise * noise
            if place_noise > 0.0:
                local = np.random.default_rng([spec.seed, ix, iz, b, 0, 1]).normal(
                    size=spec.descriptor_dim
                )
                vec = vec + place_noise * local
            seen = visible_landmarks(spec, landmarks, n.floor, eye, yaw)
            for lm in seen:
                u = np.random.default_rng([spec.seed, _seed_of(lm.id)]).normal(
                    size=spec.descriptor_dim
                )
                vec = vec + lm.weight * u / np.linalg.norm(u)
            vec /= np.linalg.norm(vec)
            look = view_direction(yaw)
            text = legible_anchors(spec, anchors.anchors, n.floor, eye, yaw)
            loc = min(
                0.95,
                0.35 + 0.45 * along(n, look) + 0.1 * len(text) + 0.15 * len(seen),
            )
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
