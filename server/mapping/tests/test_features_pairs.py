import math

import numpy as np
import pytest

from beliefnav_core import frames as fr
from beliefnav_core.config import KeyframeConfig, PairConfig
from beliefnav_core.schemas.capture import AnnotationKind, SessionKind
from beliefnav_map import features, keyframes, pairs, session, synthetic


@pytest.mark.parametrize("k", [0, 1, 2, 3])
def test_unrotate_inverts_rot90(k):
    w, h = 7, 4
    img = np.zeros((h, w), dtype=int)
    img[1, 5] = 1  # the pixel whose centre is (5.5, 1.5)
    turned = np.rot90(img, k)
    r, c = np.argwhere(turned == 1)[0]
    back = features.unrotate_points(np.array([[c + 0.5, r + 0.5]]), k, w, h)
    assert back[0] == pytest.approx([5.5, 1.5])


def test_upright_turns_follow_gravity():
    upright = fr.se3(fr.rot_y(0.7), [0, 0, 0])  # level camera, any heading
    assert features.upright_turns(upright) == 0
    # Rolled 90 degrees about the viewing axis: world up shows up sideways.
    rolled = fr.se3(fr.rot_y(0.7) @ fr.rot_z(math.pi / 2), [0, 0, 0])
    k = features.upright_turns(rolled)
    assert k in (1, 3)
    up = rolled[:3, :3].T @ np.array([0.0, 1.0, 0.0])
    # After k counter-clockwise turns world up points to the image top.
    vec = np.array([up[0], -up[1]])
    for _ in range(k):
        vec = np.array([vec[1], -vec[0]])
    assert vec == pytest.approx([0.0, -1.0], abs=1e-9)


def kfs_of(tmp_path, **kw):
    d = synthetic.write(tmp_path, synthetic.Spec(**kw))
    return keyframes.select(session.load(d), KeyframeConfig())[0]


def test_sequential_and_prior_pairs_in_one_session(tmp_path):
    kfs = kfs_of(tmp_path, frames=600)
    _, stats = pairs.select(kfs, None, set(), PairConfig())
    assert stats["by_rule"]["sequential"] > 0
    # 0.32 m between keyframes: 6 m holds about 18, more than the 8 sequential.
    assert stats["by_rule"]["prior"] > 0
    assert stats["floor_rule_violations"] == 0


def look_alike_floors(tmp_path):
    a = kfs_of(tmp_path / "a", frames=300, start_floor=5, session_id="S-FLOOR5", seed=1)
    b = kfs_of(tmp_path / "b", frames=300, start_floor=6, session_id="S-FLOOR6", seed=1)
    kfs = a + b
    # Identical images on both floors: identical global descriptors.
    desc = np.vstack([np.eye(len(a))[: len(a)], np.eye(len(a))[: len(b)]]).astype(
        np.float16
    )
    return kfs, desc, set()


def test_floor_gate_blocks_every_cross_floor_retrieval_pair(tmp_path):
    kfs, desc, bridges = look_alike_floors(tmp_path)
    _, stats = pairs.select(kfs, desc, bridges, PairConfig())
    assert stats["retrieval_rejected"]["floor"] >= len(kfs) // 2
    assert stats["cross_session"] == 0
    assert stats["floor_rule_violations"] == 0


def test_same_floor_ends_of_sessions_match_and_climbs_do_not(tmp_path):
    kfs, desc, _ = look_alike_floors(tmp_path)
    # Both sessions on floor 5 now: identical views match across them.
    for k in kfs:
        k.floor = 5
    _, stats = pairs.select(kfs, desc, set(), PairConfig())
    assert stats["cross_session"] > 0
    # The same views on a stair climb match nothing in the other session.
    climbing = {k.id for k in kfs if k.session == "S-FLOOR6"}
    _, stats = pairs.select(kfs, desc, climbing, PairConfig())
    assert stats["cross_session"] == 0
    assert stats["floor_rule_violations"] == 0


def test_climbing_keyframes_are_between_stairs_start_and_end(tmp_path):
    d = synthetic.write(
        tmp_path,
        synthetic.Spec(
            frames=600,
            kind=SessionKind.STAIR_BRIDGE,
            annotations=[
                (200, AnnotationKind.STAIRS_START, None),
                (400, AnnotationKind.STAIRS_END, None),
                (420, AnnotationKind.FLOOR, 6),
            ],
        ),
    )
    s = session.load(d)
    kfs = keyframes.select(s, KeyframeConfig())[0]
    climbing = pairs.climbing_keyframes(kfs, [s])
    t0, t1 = int(s.t_ns[200]), int(s.t_ns[400])
    assert climbing == {k.id for k in kfs if t0 <= k.t_ns <= t1}
    assert climbing


def test_unknown_floor_is_not_matched_across_sessions(tmp_path):
    kfs, desc, _ = look_alike_floors(tmp_path)
    for k in kfs:
        k.floor = None
    _, stats = pairs.select(kfs, desc, set(), PairConfig())
    assert stats["cross_session"] == 0


def test_pairs_file_uses_image_names(tmp_path):
    kfs = kfs_of(tmp_path, frames=120)
    found, _ = pairs.select(kfs, None, set(), PairConfig())
    root, names = features.image_names(kfs)
    pairs.write(found, names, tmp_path)
    first = (tmp_path / "pairs.txt").read_text().splitlines()[0].split()
    assert all((root / n).exists() for n in first)
    assert SessionKind.STAIR_BRIDGE.value == "STAIR_BRIDGE"


def test_cross_session_retrieval_finds_partners_beyond_own_neighbours(tmp_path):
    kfs, desc, _ = look_alike_floors(tmp_path)
    for k in kfs:
        k.floor = 5
    # Each frame's plain top-k is filled by its own session: make the other
    # session's copy slightly less similar than the frame's neighbours.
    n = len(kfs) // 2
    rng = np.random.default_rng(0)
    base = rng.normal(size=(n, 32))
    own = np.cumsum(rng.normal(scale=0.05, size=(n, 32)), axis=0) + base[:1]
    desc = np.vstack([own, own + rng.normal(scale=0.3, size=own.shape)])
    desc /= np.linalg.norm(desc, axis=1, keepdims=True)
    cfg = PairConfig(retrieval_top_k=5, cross_session_top_k=0)
    _, plain = pairs.select(kfs, desc.astype(np.float16), set(), cfg)
    cfg = PairConfig(retrieval_top_k=5, cross_session_top_k=3)
    _, more = pairs.select(kfs, desc.astype(np.float16), set(), cfg)
    assert more["cross_session"] > plain["cross_session"]
    assert more["by_rule"]["cross"] > 0
    assert more["floor_rule_violations"] == 0


def test_cross_session_retrieval_never_pairs_two_bridges(tmp_path):
    kfs, desc, _ = look_alike_floors(tmp_path)
    for k in kfs:
        k.floor = 5
    bridges = frozenset({"S-FLOOR5", "S-FLOOR6"})
    _, stats = pairs.select(kfs, desc, set(), PairConfig(), bridges)
    assert stats["cross_session"] == 0


def test_cross_frame_retrieval_pairs_segments_of_one_session(tmp_path):
    kfs = kfs_of(tmp_path, frames=600, lost=range(300, 330))
    assert {k.segment for k in kfs} == {0, 1}
    # Each keyframe's twin in the other segment looks most alike.
    n = len(kfs)
    rng = np.random.default_rng(0)
    base = rng.normal(size=(n, 16))
    desc = base.copy()
    first = [i for i, k in enumerate(kfs) if k.segment == 0]
    second = [i for i, k in enumerate(kfs) if k.segment == 1]
    for a, b in zip(first, second, strict=False):
        desc[b] = desc[a] + 0.01 * rng.normal(size=16)
    desc /= np.linalg.norm(desc, axis=1, keepdims=True)
    found, stats = pairs.select(kfs, desc.astype(np.float16), set(), PairConfig())
    across = [
        (i, j) for (i, j), r in found.items()
        if r == "cross" and kfs[i].segment != kfs[j].segment
    ]  # fmt: skip
    assert across
    assert stats["floor_rule_violations"] == 0
