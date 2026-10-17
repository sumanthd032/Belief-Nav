"""POI proposals v0 (S7.11, an early part of S12.1; docs/08 §6, D-0119).

1. OWLv2 (open-vocabulary detection) on every 2nd registered keyframe with a
   building vocabulary; boxes with a raw score of at least 0.2.
2. Each detection is lifted to 3D like a text anchor: the median of the
   model's points inside the box, or the point nearest to the rays through
   the box centres of nearby views of the same class.
3. Detections of one class closer than 1 m are clustered into a proposal
   with its floor, position, number of views, best score and best view.

Every proposal has status "proposed". None enters the navigation graph or
the client bundle until a person approves it in Map Studio (S8.5). The
detector score is raw, not a probability: it orders the review, nothing
else.
"""

from __future__ import annotations

import html
from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np

from beliefnav_core.config import PoiProposalConfig
from beliefnav_map.anchors import components, nearest_point
from beliefnav_map.keyframes import Keyframe

PROPOSED = "proposed"


@dataclass
class Detection:
    keyframe: str
    image: str
    label: str
    score: float
    box: list[float]  # pixels (x0, y0, x1, y1)
    floor: int | None
    camera: list[float]
    ray: list[float]
    xyz: list[float] | None = None


def detect(
    images: list[str], cfg: PoiProposalConfig, turns: list[int] | None = None
) -> list[list[tuple]]:
    """Per image: (label, score, box in the stored image's pixels) above
    ``min_score``, detected on the image turned upright by ``turns``."""
    import torch
    from PIL import Image
    from transformers import Owlv2ForObjectDetection, Owlv2Processor

    from beliefnav_map.anchors import upright_box

    proc = Owlv2Processor.from_pretrained(cfg.model_id, revision=cfg.model_revision)
    model = Owlv2ForObjectDetection.from_pretrained(
        cfg.model_id, revision=cfg.model_revision
    )
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(dev).eval()
    texts = [f"a photo of a {v}" for v in cfg.vocabulary]
    out: list[list[tuple]] = []
    turns = turns or [0] * len(images)
    with torch.inference_mode():
        for i in range(0, len(images), cfg.batch):
            ims, sizes = [], []
            for p, k in zip(
                images[i : i + cfg.batch], turns[i : i + cfg.batch], strict=True
            ):
                with Image.open(p) as im:
                    sizes.append((im.width, im.height, k))
                    ims.append(im.convert("RGB").rotate(90 * k, expand=True))
            inputs = proc(text=[texts] * len(ims), images=ims, return_tensors="pt")
            inputs = {k: v.to(dev) for k, v in inputs.items()}
            res = model(**inputs)
            # OWLv2 pads to a square: boxes are relative to the longer side.
            square = [(max(im.size), max(im.size)) for im in ims]
            post = proc.post_process_grounded_object_detection(
                res, threshold=cfg.min_score, target_sizes=square
            )
            for p, (w, h, k) in zip(post, sizes, strict=True):
                out.append(
                    [
                        (cfg.vocabulary[int(lab)], float(sc), upright_box(b, k, w, h))
                        for sc, lab, b in zip(
                            p["scores"].cpu(),
                            p["labels"].cpu(),
                            p["boxes"].cpu().tolist(),
                            strict=True,
                        )
                    ]
                )
            for im in ims:
                im.close()
    return out


def lift(rec, kfs: list[Keyframe], names: list[str], found, cfg) -> list[Detection]:
    """Detections on registered keyframes, lifted where the model has enough
    points inside the box. ``found``: image name to detections."""
    by_name = dict(zip(names, kfs, strict=True))
    iid_of = {rec.image(i).name: i for i in rec.reg_image_ids()}
    out = []
    for name, dets in found.items():
        if name not in iid_of:
            continue
        k = by_name[name]
        img = rec.image(iid_of[name])
        r_wc = img.cam_from_world().rotation.matrix().T
        cam = np.asarray(img.projection_center())
        pts2 = img.points2D
        xy = np.array([p.xy for p in pts2]) if len(pts2) else np.zeros((0, 2))
        pid = np.array([p.point3D_id if p.has_point3D() else -1 for p in pts2])
        for label, score, box in dets:
            x0, y0, x1, y1 = box
            x1, y1 = min(x1, k.w), min(y1, k.h)
            if y1 - y0 < cfg.min_box_px or x1 - x0 < cfg.min_box_px:
                continue
            u, v = (x0 + x1) / 2, (y0 + y1) / 2
            d = r_wc @ np.array([(u - k.cx) / k.fx, (v - k.cy) / k.fy, 1.0])
            d /= np.linalg.norm(d)
            inside = (
                (xy[:, 0] >= x0) & (xy[:, 0] <= x1)
                & (xy[:, 1] >= y0) & (xy[:, 1] <= y1) & (pid >= 0)
            )  # fmt: skip
            xyz = None
            if inside.sum() >= cfg.min_points:
                pts = np.array([rec.point3D(int(i)).xyz for i in pid[inside]])
                xyz = np.median(pts, axis=0).tolist()
            out.append(
                Detection(
                    k.id, k.image, label, score, [x0, y0, x1, y1], k.floor,
                    cam.tolist(), d.tolist(), xyz,
                )
            )  # fmt: skip
    return out


def triangulate_unlifted(dets: list[Detection], cfg: PoiProposalConfig) -> None:
    by_label: dict[str, list[Detection]] = {}
    for d in dets:
        if d.xyz is None:
            by_label.setdefault(d.label, []).append(d)
    for group in by_label.values():
        cams = np.array([d.camera for d in group])
        for idx in components(cams, cfg.triangulate_max_camera_m):
            if len(idx) < 2:
                continue
            c = cams[idx]
            r = np.array([group[i].ray for i in idx])
            x, res = nearest_point(c, r)
            ahead = all(((x - ci) @ ri) > 0 for ci, ri in zip(c, r, strict=True))
            if res <= cfg.max_ray_residual_m and ahead:
                for i in idx:
                    group[i].xyz = x.tolist()


def cluster(dets: list[Detection], cfg: PoiProposalConfig) -> list[dict]:
    """Proposals in the model frame, best first."""
    triangulate_unlifted(dets, cfg)
    by_label: dict[str, list[Detection]] = {}
    for d in dets:
        if d.xyz is not None:
            by_label.setdefault(d.label, []).append(d)
    out = []
    for label, group in sorted(by_label.items()):
        pts = np.array([d.xyz for d in group])
        for idx in components(pts, cfg.cluster_eps_m):
            mem = [group[i] for i in idx]
            if len({d.keyframe for d in mem}) < cfg.min_views:
                continue
            floors = Counter(d.floor for d in mem if d.floor is not None)
            if not floors:
                continue
            best = max(mem, key=lambda d: d.score)
            out.append(
                {
                    "label": label,
                    "floor": floors.most_common(1)[0][0],
                    "xyz": np.median(pts[idx], axis=0).tolist(),
                    "n_views": len({d.keyframe for d in mem}),
                    "score_max": best.score,
                    "score_mean": float(np.mean([d.score for d in mem])),
                    "best_view": {
                        "keyframe": best.keyframe,
                        "image": best.image,
                        "box": best.box,
                    },
                    "status": PROPOSED,
                }
            )
    out.sort(key=lambda p: (-p["score_max"], p["label"]))
    for i, p in enumerate(out):
        p["id"] = f"poi_f{p['floor']}_{i}"
    return out


def to_map(proposals: list[dict], t: np.ndarray) -> list[dict]:
    r, s = t[:3, :3], t[:3, 3]
    return [{**p, "xyz": (r @ np.asarray(p["xyz"]) + s).tolist()} for p in proposals]


def drop_plates(
    proposals: list[dict], anchors: list[dict], cfg: PoiProposalConfig
) -> tuple[list[dict], int]:
    """Proposals of a look-alike class that sit on a text anchor not
    reading EXIT are wall plates; they are dropped."""
    kept, dropped = [], 0
    for p in proposals:
        if p["label"] in cfg.plate_lookalikes:
            on = [
                a
                for a in anchors
                if a["floor"] == p["floor"]
                and np.hypot(a["xyz"][0] - p["xyz"][0], a["xyz"][2] - p["xyz"][2])
                <= cfg.plate_radius_m
            ]
            if on and not any("EXIT" in a["text_norm"] for a in on):
                dropped += 1
                continue
        kept.append(p)
    return kept, dropped


def recall(proposals: list[dict], taps: list[dict], cfg: PoiProposalConfig) -> dict:
    """``taps``: {"note", "floor", "xyz"} in M. A tap whose note contains a
    key of ``tap_classes`` is found when a proposal of one of its classes on
    its floor lies within ``recall_m``."""
    rows = []
    for t in taps:
        note = (t["note"] or "").lower()
        keys = [k for k in cfg.tap_classes if k in note]
        if not keys:
            continue
        classes = set(cfg.tap_classes[keys[0]])
        here = np.asarray(t["xyz"])[[0, 2]]
        dist = [
            float(np.linalg.norm(np.asarray(p["xyz"])[[0, 2]] - here))
            for p in proposals
            if p["label"] in classes and p["floor"] == t["floor"]
        ]
        nearest = min(dist, default=None)
        rows.append(
            {
                "note": t["note"],
                "floor": t["floor"],
                "classes": sorted(classes),
                "found": nearest is not None and nearest <= cfg.recall_m,
                "nearest_m": nearest,
            }
        )
    found = sum(r["found"] for r in rows)
    return {"taps": len(rows), "found": found, "rows": rows}


def review_html(proposals: list[dict], summary: dict) -> str:
    import base64
    import io

    from PIL import Image

    rows = []
    for p in proposals:
        v = p["best_view"]
        with Image.open(v["image"]) as im:
            x0, y0, x1, y1 = v["box"]
            pad = 0.25 * max(x1 - x0, y1 - y0)
            crop = im.crop((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad))
            crop.thumbnail((260, 200))
            buf = io.BytesIO()
            crop.convert("RGB").save(buf, format="JPEG", quality=80)
        b64 = base64.b64encode(buf.getvalue()).decode()
        x, y, z = p["xyz"]
        rows.append(
            f"<tr><td>{html.escape(p['id'])}</td><td>{p['floor']}</td>"
            f"<td>{html.escape(p['label'])}</td><td>{p['score_max']:.2f}</td>"
            f"<td>{p['n_views']}</td><td>{x:.1f}, {y:.1f}, {z:.1f}</td>"
            f"<td>{p['status']}</td>"
            f"<td><img alt='' src='data:image/jpeg;base64,{b64}'></td></tr>"
        )
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(summary["by_label"].items()))
    rec = summary.get("recall", {})
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        "<title>POI proposals</title><style>body{font-family:system-ui,sans-serif;"
        "margin:1rem;color:#1f2328;background:#fff}table{border-collapse:collapse}"
        "td,th{border:1px solid #d0d7de;padding:.25rem .4rem;text-align:left}"
        "</style></head><body>"
        f"<h1>POI proposals: {len(proposals)} (all {PROPOSED}, D-0119)</h1>"
        f"<p>{html.escape(counts)}. Scan-time taps found: {rec.get('found', 0)} of "
        f"{rec.get('taps', 0)}. Scores are raw detector scores, not probabilities."
        "</p><table><tr><th>id</th><th>floor</th><th>class</th><th>score</th>"
        "<th>views</th><th>x, y, z in M</th><th>status</th><th>best view</th></tr>"
        f"{''.join(rows)}</table></body></html>\n"
    )


def as_rows(dets: list[Detection]) -> str:
    import json

    return "".join(json.dumps(asdict(d)) + "\n" for d in dets)
