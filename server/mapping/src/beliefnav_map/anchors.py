"""Scene-text anchors (S7.6, P2.4; docs/08 §5).

1. Read the plates on the registered keyframes: docTR on every 2nd one
   (lines with confidence at least 0.85 and boxes at least 12 px high), or
   the server's vision-language model on every one (``reader="vlm"``).
2. Normalise: upper case, letters and digits only (``normalise_text``).
3. Lift to 3D: the median of the model's 3D points seen inside the box, or,
   with fewer than 5, the point nearest to the rays through the box centres
   of views of the same text taken close together.
4. Cluster by text and position (single linkage, 1 m) into anchors with a
   floor, a position, a normal pointing back to the readers, the number of
   views, a legibility range (90th percentile of reading distances), the
   character height and the mean OCR confidence. Anchors read only from
   far away, or with letters taller than a sign's, are dropped.
5. Classify: room code, name or generic sign.
6. Group the name readings of one plate (``nameplates``): a cabin plate
   with a teacher's name, or an office or lab sign, becomes a room label.

Positions are in the model frame; ``to_map`` carries them into M.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from beliefnav_core.config import TextAnchorConfig
from beliefnav_core.schemas import maps as m
from beliefnav_core.text import normalise_text
from beliefnav_map.keyframes import Keyframe


@dataclass
class Line:
    """One OCR text line of a keyframe, box in the stored image's pixels
    (x0, y0, x1, y1); ``height_px`` is the text height as read upright."""

    text: str
    conf: float
    box: list[float]
    height_px: float | None = None

    @property
    def text_height(self) -> float:
        return (
            self.height_px if self.height_px is not None else self.box[3] - self.box[1]
        )


@dataclass
class Obs:
    keyframe: str
    text_raw: str
    text_norm: str
    conf: float
    box_h_px: float
    fy: float
    floor: int | None
    camera: list[float]
    ray: list[float]
    xyz: list[float] | None
    image: str = ""
    box: list[float] | None = None


def keep(line: Line, cfg: TextAnchorConfig) -> bool:
    return (
        line.conf >= cfg.min_conf
        and line.text_height >= cfg.min_box_px
        and len(normalise_text(line.text)) >= cfg.min_chars
    )


def classify(text_norm: str, cfg: TextAnchorConfig) -> m.TextKind:
    if re.search(cfg.room_code_pattern, text_norm):
        return m.TextKind.ROOM_CODE
    if text_norm in cfg.generic_words:
        return m.TextKind.GENERIC
    return m.TextKind.NAME


def _is_name(text: str) -> bool:
    words = text.replace(".", " ").split()
    return 1 <= len(words) <= 5 and all(w.isalpha() for w in words)


def _tidy(text: str, titles: tuple[str, ...]) -> str:
    """ "Rashmi .K.B" becomes "Rashmi K B"; "Dr.Sheela SV" becomes
    "Dr. Sheela SV"."""
    words = [w for w in re.split(r"[.\s]+", text.strip()) if w]
    if words and words[0].upper() in titles:
        words[0] += "."
    return " ".join(words)


def nameplates(
    anchors: list[m.TextAnchor], cfg: TextAnchorConfig
) -> list[dict[str, Any]]:
    """Room labels from plates: one entry per plate with the floor, the
    position, the label and the anchors read on it."""
    names = [a for a in anchors if a.kind == m.TextKind.NAME]
    out: list[dict[str, Any]] = []
    for f in sorted({a.floor for a in names}):
        on = [a for a in names if a.floor == f]
        pts = np.array([[a.xyz[0], a.xyz[2]] for a in on])
        for idx in components(pts, cfg.nameplate_cluster_m):
            group = [on[i] for i in idx]
            words = {
                a.id: set(a.text_raw.upper().replace(".", " ").split()) for a in group
            }
            has_designation = any(
                w.startswith(d)
                for ws in words.values()
                for w in ws
                for d in cfg.nameplate_designations
            )
            picked: list[m.TextAnchor] = []
            for a in sorted(group, key=lambda a: (-a.n_obs, -a.ocr_conf)):
                upper = a.text_raw.upper()
                first = upper.replace(".", " ").split()[0]
                titled = first in cfg.nameplate_titles and _is_name(a.text_raw)
                room = any(w in upper for w in cfg.nameplate_room_words)
                designation = any(
                    w.startswith(d)
                    for w in words[a.id]
                    for d in cfg.nameplate_designations
                )
                stop = cfg.nameplate_not_names + cfg.nameplate_designations
                plain = (
                    has_designation
                    and not designation
                    and _is_name(a.text_raw)
                    and not any(w in stop for w in words[a.id])
                    and not any(a.text_norm in w for w in stop)
                )
                if not (titled or room or plain):
                    continue
                # Of two readings of one name keep the longer ("Dr. ANITHA
                # H M" over "Dr. ANI").
                same = [
                    b
                    for b in picked
                    if a.text_norm in b.text_norm or b.text_norm in a.text_norm
                ]
                if same:
                    if len(a.text_norm) > len(same[0].text_norm):
                        picked[picked.index(same[0])] = a
                    continue
                picked.append(a)
            if not picked:
                continue
            picked = picked[: cfg.nameplate_max_names]
            xz = np.median(pts[idx], axis=0)
            out.append(
                {
                    "floor": f,
                    "xyz": [
                        float(xz[0]),
                        float(np.median([a.xyz[1] for a in group])),
                        float(xz[1]),
                    ],
                    "label": ", ".join(
                        _tidy(a.text_raw, cfg.nameplate_titles) for a in picked
                    ),
                    "anchor_ids": sorted(a.id for a in group),
                }
            )
    return out


# OCR (GPU).


def upright_box(box, k: int, w: int, h: int) -> list[float]:
    """A box found in ``np.rot90(image, k)``, in the stored image's pixels."""
    from beliefnav_map.features import unrotate_points

    x0, y0, x1, y1 = box
    pts = unrotate_points(np.array([[x0, y0], [x1, y1]]), k, w, h)
    return [float(min(pts[:, 0])), float(min(pts[:, 1])),
            float(max(pts[:, 0])), float(max(pts[:, 1]))]  # fmt: skip


def ocr(
    images: list[str], cfg: TextAnchorConfig, turns: list[int] | None = None
) -> list[list[Line]]:
    """Text lines per image. ``turns``: quarter turns that make each image
    upright (``features.upright_turns``); the phone records the sensor's
    landscape frames while held upright, and the reader expects upright
    text. Boxes are returned in the stored image's pixels."""
    import torch
    from doctr.models import ocr_predictor
    from PIL import Image

    turns = turns or [0] * len(images)
    model = ocr_predictor(
        det_arch=cfg.det_arch, reco_arch=cfg.reco_arch, pretrained=True
    )
    if torch.cuda.is_available():
        model = model.cuda()
    model = model.eval()
    out: list[list[Line]] = []
    with torch.inference_mode():
        for i in range(0, len(images), cfg.batch):
            arrs, sizes = [], []
            for p, k in zip(
                images[i : i + cfg.batch], turns[i : i + cfg.batch], strict=True
            ):
                with Image.open(p) as im:
                    a = np.asarray(im.convert("RGB"))
                sizes.append((a.shape[1], a.shape[0], k))
                arrs.append(np.ascontiguousarray(np.rot90(a, k)))
            res = model(arrs)
            for page, arr, (w, h, k) in zip(res.pages, arrs, sizes, strict=True):
                rh, rw = arr.shape[:2]
                lines = []
                for block in page.blocks:
                    for ln in block.lines:
                        if not ln.words:
                            continue
                        (x0, y0), (x1, y1) = ln.geometry
                        box = upright_box([x0 * rw, y0 * rh, x1 * rw, y1 * rh], k, w, h)
                        lines.append(
                            Line(
                                " ".join(wd.value for wd in ln.words),
                                float(min(wd.confidence for wd in ln.words)),
                                box,
                                height_px=float((y1 - y0) * rh),
                            )
                        )
                out.append(lines)
    return out


def parse_vlm(text: str, w: int, h: int, k: int) -> list[Line]:
    """Lines from the vision-language reader's JSON answer for an image of
    ``w`` x ``h`` stored pixels shown turned by ``k``. A sign of several lines
    ("Dr. ROOPA R" over "ASSOCIATE PROFESSOR") becomes one Line per text line,
    splitting its box evenly, so a name and a designation are read apart."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`").removeprefix("json").strip()
    try:
        items = json.loads(t)
    except json.JSONDecodeError:
        return []
    rw, rh = (h, w) if k % 2 else (w, h)
    out: list[Line] = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        box, txt = it.get("bbox_2d"), it.get("text")
        if not isinstance(txt, str) or not isinstance(box, list) or len(box) != 4:
            continue
        try:
            x0, y0, x1, y1 = (float(v) for v in box)
        except (TypeError, ValueError):
            continue
        x0, x1 = sorted((x0 * rw / 1000, x1 * rw / 1000))
        y0, y1 = sorted((y0 * rh / 1000, y1 * rh / 1000))
        rows = [r.strip() for r in txt.splitlines() if r.strip()]
        for j, row in enumerate(rows):
            ya = y0 + (y1 - y0) * j / len(rows)
            yb = y0 + (y1 - y0) * (j + 1) / len(rows)
            out.append(
                Line(
                    row, 1.0, upright_box([x0, ya, x1, yb], k, w, h), height_px=yb - ya
                )
            )
    return out


def vlm_read(
    images: list[str], cfg: TextAnchorConfig, turns: list[int] | None = None
) -> list[list[Line]]:
    """Plate lines per image from the vision-language model served by vLLM
    (``cfg.vlm_url``). Images are sent upright; boxes come back in the
    stored image's pixels. The model gives no confidence: a reading counts
    through the number of views that agree (``vlm_min_views``)."""
    import base64
    import io
    from concurrent.futures import ThreadPoolExecutor

    import httpx
    from PIL import Image

    turns = turns or [0] * len(images)

    def one(arg: tuple[str, int]) -> list[Line]:
        path, k = arg
        with Image.open(path) as im:
            w, h = im.size
            up = im.convert("RGB").rotate(90 * k, expand=True)
        buf = io.BytesIO()
        up.save(buf, "JPEG", quality=cfg.vlm_jpeg_quality)
        url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        body = {
            "model": cfg.vlm_model,
            "temperature": 0,
            "max_tokens": cfg.vlm_max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": url}},
                        {"type": "text", "text": cfg.vlm_prompt},
                    ],
                }
            ],
        }
        r = httpx.post(cfg.vlm_url, json=body, timeout=cfg.vlm_timeout_s)
        r.raise_for_status()
        return parse_vlm(r.json()["choices"][0]["message"]["content"], w, h, k)

    with ThreadPoolExecutor(cfg.vlm_concurrency) as pool:
        return list(pool.map(one, zip(images, turns, strict=True)))


# Lifting and clustering (numpy only).


def nearest_point(cams: np.ndarray, rays: np.ndarray) -> tuple[np.ndarray, float]:
    """Least-squares point closest to the lines ``cams + t rays`` and the
    mean distance from it to them."""
    a = np.zeros((3, 3))
    b = np.zeros(3)
    for c, d in zip(cams, rays, strict=True):
        p = np.eye(3) - np.outer(d, d)
        a += p
        b += p @ c
    x = np.linalg.lstsq(a, b, rcond=None)[0]
    dist = [
        np.linalg.norm((np.eye(3) - np.outer(d, d)) @ (x - c))
        for c, d in zip(cams, rays, strict=True)
    ]
    return x, float(np.mean(dist))


def components(points: np.ndarray, eps: float) -> list[list[int]]:
    """Single-linkage groups of points closer than ``eps``."""
    n = len(points)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    if n:
        d = np.linalg.norm(points[:, None] - points[None], axis=-1)
        for i, j in zip(*np.nonzero(np.triu(d < eps, 1)), strict=True):
            parent[find(int(i))] = find(int(j))
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def triangulate_unlifted(obs: list[Obs], cfg: TextAnchorConfig) -> None:
    """Give a position to views without enough 3D points, from the rays of
    nearby views of the same text."""
    by_text: dict[str, list[Obs]] = {}
    for o in obs:
        if o.xyz is None:
            by_text.setdefault(o.text_norm, []).append(o)
    for group in by_text.values():
        cams = np.array([o.camera for o in group])
        for idx in components(cams, cfg.triangulate_max_camera_m):
            if len(idx) < 2:
                continue
            c = cams[idx]
            r = np.array([group[i].ray for i in idx])
            x, res = nearest_point(c, r)
            in_front = all(((x - ci) @ ri) > 0 for ci, ri in zip(c, r, strict=True))
            if res <= cfg.max_ray_residual_m and in_front:
                for i in idx:
                    group[i].xyz = x.tolist()


def build(obs: list[Obs], cfg: TextAnchorConfig) -> list[m.TextAnchor]:
    """Anchors in the model frame from lifted views."""
    triangulate_unlifted(obs, cfg)
    by_text: dict[str, list[Obs]] = {}
    for o in obs:
        if o.xyz is not None:
            by_text.setdefault(o.text_norm, []).append(o)
    anchors: list[m.TextAnchor] = []
    for text, group in sorted(by_text.items()):
        pts = np.array([o.xyz for o in group])
        for n, idx in enumerate(components(pts, cfg.cluster_eps_m)):
            mem = [group[i] for i in idx]
            if cfg.reader == "vlm" and len(mem) < cfg.vlm_min_views:
                continue
            floors = Counter(o.floor for o in mem if o.floor is not None)
            if not floors:
                continue
            xyz = np.median(pts[idx], axis=0)
            cams = np.array([o.camera for o in mem])
            to_cam = cams - xyz
            to_cam[:, 1] = 0.0
            dist = np.linalg.norm(cams - xyz, axis=1)
            unit = to_cam / np.maximum(np.linalg.norm(to_cam, axis=1)[:, None], 1e-9)
            normal = unit.mean(0)
            normal /= max(float(np.linalg.norm(normal)), 1e-9)
            box_m = [o.box_h_px * d / o.fy for o, d in zip(mem, dist, strict=True)]
            char_h = float(np.median(box_m))
            if dist.min() > cfg.max_reader_distance_m or char_h > cfg.max_char_height_m:
                continue
            floor = floors.most_common(1)[0][0]
            anchors.append(
                m.TextAnchor(
                    id=f"ta_f{floor}_{text}_{n}",
                    text_raw=Counter(o.text_raw for o in mem).most_common(1)[0][0],
                    text_norm=text,
                    kind=classify(text, cfg),
                    floor=floor,
                    xyz=xyz.tolist(),
                    normal=normal.tolist(),
                    n_obs=len(mem),
                    legibility_m=float(np.percentile(dist, cfg.legibility_percentile)),
                    char_height_m=char_h,
                    ocr_conf=float(np.mean([o.conf for o in mem])),
                )
            )
    return anchors


def to_map(anchors: list[m.TextAnchor], t: np.ndarray) -> list[m.TextAnchor]:
    """The anchors carried into M by a rigid ``T_M_from_model``."""
    r, s = t[:3, :3], t[:3, 3]
    return [
        a.model_copy(
            update={
                "xyz": (r @ np.asarray(a.xyz) + s).tolist(),
                "normal": (r @ np.asarray(a.normal)).tolist(),
            }
        )
        for a in anchors
    ]


# From a run.


def observations(
    rec, kfs: list[Keyframe], names: list[str], lines: dict[str, list[Line]], cfg
) -> list[Obs]:
    """Views of kept text lines on registered keyframes, lifted where the
    model has enough points inside the box."""
    by_name = dict(zip(names, kfs, strict=True))
    iid_of = {rec.image(i).name: i for i in rec.reg_image_ids()}
    out = []
    for name, ls in lines.items():
        if name not in iid_of:
            continue
        k = by_name[name]
        img = rec.image(iid_of[name])
        cfw = img.cam_from_world()
        r_wc = cfw.rotation.matrix().T
        cam = np.asarray(img.projection_center())
        xy = np.array([p.xy for p in img.points2D]) if len(img.points2D) else None
        pid = np.array([p.point3D_id if p.has_point3D() else -1 for p in img.points2D])
        for ln in ls:
            if not keep(ln, cfg):
                continue
            x0, y0, x1, y1 = ln.box
            u, v = (x0 + x1) / 2, (y0 + y1) / 2
            d = r_wc @ np.array([(u - k.cx) / k.fx, (v - k.cy) / k.fy, 1.0])
            d /= np.linalg.norm(d)
            xyz = None
            if xy is not None:
                inside = (
                    (xy[:, 0] >= x0) & (xy[:, 0] <= x1)
                    & (xy[:, 1] >= y0) & (xy[:, 1] <= y1) & (pid >= 0)
                )  # fmt: skip
                if inside.sum() >= cfg.min_points:
                    pts = np.array([rec.point3D(int(i)).xyz for i in pid[inside]])
                    xyz = np.median(pts, axis=0).tolist()
            out.append(
                Obs(
                    keyframe=k.id,
                    text_raw=ln.text,
                    text_norm=normalise_text(ln.text),
                    conf=ln.conf,
                    box_h_px=ln.text_height,
                    fy=k.fy,
                    floor=k.floor,
                    camera=cam.tolist(),
                    ray=d.tolist(),
                    xyz=xyz,
                    image=k.image,
                    box=list(ln.box),
                )
            )
    return out


def write_lines(lines: dict[str, list[Line]], path: Path) -> None:
    path.write_text(
        "".join(
            json.dumps({"image": n, "lines": [asdict(x) for x in ls]}) + "\n"
            for n, ls in lines.items()
        ),
        encoding="utf-8",
    )


def read_lines(path: Path) -> dict[str, list[Line]]:
    out = {}
    for row in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(row)
        out[r["image"]] = [Line(**x) for x in r["lines"]]
    return out


def best_views(
    anchors_model: list[m.TextAnchor], obs: list[Obs], cfg: TextAnchorConfig
) -> dict[str, Obs]:
    """Per anchor (model frame), its view with the tallest text box."""
    out = {}
    for a in anchors_model:
        near = [
            o
            for o in obs
            if o.text_norm == a.text_norm
            and o.xyz is not None
            and np.linalg.norm(np.asarray(o.xyz) - a.xyz) <= cfg.cluster_eps_m
        ]
        if near:
            out[a.id] = max(near, key=lambda o: o.box_h_px)
    return out


def review_html(anchors_map: list[m.TextAnchor], views: dict[str, Obs]) -> str:
    """A page with every anchor and a crop of its best view, for the manual
    plate check of P2.4."""
    import base64
    import html
    import io

    from PIL import Image

    rows = []
    for a in sorted(anchors_map, key=lambda a: (a.floor, a.kind, a.text_norm)):
        img = ""
        v = views.get(a.id)
        if v is not None and v.box:
            with Image.open(v.image) as im:
                x0, y0, x1, y1 = v.box
                pad = 0.6 * (y1 - y0)
                crop = im.crop((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad))
                crop.thumbnail((360, 160))
                buf = io.BytesIO()
                crop.convert("RGB").save(buf, format="JPEG", quality=80)
            b64 = base64.b64encode(buf.getvalue()).decode()
            img = f"<img alt='' src='data:image/jpeg;base64,{b64}'>"
        x, y, z = a.xyz
        rows.append(
            f"<tr><td>{a.floor}</td><td>{a.kind}</td>"
            f"<td>{html.escape(a.text_raw)}</td><td>{html.escape(a.text_norm)}</td>"
            f"<td>{a.n_obs}</td><td>{a.legibility_m:.1f}</td>"
            f"<td>{x:.1f}, {y:.1f}, {z:.1f}</td><td>{img}</td></tr>"
        )
    head = (
        "<tr><th>floor</th><th>kind</th><th>text</th><th>normalised</th>"
        "<th>views</th><th>legible to, m</th><th>x, y, z in M</th><th>view</th></tr>"
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>Text anchors</title><style>body{font-family:system-ui,sans-serif;"
        "margin:1rem;color:#1f2328;background:#fff}table{border-collapse:collapse}"
        "td,th{border:1px solid #d0d7de;padding:.25rem .4rem;text-align:left}"
        "</style></head><body>"
        f"<h1>Text anchors: {len(anchors_map)}</h1><table>{head}{''.join(rows)}"
        "</table></body></html>\n"
    )
