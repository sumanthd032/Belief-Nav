"""Pseudo ground truth for held-out queries (S9.2, docs/10 P3.2, docs/09
§3.1).

A joint reconstruction of the mapping walk (S1) and the held-out walks (S2)
is made with the same pipeline as the map, but the map itself never sees
S2. The joint model is carried into the map frame M by a similarity fitted
on the S1 cameras both models share. Each S2 keyframe's pose in M is its
truth; its uncertainty combines the pose covariance from its own
observations in the joint model with the residual of that fit.

Run from ``server/``:
    uv run --group gpu python -m beliefnav_eval.ground_truth \\
        --run RUN_DIR --map MAP_VERSION_DIR --held-out SESSION_ID... --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from beliefnav_api.localize.geometry import pose_covariance


def umeyama(src: np.ndarray, dst: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Similarity ``dst ~ s R src + t`` (least squares), as (s, R, t)."""
    mu_s, mu_d = src.mean(0), dst.mean(0)
    a, b = src - mu_s, dst - mu_d
    u, d, vt = np.linalg.svd(b.T @ a / len(src))
    e = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        e[2, 2] = -1
    r = u @ e @ vt
    s = float(np.trace(np.diag(d) @ e) / (a**2).sum(axis=1).mean())
    return s, r, mu_d - s * r @ mu_s


def robust_umeyama(
    src: np.ndarray, dst: np.ndarray, rounds: int = 3, k: float = 3.0
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Umeyama refitted without points beyond ``k`` times the median residual;
    returns (s, R, t, residuals of all points)."""
    keep = np.ones(len(src), dtype=bool)
    for _ in range(rounds):
        s, r, t = umeyama(src[keep], dst[keep])
        res = np.linalg.norm((s * (r @ src.T)).T + t - dst, axis=1)
        keep = res <= max(k * float(np.median(res[keep])), 1e-6)
    return s, r, t, res


def build(run: Path, map_dir: Path, held_out: list[str], out: Path) -> dict:
    import pycolmap

    from beliefnav_map import features, keyframes

    st = run / "stages"
    kfs = keyframes.read(st / "keyframes" / "keyframes.jsonl")
    _, names = features.image_names(kfs)
    by_name = dict(zip(names, kfs, strict=True))
    rec = pycolmap.Reconstruction(str(st / "reconstruct" / "model"))
    rows = [
        json.loads(line)
        for line in (map_dir / "keyframes.jsonl").read_text().splitlines()
        if line.strip()
    ]
    in_map = {(r["session"], r["t_ns"]): r for r in rows}

    src, dst, s2 = [], [], []
    for iid in rec.reg_image_ids():
        img = rec.image(iid)
        k = by_name[img.name]
        c = np.asarray(img.projection_center())
        key = (k.session, k.t_ns)
        if k.session in held_out:
            s2.append((img, k))
        elif key in in_map:
            src.append(c)
            dst.append(np.asarray(in_map[key]["T_M_cam_cv"]).reshape(4, 4)[:3, 3])
    if len(src) < 10:
        raise ValueError(f"only {len(src)} cameras shared with the map")
    src_a, dst_a = np.array(src), np.array(dst)
    s, r, t, res = robust_umeyama(src_a, dst_a)
    sigma_align = float(np.sqrt(np.median(res**2)))
    tilt = math.degrees(math.acos(np.clip(r[1, 1], -1, 1)))

    pts = {pid: (s * (r @ p.xyz) + t) for pid, p in rec.points3D.items()}
    out.mkdir(parents=True, exist_ok=True)
    gt = []
    for img, k in sorted(s2, key=lambda x: (x[1].session, x[1].t_ns)):
        cfw = img.cam_from_world()
        r_m_c = r @ cfw.rotation.matrix().T
        c_m = s * (r @ np.asarray(img.projection_center())) + t
        t_m_c = np.eye(4)
        t_m_c[:3, :3] = r_m_c
        t_m_c[:3, 3] = c_m
        obs = [p for p in img.points2D if p.has_point3D()]
        if len(obs) < 20:
            continue
        p3 = np.array([pts[p.point3D_id] for p in obs])
        p2 = np.array([p.xy for p in obs])
        cov, sigma_px = pose_covariance(t_m_c, p3, p2, (k.fx, k.fy, k.cx, k.cy))
        sig_img = math.sqrt(max(float(np.trace(cov[:3, :3])) / 3.0, 0.0))
        gt.append(
            {
                "id": k.id,
                "session": k.session,
                "t_ns": k.t_ns,
                "floor": k.floor,
                "image": k.image,
                "intrinsics": [k.fx, k.fy, k.cx, k.cy, k.w, k.h],
                "T_A_Cgl": list(np.asarray(k.T_A_Cgl).reshape(16)),
                "T_M_Ccv": t_m_c.reshape(16).tolist(),
                "observations": len(obs),
                "sigma_px": sigma_px,
                "sigma_image_m": sig_img,
                "sigma_rot_deg": math.degrees(
                    math.sqrt(max(float(np.trace(cov[3:, 3:])) / 3.0, 0.0))
                ),
                "sigma_m": math.sqrt(sig_img**2 + sigma_align**2),
            }
        )
    (out / "gt.jsonl").write_text("".join(json.dumps(g) + "\n" for g in gt))
    sig = np.array([g["sigma_m"] for g in gt])
    summary = {
        "run": str(run),
        "map": str(map_dir),
        "held_out": held_out,
        "shared_cameras": len(src),
        "similarity": {
            "scale": s,
            "tilt_deg": tilt,
            "rotation": r.tolist(),
            "shift": t.tolist(),
        },
        "align_residual_m": {
            "median": float(np.median(res)),
            "p90": float(np.percentile(res, 90)),
            "rms_core": sigma_align,
        },
        "queries": len(gt),
        "sigma_m": {
            "median": float(np.median(sig)) if len(sig) else None,
            "p90": float(np.percentile(sig, 90)) if len(sig) else None,
        },
        "sigma_rot_deg_median": float(np.median([g["sigma_rot_deg"] for g in gt]))
        if gt
        else None,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--held-out", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    print(json.dumps(build(a.run, a.map, a.held_out, a.out), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
