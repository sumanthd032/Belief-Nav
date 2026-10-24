"""Running sessions through the engine and scoring every decision tick.

A tick is the engine's belief and decision at its decision rate. Each tick is
scored against the simulator's ground truth: is the heaviest (or committed)
hypothesis on the true floor, and how far is the camera it predicts from the
true camera? The engine never sees the truth; the scorer joins it by time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.schemas import eventlog as ev
from beliefnav_core.schemas.common import Schema
from beliefnav_eval.engine import Engine
from beliefnav_sim.session import PromptPolicy, Scenario, SessionSim, SimConfig
from beliefnav_sim.world import World

# Alert limit of docs/09 §3.1: a committed fix more than this far away misleads.
ALERT_LIMIT_M = 2.0
# Wrong floor: the estimate is at least half a storey off vertically. This
# needs no floor label, so it stays meaningful on a staircase, where labels of
# the person and of the estimate change at slightly different heights.
WRONG_FLOOR_M = 1.8


@dataclass
class Tick:
    t_s: float
    committed: bool
    wmax: float
    entropy: float
    best_floor: int | None
    true_floor: int
    error_m: float
    action: str | None
    state: str | None
    vertical_error_m: float = 0.0
    prefix_m: float | None = None
    components: list[tuple[int, float]] = field(default_factory=list)
    """(floor, weight) of every hypothesis, for the floor posterior."""
    render_error_m: float | None = None
    """Horizontal error of the camera as drawn (the rate-limited alignment)."""
    render_step_m: float | None = None
    """How far the drawn alignment moved content at the camera since the
    previous committed tick (docs/10 P4.2: no visible jump over 0.3 m)."""
    pl_m: float | None = None
    """Protection level: the engine's 95% horizontal error bound at the
    camera under the committed (else heaviest) hypothesis (docs/09 §3.6)."""

    @property
    def floor_correct(self) -> bool:
        return self.vertical_error_m < WRONG_FLOOR_M

    @property
    def correct(self) -> bool:
        return self.floor_correct and self.error_m <= ALERT_LIMIT_M


@dataclass
class SessionResult:
    session_id: str
    ticks: list[Tick] = field(default_factory=list)
    prompts: int = 0
    duration_s: float = 0.0
    took_lift: bool = False
    took_stairs: bool = False


class Scorer:
    """Joins the engine's outputs with the latest truth and AR pose."""

    def __init__(self, session_id: str, truth_max_age_s: float | None = None) -> None:
        """``truth_max_age_s``: ticks whose latest truth is older are not
        scored (recorded sessions have truth only at answered queries; the
        simulator gives truth at every tick)."""
        self.result = SessionResult(session_id)
        self.truth_max_age_s = truth_max_age_s
        self.t0: int | None = None
        self.truth: ev.GroundTruth | None = None
        self.ar_pos: np.ndarray | None = None
        self.render: np.ndarray | None = None
        self.decisions: list[ev.DecisionEvent] = []

    def observe(self, e: Schema) -> None:
        if self.t0 is None:
            self.t0 = e.t_ns
        if isinstance(e, ev.GroundTruth):
            self.truth = e
        elif isinstance(e, ev.ArPose):
            self.ar_pos = fr.from_row_major(e.T_A_Cgl)[:3, 3]
        elif isinstance(e, ev.MotionEvent):
            if e.kind is ev.MotionKind.LIFT:
                self.result.took_lift = True
            else:
                self.result.took_stairs = True
        elif isinstance(e, ev.SessionEnd):
            self.result.duration_s = (e.t_ns - (self.t0 or e.t_ns)) / 1e9

    def outputs(self, outs: list[dict[str, Any]]) -> list[ev.DecisionEvent]:
        """Scores the engine's outputs; returns its decisions (for closed loop)."""
        decisions = []
        belief = None
        for o in outs:
            if o["type"] == "belief":
                belief = o
            elif o["type"] == "decision":
                d = ev.DecisionEvent.model_validate(o)
                decisions.append(d)
                self.decisions.append(d)
                if d.action is ev.DecisionAction.DISAMBIGUATE:
                    self.result.prompts += 1
                if belief is not None:
                    self._tick(belief, d)
        return decisions

    def _tick(self, belief: dict[str, Any], d: ev.DecisionEvent) -> None:
        if self.truth is None or self.ar_pos is None or self.t0 is None:
            return
        if (
            self.truth_max_age_s is not None
            and (belief["t_ns"] - self.truth.t_ns) / 1e9 > self.truth_max_age_s
        ):
            return
        s = belief["summary"]
        hyps = s["hypotheses"]
        t_s = (belief["t_ns"] - self.t0) / 1e9
        true_cam = fr.transform_point(fr.from_row_major(self.truth.T_M_A), self.ar_pos)
        prefix = d.prefix.length_m if d.prefix else None
        if not hyps:
            self.render = None
            tick = Tick(
                t_s,
                False,
                0.0,
                0.0,
                None,
                self.truth.floor,
                math.inf,
                d.action.value,
                d.state.value,
                math.inf,
                prefix,
            )
        else:
            best = (
                next(h for h in hyps if h["id"] == s["committed_id"])
                if s["committed"]
                else max(hyps, key=lambda h: h["weight"])
            )
            m = best["comp"]["mean"]
            cam = fr.transform_point(
                fr.pose4_to_matrix([m["tx"], m["ty"], m["tz"], m["yaw"]]), self.ar_pos
            )
            err = math.hypot(cam[0] - true_cam[0], cam[2] - true_cam[2])
            r_err, r_step = self._render(d, true_cam)
            tick = Tick(
                t_s,
                bool(s["committed"]),
                max(h["weight"] for h in hyps),
                float(s["entropy_bits"]),
                best["floor"],
                self.truth.floor,
                err,
                d.action.value,
                d.state.value,
                abs(cam[1] - true_cam[1]),
                prefix,
                [(int(h["floor"]), float(h["weight"])) for h in hyps],
                r_err,
                r_step,
                s.get("horizontal_error_m"),
            )
        self.result.ticks.append(tick)

    def _render(
        self, d: ev.DecisionEvent, true_cam: np.ndarray
    ) -> tuple[float | None, float | None]:
        if d.render_T_M_A is None:
            self.render = None
            return None, None
        r = d.render_T_M_A
        t = fr.pose4_to_matrix([r.tx, r.ty, r.tz, r.yaw])
        cam = fr.transform_point(t, self.ar_pos)
        err = math.hypot(cam[0] - true_cam[0], cam[2] - true_cam[2])
        step = None
        if self.render is not None:
            prev = fr.transform_point(self.render, self.ar_pos)
            step = float(np.linalg.norm(cam - prev))
        self.render = t
        return err, step


def run_open_loop(
    engine: Engine,
    events: list[Schema],
    session_id: str,
    truth_max_age_s: float | None = None,
) -> SessionResult:
    scorer = Scorer(session_id, truth_max_age_s)
    for e in events:
        scorer.observe(e)
        if not isinstance(e, ev.GroundTruth):
            scorer.outputs(engine.feed(e))
    return scorer.result


def run_closed_loop(
    engine: Engine,
    world: World,
    scenario: Scenario,
    cfg: SimConfig,
    seed: int,
    policy: PromptPolicy,
) -> SessionResult:
    """The simulated user follows (or ignores) the engine's prompts as they come."""
    sim = SessionSim(world, scenario, cfg, seed, policy=policy)
    scorer = Scorer(scenario.session_id)
    while True:
        for e in sim.step():
            scorer.observe(e)
            if isinstance(e, ev.GroundTruth):
                continue
            for d in scorer.outputs(engine.feed(e)):
                sim.apply_decision(d)
        if sim.done:
            break
    return scorer.result


def generate(
    world: World, cfg: SimConfig, n: int, seed: int
) -> list[tuple[Scenario, list[Schema], SessionSim]]:
    """``n`` open-loop sessions; the simulator objects keep fix labels and truth."""
    from beliefnav_sim.session import make_scenario

    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        sc = make_scenario(world, rng, cfg, i)
        sim = SessionSim(world, sc, cfg, seed=seed * 100_000 + i, policy="passive")
        events = sim.step()
        while not sim.done:
            events += sim.step()
        out.append((sc, events, sim))
    return out
