"""The localization pipeline on a synthetic world (no learned models): fake
models see known 3D points, so the pipeline's geometry, gates and contract
are tested on CPU."""

import io
import json
import math
import threading
import time
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from beliefnav_api.app import create_app
from beliefnav_api.keys import KeyStore
from beliefnav_api.localize import geometry as geo
from beliefnav_api.localize.index import MapIndex, keyframe_floors
from beliefnav_api.localize.pipeline import Localizer
from beliefnav_api.localize.routes import LocalizeService
from beliefnav_api.localize.service import LocalizeQueue, Superseded
from beliefnav_core import frames as fr
from beliefnav_core.config import LocalizationConfig
from beliefnav_core.schemas import api

W, H = 640, 360
K = (500.0, 500.0, 320.0, 180.0)


def look(c, yaw_deg):
    """T_M_Ccv of an upright camera at c looking along yaw (0 = +z)."""
    a = math.radians(yaw_deg)
    fwd = np.array([math.sin(a), 0.0, math.cos(a)])
    down = np.array([0.0, -1.0, 0.0])  # OpenCV +y is down
    right = np.cross(down, fwd)
    t = np.eye(4)
    t[:3, :3] = np.stack([right, down, fwd], axis=1)
    t[:3, 3] = c
    return t


def project(t_m_ccv, pts):
    xc = (pts - t_m_ccv[:3, 3]) @ t_m_ccv[:3, :3]
    ok = xc[:, 2] > 0.5
    uv = xc[:, :2] / np.maximum(xc[:, 2:3], 1e-9) * [K[0], K[1]] + [K[2], K[3]]
    ok &= (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
    return uv, ok


RNG = np.random.default_rng(0)
# A wall of points 6 m ahead of the corridor, on floor 5 (y = 0 to 3).
PTS = np.stack(
    [RNG.uniform(-6, 6, 600), RNG.uniform(0.2, 2.8, 600), RNG.uniform(6, 7, 600)],
    axis=1,
)
KEYFRAMES = [look([x, 1.4, 0.0], 0.0) for x in (-1.0, 0.0, 1.0)]
TRUE = look([0.3, 1.4, 0.4], 3.0)


class FakeIndex(MapIndex):
    pass


def make_index(floors=(5, 5, 6)) -> MapIndex:
    names, point_ids, local = [], [], []
    for i, t in enumerate(KEYFRAMES):
        uv, ok = project(t, PTS)
        idx = np.where(ok)[0]
        names.append(f"kf{i}.jpg")
        point_ids.append(idx.astype(np.int64))
        local.append(
            {
                "keypoints": uv[idx].astype(np.float32),
                "descriptors": np.zeros((len(idx), 4), np.float32),
                "image_size": np.array([W, H]),
                "ids": idx,
            }
        )
    ix = MapIndex(
        map_version="b_v1-aaaa",
        names=names,
        desc=np.eye(3, 8, dtype=np.float32),
        floors=np.array(floors),
        places=["n5_0", "n5_1", "n6_0"],
        centers=np.array([t[:3, 3] for t in KEYFRAMES]),
        point_ids=point_ids,
        xyz={i: PTS[i] for i in range(len(PTS))},
        nodes={5: (["n5_0", "n5_1"], np.array([[0.0, 0.0], [1.0, 0.0]]))},
        floor_y={5: 0.0, 6: 3.7},
        local_h5=None,
        cache_size=8,
    )
    ix.local = lambda j: local[j]  # no HDF5 file in the test
    return ix


class FakeModels:
    """Sees the true camera: keypoints are projections of known points, and
    matching pairs keypoints that see the same point."""

    def __init__(self, t_m_ccv=TRUE, noise_px=0.5):
        uv, ok = project(t_m_ccv, PTS)
        self.ids = np.where(ok)[0]
        self.kp = (uv[self.ids] + RNG.normal(0, noise_px, (len(self.ids), 2))).astype(
            np.float32
        )

    def describe(self, image, turns):
        return np.array([0.2, 0.9, 0.1, 0, 0, 0, 0, 0], np.float32)

    def local(self, rgb, turns):
        return {
            "keypoints": self.kp,
            "descriptors": np.zeros((len(self.kp), 4), np.float32),
            "image_size": np.array([W, H]),
            "ids": self.ids,
        }

    def match(self, query, keyframes):
        out = []
        for k in keyframes:
            pos = {int(p): i for i, p in enumerate(k["ids"])}
            out.append(
                np.array(
                    [
                        [qi, pos[int(p)]]
                        for qi, p in enumerate(query["ids"])
                        if int(p) in pos
                    ],
                    dtype=np.int64,
                ).reshape(-1, 2)
            )
        return out


def jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (W, H), (120, 120, 120)).save(buf, "JPEG")
    return buf.getvalue()


def meta(gravity=None, priority="NORMAL", device="phone-1", version="b_v1-aaaa"):
    t_a_cgl = fr.gl_from_cv(TRUE)  # ARCore world taken equal to M for the test
    g = fr.gravity_in_camera(t_a_cgl) if gravity is None else gravity
    return api.LocalizeMeta(
        map_version=version,
        device_id=device,
        request_id=uuid.uuid4(),
        priority=priority,
        t_ns=1,
        intrinsics=api.Intrinsics(fx=K[0], fy=K[1], cx=K[2], cy=K[3], w=W, h=H),
        T_A_Cgl=fr.to_row_major(t_a_cgl),
        gravity_Cgl=[float(v) for v in g],
    )


def test_place_clusters_keep_the_best_cluster_of_every_floor():
    top = np.array([0, 1, 2, 3, 4])
    sims = np.array([0.9, 0.85, 0.8, 0.7, 0.4])
    floors = np.array([5, 5, 5, 5, 6])
    places = ["a", "b", "c", "d", "e"]
    cl = geo.place_clusters(top, sims, floors, places, max_clusters=2, per_cluster=2)
    assert [(c.floor, c.place) for c in cl] == [(5, "a"), (6, "e")]


def test_stair_keyframes_without_a_floor_take_the_floor_below():
    # Map v3 holds three stair-bridge keyframes with "floor": null; retrieving
    # one made place_clusters call int(None), the HTTP 500 of 2026-10-24.
    floor_y = {5: 0.0, 6: 3.57}
    heights = np.array([1.4, 2.9, 4.6, 5.0])
    floors = keyframe_floors([5, None, None, 6], heights, floor_y)
    assert floors.tolist() == [5, 5, 6, 6]
    assert floors.dtype == np.int64
    cl = geo.place_clusters(
        np.arange(4),
        np.array([0.9, 0.8, 0.7, 0.6]),
        floors,
        ["n5_0", "n5_1", "n6_0", "n6_1"],
        max_clusters=4,
        per_cluster=2,
    )
    assert {c.floor for c in cl} == {5, 6}
    with pytest.raises(ValueError):
        keyframe_floors([None], np.array([1.0]), {})


def test_alias_margin_and_gravity_error():
    sims = np.array([0.9, 0.6, 0.5])
    floors = np.array([5, 6, 5])
    assert geo.alias_margin(sims, floors, 5) == pytest.approx(0.3)
    assert geo.alias_margin(sims, floors, 6) == pytest.approx(-0.3)
    g = fr.gravity_in_camera(fr.gl_from_cv(TRUE))
    assert geo.gravity_error_deg(TRUE[:3, :3], g) == pytest.approx(0.0, abs=1e-6)
    tilted = TRUE.copy()
    tilted[:3, :3] = fr.rot_z(math.radians(10)) @ TRUE[:3, :3]
    assert geo.gravity_error_deg(tilted[:3, :3], g) == pytest.approx(10.0, abs=1e-3)


def test_pose_covariance_grows_with_noise_and_is_symmetric():
    uv, ok = project(TRUE, PTS)
    cov1, s1 = geo.pose_covariance(
        TRUE, PTS[ok], uv[ok] + RNG.normal(0, 0.5, uv[ok].shape), K
    )
    cov2, s2 = geo.pose_covariance(
        TRUE, PTS[ok], uv[ok] + RNG.normal(0, 2.0, uv[ok].shape), K
    )
    assert np.allclose(cov1, cov1.T)
    assert np.all(np.linalg.eigvalsh(cov1) > 0)
    assert s2 > 3 * s1
    assert np.trace(cov2[:3, :3]) > 5 * np.trace(cov1[:3, :3])


def test_merge_keeps_one_of_two_near_poses():
    a = geo.Candidate(TRUE, 5, 100)
    b = geo.Candidate(look([0.5, 1.4, 0.4], 5.0), 5, 80)
    c = geo.Candidate(look([0.5, 5.1, 0.4], 5.0), 6, 70)  # other floor
    kept = geo.merge_duplicates([b, a, c], 1.0, 10.0)
    assert [k.inliers for k in kept] == [100, 70]


def test_pipeline_finds_the_true_pose_with_a_covariance():
    loc = Localizer(make_index(), FakeModels(), LocalizationConfig())
    resp, debug = loc.localize(jpeg(), meta())
    assert resp.hypotheses, resp.reason
    h = resp.hypotheses[0]
    t = fr.from_row_major(h.T_M_Ccv)
    assert np.linalg.norm(t[:3, 3] - TRUE[:3, 3]) < 0.05
    assert h.floor == 5 and h.place_node == "n5_0"
    cov = np.asarray(h.cov6).reshape(6, 6)
    assert np.all(np.linalg.eigvalsh(cov) > 0)
    assert resp.latency_ms.total >= resp.latency_ms.pnp
    assert all("gravity_err_deg" in d for d in debug)


def test_pipeline_drops_a_pose_that_disagrees_with_gravity():
    wrong = fr.rot_x(math.radians(20)) @ fr.gravity_in_camera(fr.gl_from_cv(TRUE))
    resp, debug = Localizer(make_index(), FakeModels()).localize(
        jpeg(), meta(gravity=wrong)
    )
    assert resp.hypotheses == [] and resp.reason is not None
    assert debug and not any(d["gravity_ok"] for d in debug)


def test_a_run_is_placed_at_its_answer_or_its_best_keyframe():
    loc = Localizer(make_index(), FakeModels())
    assert loc.run(jpeg(), meta()).area == "n5_0"
    wrong = fr.rot_x(math.radians(20)) @ fr.gravity_in_camera(fr.gl_from_cv(TRUE))
    # No answer: the place of the best retrieved keyframe (kf1).
    assert loc.run(jpeg(), meta(gravity=wrong)).area == "n5_1"


def test_queue_runs_urgent_first_and_replaces_waiting_normal_requests():
    q = LocalizeQueue()
    gate = threading.Event()
    order = []
    first = q.submit("other", api.Priority.NORMAL, lambda: gate.wait(2))
    time.sleep(0.05)  # the worker holds the first job
    old = q.submit("phone", api.Priority.NORMAL, lambda: order.append("old"))
    new = q.submit("phone", api.Priority.NORMAL, lambda: order.append("new"))
    cold = q.submit("phone2", api.Priority.COLD, lambda: order.append("cold"))
    gate.set()
    first.result(2)
    new.result(2)
    cold.result(2)
    with pytest.raises(Superseded):
        old.result(2)
    assert order == ["cold", "new"]
    q.close()


@pytest.fixture
def client(tmp_path):
    from beliefnav_core import mapstore

    maps = mapstore.MapStore(tmp_path / "maps")
    keys = KeyStore(tmp_path / "keys.json")
    _, key = keys.issue("test-phone")
    app = create_app(keys=keys)
    app.state.maps = maps
    svc = LocalizeService(maps, FakeModels)
    svc.building_of = lambda v: "b" if v.startswith("b_v") else None
    maps.current = lambda b: "b_v1-aaaa"
    svc._loaded["b_v1-aaaa"] = Localizer(make_index(), FakeModels())
    app.state.localize = svc
    return TestClient(app), {"X-API-Key": key}


def post(c, hdr, m, image=None):
    return c.post(
        "/v1/localize",
        data={"meta": m.model_dump_json()},
        files={"image": ("q.jpg", image or jpeg(), "image/jpeg")},
        headers=hdr,
    )


def test_route_answers_and_checks_versions_and_images(client):
    c, hdr = client
    r = post(c, hdr, meta())
    assert r.status_code == 200, r.text
    body = api.LocalizeResponse.model_validate(r.json())
    assert body.hypotheses and body.map_version == "b_v1-aaaa"
    old = post(c, hdr, meta(version="b_v0-zzzz"))
    assert old.status_code == 409
    assert old.json()["current_map_version"] == "b_v1-aaaa"
    assert post(c, hdr, meta(version="x_v1-1111")).status_code == 404
    assert post(c, hdr, meta(), image=b"not a jpeg").status_code == 422
    assert (
        c.post(
            "/v1/localize",
            data={"meta": "{}"},
            files={"image": ("q.jpg", jpeg())},
            headers=hdr,
        ).status_code
        == 422
    )
    assert post(c, {}, meta()).status_code == 401


def test_route_counts_outcomes_for_the_change_flags(client, tmp_path):
    from datetime import UTC, datetime

    from beliefnav_api.feedback import FeedbackStore

    c, hdr = client
    fb = FeedbackStore(tmp_path / "feedback")
    c.app.state.feedback = fb
    assert post(c, hdr, meta()).status_code == 200
    counts = fb.localization("b", datetime.now(UTC).date())
    assert counts["b_v1-aaaa"] == {"n5_0": [1, 0]}


def test_route_is_in_the_openapi_document(client):
    c, _ = client
    paths = c.app.openapi()["paths"]
    assert "/v1/localize" in paths
    assert json.dumps(paths["/v1/localize"]).count("LocalizeResponse") >= 1


class FakeMaps:
    def __init__(self):
        self.cur = {"b": "b_v1-aaaa"}

    def buildings(self):
        return ["b"]

    def versions(self, b):
        return ["b_v1-aaaa", "b_v2-bbbb"]

    def current(self, b):
        return self.cur[b]

    def version_dir(self, b, v):
        return v


def write_calibrators(root, version):
    d = root / "localization" / version / "calibrators"
    d.mkdir(parents=True)
    (d / "p_correct.json").write_text(
        json.dumps(
            {
                "mean": [0.0] * 6,
                "scale": [1.0] * 6,
                "coef": [1.0] + [0.0] * 5,
                "intercept": -3.0,
                "version": "logistic-v1",
            }
        )
    )
    (d / "cov_inflation.json").write_text(json.dumps({"factor": 239.0}))


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setattr(MapIndex, "load", lambda vdir, cfg: make_index())
    maps = FakeMaps()
    return LocalizeService(maps, FakeModels, data_root=tmp_path), maps, tmp_path


def test_a_version_without_calibrators_is_refused_and_reported(service):
    from beliefnav_api.localize.routes import Uncalibrated

    svc, _, _ = service
    with pytest.raises(Uncalibrated):
        svc.localizer("b", "b_v1-aaaa")
    assert svc.warm() == []
    [h] = svc.status()
    assert (h.map_version, h.current, h.loaded, h.calibrated) == (
        "b_v1-aaaa",
        True,
        False,
        False,
    )
    assert h.p_correct_version == "prior-v0" and h.cov_inflation == 1.0
    lax = LocalizeService(
        svc.maps,
        FakeModels,
        LocalizationConfig(require_calibrators=False),
        svc.data_root,
    )
    assert lax.localizer("b", "b_v1-aaaa").p_correct.version == "prior-v0"


def test_versions_that_are_no_longer_current_are_unloaded(service):
    from beliefnav_api.localize.pipeline import carry_calibrators

    svc, maps, root = service
    write_calibrators(root, "b_v1-aaaa")
    loc = svc.localizer("b", "b_v1-aaaa")
    assert loc.inflation == 239.0 and loc.p_correct.version == "logistic-v1"
    assert carry_calibrators("b_v1-aaaa", "b_v2-bbbb", root, {"draft": "d1"})
    maps.cur["b"] = "b_v2-bbbb"
    [new] = svc.status()  # the health poll already frees the old version
    assert new.map_version == "b_v2-bbbb" and svc._loaded == {}
    assert new.current and not new.loaded and new.calibrated
    assert new.calibrators_from == "b_v1-aaaa"
    svc.localizer("b", "b_v2-bbbb")
    assert set(svc._loaded) == {"b_v2-bbbb"}
    maps.cur["b"] = "b_v1-aaaa"  # roll back
    assert svc.evict_stale() == ["b_v2-bbbb"] and svc._loaded == {}


def test_healthz_reports_localization(service, tmp_path):
    svc, _, root = service
    app = create_app(keys=KeyStore(tmp_path / "keys.json"))
    app.state.localize = svc
    c = TestClient(app)
    body = api.HealthResponse.model_validate(c.get("/healthz").json())
    assert body.status == api.HealthStatus.DEGRADED
    assert [(h.map_version, h.calibrated) for h in body.localization] == [
        ("b_v1-aaaa", False)
    ]
    write_calibrators(root, "b_v1-aaaa")
    svc.warm()
    [h] = api.HealthResponse.model_validate(c.get("/healthz").json()).localization
    assert h.loaded and h.calibrated and h.p_correct_version == "logistic-v1"


def test_responses_name_their_calibrator(tmp_path, client):
    from beliefnav_api.localize.pipeline import PCorrect

    write_calibrators(tmp_path, "v")
    path = tmp_path / "localization" / "v" / "calibrators" / "p_correct.json"
    assert PCorrect(LocalizationConfig(), path).info() is None  # no base rate
    d = json.loads(path.read_text())
    path.write_text(json.dumps({**d, "prior_correct": 0.746}))
    info = PCorrect(LocalizationConfig(), path).info()
    assert (info.p_correct_version, info.prior_correct) == ("logistic-v1", 0.746)
    assert PCorrect(LocalizationConfig()).info() is None  # the inlier prior
    c, hdr = client
    body = api.LocalizeResponse.model_validate(post(c, hdr, meta()).json())
    assert body.calibrator is None  # the test localizer runs on the prior
