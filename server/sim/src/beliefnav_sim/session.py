"""Session simulator: a person walking a synthetic building with the app.

It produces the event log the phone would write (ARCore poses, tracking
changes, localization requests and server responses, OCR reads, Wi-Fi scans,
stairs and lift events, clock pairs, user answers), plus ground truth.
Error models are pessimistic on purpose (STEPS.md, Step 2 risks):
- ARCore drift grows with distance, is worse on stairs, and lift rides lose
  tracking and often reset the AR frame;
- the server returns other-floor confusers with overlapping features;
- OCR misreads the floor digit of room codes at a measured-like rate.

The simulator is open loop by default. For prompt experiments it runs closed
loop: ``apply_decision`` takes the engine's ``decision`` events, and the
simulated user turns the phone as asked (or randomly, or not at all).

Run from ``server/``:  uv run python -m beliefnav_sim.session --help
"""

from __future__ import annotations

import argparse
import heapq
import itertools
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np

from beliefnav_core import frames as fr
from beliefnav_core.config import ActiveConfig, ClockConfig, Config
from beliefnav_core.schemas import SCHEMA_VERSION, api
from beliefnav_core.schemas import eventlog as ev
from beliefnav_core.schemas import maps as m
from beliefnav_core.schemas.common import Schema
from beliefnav_sim import fixes
from beliefnav_sim.bundle import legible_anchors
from beliefnav_sim.pj_building import mean_rssi
from beliefnav_sim.world import World

NS = 1_000_000_000


class SimConfig(Config):
    """Every number of the session simulator. Pessimistic defaults."""

    dt_s: float = 0.2
    t0_ns: int = 1_000_000_000_000
    clock_offset_ns: int = 3_600_000_000_000
    walk_speed_m_s: float = 1.2
    walk_speed_sd: float = 0.15
    stairs_speed_m_s: float = 0.5
    lift_wait_min_s: float = 10.0
    lift_wait_max_s: float = 40.0
    lift_s_per_floor: float = 4.0
    lift_door_s: float = 4.0
    pitch_deg: float = -10.0
    pitch_sd_deg: float = 5.0
    portrait_roll_deg: float = 90.0
    heading_wander_sd_deg: float = 12.0
    heading_wander_tau_s: float = 3.0
    # ARCore drift of the true alignment, per square root of metres walked.
    drift_sigma_h: float = 0.06
    drift_sigma_v: float = 0.03
    drift_sigma_yaw_deg: float = 0.5
    stairs_drift_v_scale: float = 5.0
    tracking_reset_per_min: float = 0.05
    reset_jump_m: float = 1.0
    reset_jump_deg: float = 10.0
    lift_reset_prob: float = 0.5
    tracking_loss_per_min: float = 0.2
    tracking_loss_min_s: float = 1.0
    tracking_loss_max_s: float = 3.0
    query_period_s: float = 1.5  # DecisionConfig.routine_query_period_s
    cold_queries: int = 3
    encode_s: float = 0.05
    query_loss_prob: float = 0.02
    query_timeout_s: float = 3.0
    ocr_period_s: float = 1.0
    ocr_latency_s: float = 0.3
    # Routine OCR runs on the VGA frame: a third of the 1080p focal length.
    vga_range_scale: float = 1.0 / 3.0
    ocr_read_prob: float = 0.8
    ocr_digit_confusion: float = 0.05
    ocr_garble: float = 0.03
    wifi_period_s: float = 30.0
    wifi_latency_s: float = 0.5
    wifi_device_offset_sd_db: float = 3.0
    stairs_dy_noise_m: float = 0.2
    lift_dy_sd_m: float = 2.0
    floor_answer_prob: float = 0.8
    floor_answer_accuracy: float = 0.95
    floor_answer_delay_s: float = 3.0
    prompt_compliance: float = 0.9
    prompt_reaction_s: float = 1.0
    prompt_rotation_deg_s: float = 60.0
    prompt_hold_s: float = 0.3
    truth_period_s: float = 1.0
    min_route_m: float = 15.0
    same_floor_destination_prob: float = 0.5
    # Share of step-free sessions (wheelchair users): they take the lift.
    step_free_prob: float = 0.3
    max_duration_s: float = 600.0
    fix_model: fixes.FixModelConfig = fixes.FixModelConfig()


PromptPolicy = Literal["engine", "random", "passive"]


@dataclass
class Scenario:
    start: str
    destination: str
    route: list[str]
    initial_heading: float
    session_id: str


def make_scenario(
    world: World, rng: np.random.Generator, cfg: SimConfig, index: int
) -> Scenario:
    """A random start on a random floor and a room to walk to."""
    doors = [world.nodes[r.nav_node] for r in world.rooms]
    while True:
        start = world.place_nodes[rng.integers(len(world.place_nodes))]
        same = rng.random() < cfg.same_floor_destination_prob
        pool = [d for d in doors if (d.floor == start.floor) == same]
        goal = pool[rng.integers(len(pool))]
        step_free = rng.random() < cfg.step_free_prob
        route = world.route(start.id, goal.id, rng, step_free=step_free)
        length = sum(world.edge(u, v).length_m for u, v in itertools.pairwise(route))
        if length >= cfg.min_route_m:
            break
    nxt = np.asarray(world.nodes[route[1]].xyz) - np.asarray(start.xyz)
    heading = math.atan2(-nxt[0], -nxt[2])
    return Scenario(start.id, goal.id, route, heading, f"sim-{index:05d}")


@dataclass
class _Prompt:
    offset: float
    start_t: float
    phase: str = "react"
    phase_t: float = 0.0


@dataclass
class _Leg:
    u: str
    v: str
    edge: m.NavEdge
    a: np.ndarray
    b: np.ndarray
    length: float


@dataclass
class SessionSim:
    world: World
    scenario: Scenario
    cfg: SimConfig = field(default_factory=SimConfig)
    seed: int = 0
    policy: PromptPolicy = "engine"

    def __post_init__(self) -> None:
        w, c = self.world, self.cfg
        self.rng = np.random.default_rng([c.fix_model.seed, self.seed])
        self.t = 0.0
        self.done = False
        self._heap: list[tuple[int, int, Schema]] = []
        self._seq = itertools.count()
        self.speed = max(0.6, self.rng.normal(c.walk_speed_m_s, c.walk_speed_sd))
        self.legs = []
        for u, v in itertools.pairwise(self.scenario.route):
            a, b = np.asarray(w.nodes[u].xyz), np.asarray(w.nodes[v].xyz)
            e = w.edge(u, v)
            self.legs.append(_Leg(u, v, e, a, b, float(np.linalg.norm(b - a))))
        self.leg_i = 0
        self.leg_s = 0.0
        self.floor = w.nodes[self.scenario.start].floor
        self.pos = np.asarray(w.nodes[self.scenario.start].xyz, dtype=float).copy()
        self.walk_heading = self.scenario.initial_heading
        self.wander = 0.0
        self.eye = w.spec.eye_height_m + self.rng.normal(0.0, 0.05)
        self.pitch = math.radians(self.rng.normal(c.pitch_deg, c.pitch_sd_deg))
        # ARCore's frame starts at the first camera pose with an arbitrary yaw.
        self.x_true = np.array([*self._eye_pos(), self.rng.uniform(-math.pi, math.pi)])
        self.tracking = ev.TrackingState.TRACKING
        self.loss_until = -1.0
        self.lift_phase: str | None = None
        self.lift_until = 0.0
        self.stairs_start_ar_y: float | None = None
        self.prompt: _Prompt | None = None
        self.queries = 0
        # Android throttles Wi-Fi scans, so the first one lands anywhere in a period.
        first_wifi = float(self.rng.uniform(0.0, c.wifi_period_s))
        self.next = {
            "query": 0.0,
            "ocr": 0.5,
            "wifi": first_wifi,
            "clock": 0.0,
            "truth": 0.0,
        }
        self.device_offset = self.rng.normal(0.0, c.wifi_device_offset_sd_db)
        # Truth the phone never sees, for evaluation: per request, whether each
        # returned fix is correct, and the true camera pose and floor.
        self.fix_labels: dict[str, list[bool]] = {}
        self.fix_truth: dict[str, tuple[np.ndarray, int]] = {}
        self._emit(
            ev.SessionStart(
                t_ns=self._ns(),
                schema_version=SCHEMA_VERSION,
                session_id=self.scenario.session_id,
                mode=ev.SessionMode.SIMULATION,
                device="sim",
                app_version="sim-0.1",
                map_version=w.building.map_version,
                config_hashes={"sim": c.config_hash()},
            )
        )
        self._emit(
            ev.UserAction(
                t_ns=self._ns(),
                action=ev.UserActionKind.DESTINATION_SELECTED,
                value=self.scenario.destination,
            )
        )

    # Helpers

    def _ns(self, t: float | None = None) -> int:
        return self.cfg.t0_ns + round((self.t if t is None else t) * NS)

    def _emit(self, event: Schema, t: float | None = None) -> None:
        heapq.heappush(self._heap, (event.t_ns, next(self._seq), event))

    def _eye_pos(self) -> np.ndarray:
        return self.pos + np.array([0.0, self.eye, 0.0])

    def camera_heading(self) -> float:
        h = self.walk_heading + self.wander
        if self.prompt is not None:
            h += self._prompt_turn()
        return fr.wrap_angle(h)

    def true_m_cgl(self) -> np.ndarray:
        roll = math.radians(self.cfg.portrait_roll_deg)
        r = fr.rot_y(self.camera_heading()) @ fr.rot_x(self.pitch) @ fr.rot_z(roll)
        return fr.se3(r, self._eye_pos())

    def true_m_a(self) -> np.ndarray:
        return fr.pose4_to_matrix(self.x_true)

    def ar_pose(self) -> np.ndarray:
        return fr.compose(fr.se3_inverse(self.true_m_a()), self.true_m_cgl())

    # Prompts (closed loop)

    def _prompt_turn(self) -> float:
        p = self.prompt
        rate = math.radians(self.cfg.prompt_rotation_deg_s)
        if p.phase == "react":
            return 0.0
        if p.phase == "turn":
            return math.copysign(min(abs(p.offset), rate * p.phase_t), p.offset)
        if p.phase in ("hold",):
            return p.offset
        # Turning back.
        return math.copysign(max(0.0, abs(p.offset) - rate * p.phase_t), p.offset)

    def apply_decision(self, decision: ev.DecisionEvent) -> None:
        """React to the engine's decision as the simulated user would."""
        if (
            self.policy == "passive"
            or self.prompt is not None
            or decision.prompt is None
        ):
            return
        if decision.action is not ev.DecisionAction.DISAMBIGUATE or self.lift_phase:
            return
        if self.rng.random() > self.cfg.prompt_compliance:
            return
        if self.policy == "random":
            actions = ActiveConfig().yaw_actions_deg
            offset = math.radians(actions[self.rng.integers(len(actions))])
        else:
            offset = math.radians(decision.prompt.yaw_offset_deg)
        self.prompt = _Prompt(offset=offset, start_t=self.t)

    def _advance_prompt(self, dt: float) -> None:
        p = self.prompt
        c = self.cfg
        p.phase_t += dt
        turn_s = abs(p.offset) / math.radians(c.prompt_rotation_deg_s)
        if p.phase == "react" and p.phase_t >= c.prompt_reaction_s:
            p.phase, p.phase_t = "turn", 0.0
        elif p.phase == "turn" and p.phase_t >= turn_s:
            p.phase, p.phase_t = "hold", 0.0
        elif p.phase == "hold" and p.phase_t >= c.prompt_hold_s:
            self._emit(
                ev.UserAction(t_ns=self._ns(), action=ev.UserActionKind.PROMPT_ALIGNED)
            )
            if self.tracking is ev.TrackingState.TRACKING:
                self._query(api.Priority.ACTIVE, high_res=True)
                self._ocr(high_res=True)
            p.phase, p.phase_t = "back", 0.0
        elif p.phase == "back" and p.phase_t >= turn_s:
            self.prompt = None

    # Sensors

    def _query(self, priority: api.Priority, high_res: bool = False) -> None:
        c = self.cfg
        request_id = fixes.uuid_from(self.rng)
        frame_ns = self._ns()
        sent_ns = self._ns(self.t + c.encode_s)
        self._emit(
            ev.LocalizeSent(
                t_ns=sent_ns,
                request_id=request_id,
                priority=priority,
                frame_t_ns=frame_ns,
                T_A_Cgl=fr.to_row_major(self.ar_pose()),
                high_res=high_res,
            )
        )
        if self.rng.random() < c.query_loss_prob:
            self._emit(
                ev.LocalizeResult(
                    t_ns=sent_ns + round(c.query_timeout_s * NS),
                    request_id=request_id,
                    http_status=504,
                    rtt_ms=c.query_timeout_s * 1000.0,
                    error="timeout",
                )
            )
            return
        found, latency = fixes.localize(
            self.world, c.fix_model, self.true_m_cgl(), self.floor, self.rng, high_res
        )
        self.fix_labels[str(request_id)] = [f.correct for f in found]
        self.fix_truth[str(request_id)] = (self.true_m_cgl(), self.floor)
        hyps = [f.hypothesis for f in found]
        response = api.LocalizeResponse(
            request_id=request_id,
            map_version=self.world.building.map_version,
            latency_ms=api.LocalizeLatency(
                retrieval=12.0,
                matching=40.0,
                pnp=15.0,
                total=round(latency * 1000.0, 3),
            ),
            hypotheses=hyps,
            reason=None if hyps else api.EmptyReason.LOW_TEXTURE,
        )
        self._emit(
            ev.LocalizeResult(
                t_ns=sent_ns + round(latency * NS),
                request_id=request_id,
                http_status=200,
                rtt_ms=round(latency * 1000.0, 3),
                response=response,
            )
        )

    def _read(self, text: str) -> str:
        """One OCR read, with floor-digit confusion and random garbling."""
        c = self.cfg
        chars = list(text)
        digits = [i for i, ch in enumerate(chars) if ch.isdigit()]
        if (
            text.startswith("CR")
            and digits
            and self.rng.random() < c.ocr_digit_confusion
        ):
            i = digits[0]
            others = [str(f) for f in self.world.floors if str(f) != chars[i]]
            chars[i] = others[self.rng.integers(len(others))]
        elif self.rng.random() < c.ocr_garble:
            i = self.rng.integers(len(chars))
            chars[i] = "ABCDEFGHJKLMNPRSTUVWXYZ"[self.rng.integers(23)]
        return "".join(chars)

    def _ocr(self, high_res: bool = False) -> None:
        c = self.cfg
        cam = self.true_m_cgl()
        scale = 1.0 if high_res else c.vga_range_scale
        ids = legible_anchors(
            self.world.spec,
            self.world.anchors,
            self.floor,
            cam[:3, 3],
            fr.view_heading(cam[:3, :3]),
            range_scale=scale,
        )
        by_id = {a.id: a for a in self.world.anchors}
        strings = []
        for aid in ids:
            if self.rng.random() > c.ocr_read_prob:
                continue
            text = self._read(by_id[aid].text_raw)
            conf = round(float(self.rng.uniform(0.6, 0.99)), 3)
            x0 = float(self.rng.uniform(0, 400))
            y0 = float(self.rng.uniform(0, 300))
            strings.append(
                api.OcrString(text=text, conf=conf, box=[x0, y0, x0 + 80.0, y0 + 30.0])
            )
        if strings:
            self._emit(
                ev.OcrResult(
                    t_ns=self._ns(self.t + c.ocr_latency_s),
                    frame_t_ns=self._ns(),
                    high_res=high_res,
                    strings=strings,
                )
            )

    def _wifi(self) -> None:
        c = self.cfg
        spec = self.world.spec
        obs = []
        for ap in self.world.aps:
            rssi = mean_rssi(spec, ap, self._eye_pos(), self.floor) + self.device_offset
            rssi += self.rng.normal(0.0, spec.ap_shadow_sd_db)
            if rssi >= spec.ap_detect_dbm:
                obs.append(
                    api.WifiObservation(
                        bssid_hash=ap.bssid_hash,
                        rssi=round(float(rssi), 1),
                        freq=5180,
                        age_ms=int(c.wifi_latency_s * 1000),
                    )
                )
        self._emit(
            ev.WifiScan(t_ns=self._ns(self.t + c.wifi_latency_s), observations=obs)
        )

    def _truth(self) -> None:
        place = self.world.nearest_place(self.pos, self.floor)
        self._emit(
            ev.GroundTruth(
                t_ns=self._ns(),
                source=ev.TruthSource.SIMULATED,
                floor=self.floor,
                place_node=place.id,
                T_M_A=fr.to_row_major(self.true_m_a()),
            )
        )

    # Motion

    def _drift(self, ds: float, stairs: bool) -> None:
        c = self.cfg
        if ds <= 0.0:
            return
        sv = c.drift_sigma_v * (c.stairs_drift_v_scale if stairs else 1.0)
        sd = np.array(
            [c.drift_sigma_h, sv, c.drift_sigma_h, math.radians(c.drift_sigma_yaw_deg)]
        )
        self.x_true += self.rng.normal(0.0, 1.0, 4) * sd * math.sqrt(ds)
        self.x_true[3] = fr.wrap_angle(self.x_true[3])

    def _reset_frame(self) -> None:
        """ARCore re-initialises its world frame: the true alignment jumps."""
        c = self.cfg
        jump = self.rng.normal(0.0, c.reset_jump_m, 3)
        jump[1] *= 0.2
        self.x_true[:3] += jump
        self.x_true[3] = fr.wrap_angle(
            self.x_true[3] + math.radians(self.rng.normal(0.0, c.reset_jump_deg))
        )

    def _move(self, dt: float) -> None:
        c = self.cfg
        # The user stops to turn the phone and hold it; while turning back
        # they already walk on (docs/07 §4.5).
        if self.prompt is not None and self.prompt.phase in ("turn", "hold"):
            return
        leg = self.legs[self.leg_i]
        kind = leg.edge.kind
        if kind is m.EdgeKind.LIFT:
            self._lift(leg)
            return
        speed = c.stairs_speed_m_s if kind is m.EdgeKind.STAIRS else self.speed
        if kind is m.EdgeKind.STAIRS and self.stairs_start_ar_y is None:
            self.stairs_start_ar_y = float(self.ar_pose()[1, 3])
            self.stairs_start_t = self.t
        step = min(speed * dt, leg.length - self.leg_s)
        self.leg_s += step
        frac = self.leg_s / leg.length if leg.length > 0 else 1.0
        self.pos = leg.a + frac * (leg.b - leg.a)
        self.floor = self.world.floor_of_height(self.pos[1])
        horiz = (leg.b - leg.a)[[0, 2]]
        if np.linalg.norm(horiz) > 1e-6:
            self.walk_heading = math.atan2(-horiz[0], -horiz[1])
        self._drift(step, kind is m.EdgeKind.STAIRS)
        if self.leg_s >= leg.length - 1e-9:
            self._finish_leg(leg)

    def _finish_leg(self, leg: _Leg) -> None:
        c = self.cfg
        self.floor = self.world.nodes[leg.v].floor
        if leg.edge.kind is m.EdgeKind.STAIRS and self.stairs_start_ar_y is not None:
            dy = float(self.ar_pose()[1, 3]) - self.stairs_start_ar_y
            self._emit(
                ev.MotionEvent(
                    t_ns=self._ns(),
                    kind=ev.MotionKind.STAIRS,
                    start_t_ns=self._ns(self.stairs_start_t),
                    end_t_ns=self._ns(),
                    dy_m=round(dy + self.rng.normal(0.0, c.stairs_dy_noise_m), 3),
                )
            )
            self.stairs_start_ar_y = None
        self.leg_i += 1
        self.leg_s = 0.0
        if self.leg_i >= len(self.legs):
            self._emit(ev.SessionEnd(t_ns=self._ns(), reason="arrived"))
            self.done = True

    def _lift(self, leg: _Leg) -> None:
        c = self.cfg
        floors = abs(self.world.nodes[leg.v].floor - self.world.nodes[leg.u].floor)
        if self.lift_phase is None:
            self.lift_phase = "wait"
            self.lift_until = self.t + self.rng.uniform(
                c.lift_wait_min_s, c.lift_wait_max_s
            )
            self.lift_start_t = self.t
        elif self.lift_phase == "wait" and self.t >= self.lift_until:
            self.lift_phase = "ride"
            self.lift_until = self.t + c.lift_door_s + c.lift_s_per_floor * floors
            self.ride_start_t = self.t
            self.tracking = ev.TrackingState.PAUSED
            self._emit(
                ev.TrackingChange(
                    t_ns=self._ns(),
                    state=ev.TrackingState.PAUSED,
                    failure_reason="EXCESSIVE_MOTION",
                )
            )
        elif self.lift_phase == "ride" and self.t >= self.lift_until:
            dy_true = leg.b[1] - leg.a[1]
            # ARCore did not see the ride: the AR height does not change, so
            # the true alignment absorbs the vertical move; often the frame
            # also resets.
            self.x_true[1] += dy_true
            if self.rng.random() < c.lift_reset_prob:
                self._reset_frame()
            self.pos = leg.b.copy()
            self.tracking = ev.TrackingState.TRACKING
            self._emit(
                ev.TrackingChange(t_ns=self._ns(), state=ev.TrackingState.TRACKING)
            )
            self._emit(
                ev.MotionEvent(
                    t_ns=self._ns(),
                    kind=ev.MotionKind.LIFT,
                    start_t_ns=self._ns(self.ride_start_t),
                    end_t_ns=self._ns(),
                    dy_m=round(dy_true + self.rng.normal(0.0, c.lift_dy_sd_m), 3),
                )
            )
            target = self.world.nodes[leg.v].floor
            if self.rng.random() < c.floor_answer_prob:
                answer = target
                if self.rng.random() > c.floor_answer_accuracy:
                    others = [f for f in self.world.floors if f != target]
                    answer = others[self.rng.integers(len(others))]
                self._emit(
                    ev.UserAction(
                        t_ns=self._ns(self.t + c.floor_answer_delay_s),
                        action=ev.UserActionKind.FLOOR_ANSWER,
                        value=str(answer),
                    )
                )
            self.lift_phase = None
            self._finish_leg(leg)

    def _tracking_events(self, dt: float) -> None:
        c = self.cfg
        if self.lift_phase == "ride":
            return
        if self.tracking is ev.TrackingState.PAUSED and self.t >= self.loss_until:
            self.tracking = ev.TrackingState.TRACKING
            self._emit(
                ev.TrackingChange(t_ns=self._ns(), state=ev.TrackingState.TRACKING)
            )
            return
        if self.tracking is not ev.TrackingState.TRACKING:
            return
        if self.rng.random() < c.tracking_reset_per_min * dt / 60.0:
            self._emit(
                ev.TrackingChange(
                    t_ns=self._ns(),
                    state=ev.TrackingState.PAUSED,
                    failure_reason="INSUFFICIENT_FEATURES",
                )
            )
            self._reset_frame()
            self.tracking = ev.TrackingState.PAUSED
            self.loss_until = self.t + c.tracking_loss_min_s
        elif self.rng.random() < c.tracking_loss_per_min * dt / 60.0:
            self._emit(
                ev.TrackingChange(
                    t_ns=self._ns(),
                    state=ev.TrackingState.PAUSED,
                    failure_reason="INSUFFICIENT_LIGHT",
                )
            )
            self.tracking = ev.TrackingState.PAUSED
            self.loss_until = self.t + self.rng.uniform(
                c.tracking_loss_min_s, c.tracking_loss_max_s
            )

    # Main loop

    def step(self) -> list[Schema]:
        """Advance one time step; return the events that became due, in order."""
        c = self.cfg
        if not self.done:
            dt = c.dt_s
            self.t += dt
            tau = c.heading_wander_tau_s
            sd = math.radians(c.heading_wander_sd_deg)
            self.wander += (
                -self.wander / tau * dt
                + sd * math.sqrt(2 * dt / tau) * self.rng.normal()
            )
            if self.prompt is not None:
                self._advance_prompt(dt)
            self._move(dt)
            self._tracking_events(dt)
            if self.t > c.max_duration_s and not self.done:
                self._emit(ev.SessionEnd(t_ns=self._ns(), reason="timeout"))
                self.done = True
            if not self.done:
                self._sense()
        due = []
        now = self._ns()
        while self._heap and (self._heap[0][0] <= now or self.done):
            due.append(heapq.heappop(self._heap)[2])
        if self.done:
            due = [e for e in due if e.t_ns <= now or isinstance(e, ev.SessionEnd)]
            due = [e for e in due if not isinstance(e, ev.SessionEnd)] + [
                e for e in due if isinstance(e, ev.SessionEnd)
            ]
        return due

    def _sense(self) -> None:
        c = self.cfg
        n = self.next
        if self.t >= n["clock"]:
            mono = self._ns()
            self._emit(
                ev.ClockPairEvent(
                    t_ns=mono, boot_ns=mono + c.clock_offset_ns, mono_ns=mono
                )
            )
            n["clock"] = self.t + ClockConfig().pair_period_s
        if self.t >= n["truth"]:
            self._truth()
            n["truth"] = self.t + c.truth_period_s
        if self.tracking is not ev.TrackingState.TRACKING:
            return
        self._emit(
            ev.ArPose(
                t_ns=self._ns(),
                T_A_Cgl=fr.to_row_major(self.ar_pose()),
                tracking=ev.TrackingState.TRACKING,
            )
        )
        # Routine queries continue during a prompt: the camera keeps streaming.
        if self.t >= n["query"]:
            cold = self.queries < c.cold_queries
            self._query(api.Priority.COLD if cold else api.Priority.NORMAL)
            self.queries += 1
            n["query"] = self.t + c.query_period_s
        if self.t >= n["ocr"]:
            self._ocr()
            n["ocr"] = self.t + c.ocr_period_s
        if self.t >= n["wifi"]:
            self._wifi()
            n["wifi"] = self.t + c.wifi_period_s


def simulate(
    world: World, scenario: Scenario, cfg: SimConfig, seed: int
) -> list[Schema]:
    """An open-loop session: every event, ground truth included, in order."""
    sim = SessionSim(world, scenario, cfg, seed, policy="passive")
    events = sim.step()
    while not sim.done:
        events += sim.step()
    ev.check_events(events)
    return events


def main() -> None:
    parser = argparse.ArgumentParser(description="Write simulated event logs.")
    parser.add_argument("--case", choices=["worst", "mild"], default="worst")
    parser.add_argument("--sessions", type=int, default=3)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    world = World.pj(args.case)
    cfg = SimConfig()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    for i in range(args.sessions):
        scenario = make_scenario(world, rng, cfg, i)
        events = simulate(world, scenario, cfg, args.seed * 100_000 + i)
        path = args.out / f"{scenario.session_id}.jsonl"
        ev.write_event_log(path, events)
        print(path, len(events))


if __name__ == "__main__":
    main()
