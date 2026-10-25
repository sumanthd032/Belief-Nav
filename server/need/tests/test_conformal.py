import math
from collections import defaultdict

import numpy as np
import pytest

from beliefnav_core.calibration import reliability_curve
from beliefnav_core.config import NeedConfig
from beliefnav_need.clarify import choose_question, kind_of
from beliefnav_need.conformal import (
    conformal_set,
    cost_scores,
    fit_mondrian,
    nonconformity,
)
from beliefnav_need.fit import labels


def test_nonconformity_uses_the_best_satisfying_candidate():
    assert nonconformity([0.9, 0.2, 0.6], [False, True, True]) == pytest.approx(0.4)
    assert math.isinf(nonconformity([0.9], [False]))


def test_conformal_set_orders_members_by_score():
    idx = conformal_set([0.2, 0.9, 0.7, 0.1], qhat=0.5)
    assert idx.tolist() == [1, 2]
    assert conformal_set([0.2], qhat=0.1).size == 0


def test_cost_scores_penalise_distance():
    s = cost_scores([0.8, 0.8], [10.0, 60.0], lam=0.5, distance_ref_m=50.0)
    assert s[0] == pytest.approx(0.7)
    assert s[1] == pytest.approx(0.2)


def test_small_classes_use_the_pooled_threshold():
    rng = np.random.default_rng(0)
    r = rng.uniform(size=700)
    classes = ["a"] * 500 + ["b"] * 200
    th = fit_mondrian(r, classes, alpha=0.1, delta=0.1, min_per_class=300)
    assert "a" in th.qhat
    assert "b" not in th.qhat
    assert th.pooled_classes == ("b",)
    assert th.threshold("b") == th.pooled


def test_calibrated_scores_are_reliable(pipe, needs):
    xs, ys = [], []
    for n in needs:
        if n.split != "cal1":
            continue
        raw = pipe.raw(n.text)
        xs.append(pipe.calibrator.predict(pipe.features(raw)))
        ys.append(labels(pipe, raw, n.relevant))
    curve = reliability_curve(np.concatenate(xs), np.concatenate(ys).astype(float))
    assert curve.ece < 0.05


def test_classifier_predicts_need_classes(pipe, needs):
    test = [n for n in needs if n.split == "test"]
    ok = sum(pipe.score(n.text, n.time_local).need_class == n.need_class for n in test)
    assert ok / len(test) > 0.8


def test_mondrian_coverage_on_exchangeable_needs(pipe, needs):
    # Random split by need (not by template) so the guarantee applies exactly.
    held = [n for n in needs if n.split != "train" and n.satisfying]
    rng = np.random.default_rng(1)
    rng.shuffle(held)
    cal, test = held[: len(held) // 2], held[len(held) // 2 :]
    cfg = NeedConfig()

    def r_and_class(n):
        sc = pipe.score(n.text, n.time_local)
        mask = labels(pipe, sc.raw, n.satisfying)
        return nonconformity(sc.p, mask), sc.need_class, sc, mask

    rc = [x for x in map(r_and_class, cal) if x[1] in cfg.need_classes]
    th = fit_mondrian(
        [x[0] for x in rc], [x[1] for x in rc], cfg.alpha, cfg.delta, min_per_class=100
    )
    covered = defaultdict(list)
    for n in test:
        _, cls, sc, mask = r_and_class(n)
        if cls not in cfg.need_classes:
            continue
        members = conformal_set(sc.p, th.threshold(cls))
        covered[cls].append(bool(mask[members].any()))
    assert set(covered) == set(cfg.need_classes)
    for cls, hits in covered.items():
        if len(hits) >= 100:
            assert np.mean(hits) >= 1 - cfg.alpha - 0.03, cls


def test_clarifying_question_shrinks_the_set(pipe, world):
    sc = pipe.score("Which classroom is free now?", world_time())
    members = conformal_set(sc.p, qhat=0.6)
    places = [pipe.cards[int(sc.index[i])] for i in members]
    assert len(places) > NeedConfig().max_set_size
    q = choose_question(places, sc.p[members], NeedConfig().clarify_max_options)
    assert q is not None
    assert len(q.options) <= NeedConfig().clarify_max_options
    assert q.expected_size < len(places)
    kept = q.answer(q.options[0])
    assert 0 < len(kept) < len(places)
    assert sorted(i for g in q.groups for i in g) == list(range(len(places)))


def test_kind_of_names_room_families(pipe):
    by_id = {c.id: c for c in pipe.cards}
    assert kind_of(by_id["F5-R-CR504"]) == "A classroom"
    assert kind_of(by_id["F5-R-LAB2"]) == "A computer lab"
    assert kind_of(by_id["F5-R-CAB1"]) == "A faculty cabin"
    assert kind_of(by_id["F4-O-COPY"]) == "Print and copy counter"


def world_time():
    from datetime import datetime

    from beliefnav_sim.need_world import IST

    return datetime(2026, 10, 17, 17, 0, tzinfo=IST)


def test_kinds_of_place_follow_the_words_people_answer_with():
    from beliefnav_need.cards import PlaceCard
    from beliefnav_need.clarify import kind_of

    def card(label, kind="ROOM", caption=""):
        return PlaceCard("x", kind, label, 5, "n", (), (), (), caption)

    assert kind_of(card("ISE-UG-LAB 504")) == "A computer lab"
    assert kind_of(card("ISE-UG-CR 506, second door")) == "A classroom"
    assert kind_of(card("Dr. Roopa R, Harini S (S-508)")) == "A faculty cabin"
    assert kind_of(card("Shobana T S (S-523)", caption="Faculty page: x")) == (
        "A faculty cabin"
    )
    assert kind_of(card("Ladies rest room, south-west")) == "Ladies rest room"
    assert kind_of(card("Drinking water 507", "POI")) == "Drinking water"
    assert kind_of(card("Direction sign", "POI")) == "Direction sign"
