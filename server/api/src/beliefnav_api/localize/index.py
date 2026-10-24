"""One map version loaded for localization (docs/06 §3.1): the keyframes in
the model with their global descriptors, floors and places, the link from
each keyframe's keypoints to the model's 3D points, and the local features
read on demand from ``features/local.h5``."""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from beliefnav_core import points as point_filter
from beliefnav_core.config import LocalizationConfig, PublishConfig


@dataclass
class MapIndex:
    map_version: str
    names: list[str]  # image names in the model and in local.h5
    desc: np.ndarray  # K x D float32, unit rows, in ``names`` order
    floors: np.ndarray  # K
    places: list[str]  # K: nearest navigation node on the keyframe's floor
    centers: np.ndarray  # K x 3 camera centres in M
    point_ids: list[np.ndarray]  # K: point3D id per keypoint, -1 for none
    xyz: dict[int, np.ndarray]  # point3D id -> position in M (kept points)
    nodes: dict[int, tuple[list[str], np.ndarray]]  # floor -> (ids, x z)
    floor_y: dict[int, float]
    local_h5: Path
    cache_size: int

    def __post_init__(self) -> None:
        self._cache: OrderedDict[int, dict] = OrderedDict()
        self._lock = threading.Lock()
        self._stored: dict[int, tuple] = {}

    @classmethod
    def load(
        cls,
        vdir: Path,
        cfg: LocalizationConfig | None = None,
        pub: PublishConfig | None = None,
    ) -> MapIndex:
        import pycolmap

        cfg = cfg or LocalizationConfig()
        manifest = json.loads((vdir / "manifest.json").read_text())
        rows = [
            json.loads(line)
            for line in (vdir / "keyframes.jsonl").read_text().splitlines()
            if line.strip()
        ]
        ids = json.loads((vdir / "features" / "keyframe_ids.json").read_text())
        g = np.load(vdir / "features" / "global.npy").astype(np.float32)
        row_of = {k: i for i, k in enumerate(ids)}
        rec = pycolmap.Reconstruction(str(vdir / "sfm"))
        image_of = {img.name: img for img in rec.images.values()}
        rows = [r for r in rows if r["image"] in image_of and r["id"] in row_of]
        desc = g[[row_of[r["id"]] for r in rows]]
        desc /= np.maximum(np.linalg.norm(desc, axis=1, keepdims=True), 1e-12)
        centers = np.array(
            [np.asarray(r["T_M_cam_cv"]).reshape(4, 4)[:3, 3] for r in rows]
        )

        pts = list(rec.points3D.items())
        xyz = np.array([p.xyz for _, p in pts]).reshape(-1, 3)
        keep = np.ones(len(pts), dtype=bool)
        if cfg.filter_stray_points and len(pts):
            cams = np.array(
                [rec.image(i).projection_center() for i in rec.reg_image_ids()]
            )
            keep = point_filter.keep_mask(
                xyz,
                cams,
                np.array([p.track.length() for _, p in pts]),
                np.array([p.error for _, p in pts]),
                pub or PublishConfig(),
            )
        kept = {pid: xyz[i] for i, (pid, _) in enumerate(pts) if keep[i]}
        point_ids = []
        for r in rows:
            img = image_of[r["image"]]
            p = np.array(
                [(q.point3D_id if q.has_point3D() else -1) for q in img.points2D],
                dtype=np.int64,
            )
            p[[pid not in kept for pid in p]] = -1
            point_ids.append(p)

        nav = json.loads((vdir / "nav_graph.json").read_text())
        nodes: dict[int, tuple[list[str], np.ndarray]] = {}
        for f in sorted({n["floor"] for n in nav["nodes"]}):
            on = [n for n in nav["nodes"] if n["floor"] == f]
            nodes[f] = (
                [n["id"] for n in on],
                np.array([[n["xyz"][0], n["xyz"][2]] for n in on]),
            )
        frame = json.loads((vdir / "frame.json").read_text())
        floor_y = {int(k): float(v) for k, v in frame["floor_y_m"].items()}
        floors = keyframe_floors([r["floor"] for r in rows], centers[:, 1], floor_y)
        places = []
        for f, c in zip(floors, centers, strict=True):
            ids_f, xz = nodes.get(int(f), ([], np.zeros((0, 2))))
            places.append(
                ids_f[int(np.argmin(np.linalg.norm(xz - c[[0, 2]], axis=1)))]
                if len(ids_f)
                else f"floor_{f}"
            )
        out = cls(
            map_version=manifest["map_version"],
            names=[r["image"] for r in rows],
            desc=desc,
            floors=floors,
            places=places,
            centers=centers,
            point_ids=point_ids,
            xyz=kept,
            nodes=nodes,
            floor_y=floor_y,
            local_h5=vdir / "features" / "local.h5",
            cache_size=cfg.local_feature_cache,
        )
        if cfg.preload_local_features:
            out.preload()
        return out

    def preload(self) -> None:
        """Every keyframe's local features in memory (float16), read in one
        pass over the HDF5 file."""
        import h5py

        with h5py.File(self.local_h5, "r") as fd:
            for j, name in enumerate(self.names):
                g = fd[name]
                self._stored[j] = (
                    g["keypoints"][()].astype(np.float32),
                    np.ascontiguousarray(g["descriptors"][()].T, dtype=np.float16),
                    g["image_size"][()],
                )

    def local(self, j: int) -> dict:
        """Local features of keyframe ``j`` (keypoints, descriptors N x D,
        image_size), kept in a small LRU cache."""
        import h5py

        stored = self._stored.get(j)
        if stored is not None:
            kp, desc, size = stored
            return {"keypoints": kp, "descriptors": desc, "image_size": size}
        with self._lock:
            if j in self._cache:
                self._cache.move_to_end(j)
                return self._cache[j]
        with h5py.File(self.local_h5, "r") as fd:
            g = fd[self.names[j]]
            f = {
                "keypoints": g["keypoints"][()].astype(np.float32),
                "descriptors": g["descriptors"][()].T.astype(np.float32),
                "image_size": g["image_size"][()],
            }
        with self._lock:
            self._cache[j] = f
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return f

    def nearest_node(self, floor: int, xyz: np.ndarray) -> str:
        ids, xz = self.nodes.get(floor, ([], np.zeros((0, 2))))
        if not ids:
            return f"floor_{floor}"
        return ids[int(np.argmin(np.linalg.norm(xz - np.asarray(xyz)[[0, 2]], axis=1)))]

    def floor_of(self, y: float, fallback: int) -> int:
        """The floor whose level is nearest below a camera at height ``y``."""
        return floor_below(self.floor_y, y, fallback)


def floor_below(floor_y: dict[int, float], y: float, fallback: int) -> int:
    """The floor whose level is nearest below height ``y`` (the lowest floor
    when ``y`` is below all of them)."""
    if not floor_y:
        return fallback
    below = {f: v for f, v in floor_y.items() if v <= y}
    pool = below or floor_y
    return max(pool, key=lambda f: pool[f])


def keyframe_floors(
    floors: list[int | None], heights: np.ndarray, floor_y: dict[int, float]
) -> np.ndarray:
    """Integer floor per keyframe. Keyframes taken on a stair flight carry no
    floor in the map; they get the floor below their camera, so retrieval and
    place clustering always see an integer floor."""
    out = []
    for f, y in zip(floors, heights, strict=True):
        if f is None:
            if not floor_y:
                raise ValueError("a keyframe has no floor and the map no floor levels")
            f = floor_below(floor_y, float(y), 0)
        out.append(int(f))
    return np.array(out, dtype=np.int64)
