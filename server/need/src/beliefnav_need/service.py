"""The need service behind ``POST /v1/need`` and ``POST /v1/verify``
(docs/06 §4 and §5).

``NeedService`` turns a ``NeedRequest`` into a set, a clarifying question or
the help-desk fallback, and a visiting plan. Explanations are filled from
node fields only, so they cannot invent anything. ``StubVerifier`` stands in
for the vision-language verifier until Step 5: it reads the phone's OCR for
words such as CLOSED and returns a fixed ``p_yes`` per rule. The Step 5
verifier replaces it with scores calibrated on labelled frames (docs/07 §9).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config
from beliefnav_core.schemas import api
from beliefnav_core.schemas import maps as m
from beliefnav_need.availability import within_hours
from beliefnav_need.cards import PlaceCard
from beliefnav_need.clarify import choose_question
from beliefnav_need.conformal import MondrianThresholds
from beliefnav_need.distances import Distances
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.search import SearchProblem, build_problem, choose_set, plan
from beliefnav_need.verify import VerifierCalibration, next_step

# Affordances quoted in an explanation.
EXPLAIN_AFFORDANCES = 3


class RequestError(ValueError):
    """A request the service cannot answer (HTTP 422)."""


@dataclass(frozen=True)
class Fitted:
    """What offline fitting hands to the service."""

    thresholds: dict[float, MondrianThresholds]
    """Thresholds per alpha, for the chosen lambda."""
    lam: float
    verifier: VerifierCalibration


def explain(place: PlaceCard, node: m.SceneNode, t: datetime, dist_m: float) -> str:
    parts = [f"{place.label}, floor {place.floor}"]
    if place.affordances:
        parts.append("offers " + ", ".join(place.affordances[:EXPLAIN_AFFORDANCES]))
    hours = node.knowledge.hours
    if hours is not None and within_hours(node, t):
        day = t.isoweekday()
        hhmm = t.strftime("%H:%M")
        close = min(h.close for h in hours if day in h.days and h.open <= hhmm)
        parts.append(f"open until {close}")
    if np.isfinite(dist_m):
        parts.append(f"about {round(dist_m)} m away")
    return "; ".join(parts)


class NeedService:
    def __init__(
        self,
        pipe: NeedPipeline,
        nav: m.NavGraph,
        help_desk: str,
        fitted: Fitted,
        cfg: NeedConfig | None = None,
    ):
        self.pipe = pipe
        self.cfg = cfg or pipe.cfg
        self.nav = nav
        self.map_version = nav.map_version
        self.help_desk = help_desk
        self.fitted = fitted
        self._dist = {flag: Distances(nav, step_free=flag) for flag in (False, True)}
        self._nav_ids = {n.id for n in nav.nodes}

    def _thresholds(self, alpha: float) -> MondrianThresholds:
        """The fitted alpha closest to the request without being larger."""
        fitted = sorted(self.fitted.thresholds)
        usable = [a for a in fitted if a <= alpha + 1e-12]
        return self.fitted.thresholds[usable[-1] if usable else fitted[0]]

    def _starts(self, belief: Sequence[api.BeliefPlace]) -> list[tuple[str, float]]:
        # An empty belief: the phone does not know where it is yet (D-0204).
        if not belief:
            return []
        starts = []
        for b in belief:
            if b.place_node in self._nav_ids:
                starts.append((b.place_node, b.weight))
            elif b.place_node in self.pipe.nodes:
                starts.append((self.pipe.nodes[b.place_node].nav_node, b.weight))
        if not starts or sum(w for _, w in starts) <= 0.0:
            raise RequestError("the belief names no known place with a weight")
        return starts

    def problem(self, req: api.NeedRequest) -> SearchProblem:
        scored = self.pipe.score(req.text, req.time_local)
        step_free = req.constraints.step_free or req.constraints.avoid_stairs
        help_nav = self.pipe.nodes[self.help_desk].nav_node
        return build_problem(
            self.pipe,
            scored,
            self._dist[step_free],
            self._starts(req.belief),
            help_nav,
            self.cfg,
        )

    def _candidate(self, prob: SearchProblem, k: int, t: datetime) -> api.NeedCandidate:
        place = prob.places[k]
        sc = prob.scored
        d0 = prob.d0[k] if prob.start_known else np.nan
        return api.NeedCandidate(
            scene_node=place.id,
            name=place.label,
            floor=place.floor,
            s_semantic=float(sc.s_cal[k]),
            a_avail=float(sc.avail[k]),
            p_satisfy=float(prob.p[k]),
            explanation=explain(place, self.pipe.nodes[place.id], t, d0),
            dist_m=float(d0) if np.isfinite(d0) else 0.0,
        )

    def handle(self, req: api.NeedRequest) -> api.NeedResponse:
        if req.map_version != self.map_version:
            raise RequestError("map version mismatch")
        prob = self.problem(req)
        th = self._thresholds(req.alpha)
        members = choose_set(prob, th, self.fitted.lam, self.cfg)
        conformal = None
        if not prob.exclusive:
            conformal = api.ConformalInfo(
                alpha=th.alpha,
                qhat=th.threshold(prob.need_class),
                set=[prob.places[int(k)].id for k in members],
                need_class=prob.need_class,
            )
        if len(members) > self.cfg.max_set_size:
            q = choose_question(
                [prob.places[int(k)] for k in members],
                prob.p[members],
                self.cfg.clarify_max_options,
            )
            if q is not None and req.clarification_answer is None:
                return api.NeedResponse(
                    request_id=req.request_id,
                    status=api.NeedStatus.CLARIFY,
                    clarifying_question=q.text,
                    options=list(q.options),
                    candidates=[
                        self._candidate(prob, int(k), req.time_local) for k in members
                    ],
                    conformal=conformal,
                )
            if q is not None:
                if req.clarification_answer not in q.options:
                    raise RequestError("the answer is not one of the options")
                members = members[list(q.answer(req.clarification_answer))]
        if req.tried:
            gone = set(req.tried)
            members = members[[prob.places[int(k)].id not in gone for k in members]]
        if len(members) == 0:
            return api.NeedResponse(
                request_id=req.request_id,
                status=api.NeedStatus.EMPTY,
                conformal=conformal,
                plan=api.NeedPlan(
                    order=[], expected_cost_m=prob.fail0, fallback=self.help_desk
                ),
            )
        p = plan(prob, members, self.cfg)
        return api.NeedResponse(
            request_id=req.request_id,
            status=api.NeedStatus.OK,
            candidates=[self._candidate(prob, int(k), req.time_local) for k in members],
            conformal=conformal,
            plan=api.NeedPlan(
                order=[prob.places[k].id for k in p.order],
                expected_cost_m=p.expected_cost,
                fallback=self.help_desk,
            ),
        )


class StubVerifierConfig(Config):
    """Fixed ``p_yes`` per OCR rule, until the Step 5 verifier."""

    negative_words: tuple[str, ...] = (
        "CLOSED",
        "OUT OF ORDER",
        "NO ENTRY",
        "NOT WORKING",
    )
    positive_words: tuple[str, ...] = ("OPEN",)
    p_negative: float = 0.05
    p_positive: float = 0.9
    p_unknown: float = 0.5
    # Answers: YES at or above, NO at or below, UNSURE in between.
    yes_at: float = 0.7
    no_at: float = 0.3


class StubVerifier:
    def __init__(
        self, calib: VerifierCalibration, cfg: StubVerifierConfig | None = None
    ):
        self.cfg = cfg or StubVerifierConfig()
        self.calib = calib

    def p_yes(self, ocr: Sequence[str]) -> tuple[float, str]:
        text = " ".join(o.upper() for o in ocr)
        for w in self.cfg.negative_words:
            if w in text:
                return self.cfg.p_negative, f"read {w}"
        for w in self.cfg.positive_words:
            if w in text.split():
                return self.cfg.p_positive, f"read {w}"
        return self.cfg.p_unknown, "no deciding text seen"

    def handle(
        self,
        meta: api.VerifyMeta,
        pipe: NeedPipeline,
        t: datetime,
        frame: bytes | None = None,
    ) -> api.VerifyResponse:
        """The stand-in reads only the phone's text, not the frame."""
        p, evidence = self.p_yes([o.text for o in meta.ocr])
        return self.respond(meta, pipe, t, p, evidence)

    def respond(
        self,
        meta: api.VerifyMeta,
        pipe: NeedPipeline,
        t: datetime,
        p: float,
        evidence: str,
    ) -> api.VerifyResponse:
        """The answer, the cached posterior and the next step for ``p_yes``."""
        if p >= self.cfg.yes_at:
            answer = api.VerifyAnswer.YES
        elif p <= self.cfg.no_at:
            answer = api.VerifyAnswer.NO
        else:
            answer = api.VerifyAnswer.UNSURE
        if answer is not api.VerifyAnswer.UNSURE and meta.scene_node in pipe.nodes:
            node = pipe.nodes[meta.scene_node]
            prior = node.knowledge.availability_prior
            prior = pipe.cfg.default_availability_prior if prior is None else prior
            post = self.calib.posterior(prior, answer is api.VerifyAnswer.YES)
            pipe.cache.record(meta.scene_node, t, post)
        step, p_after = next_step(
            self.calib, answer, meta.prior, pipe.cfg.replan_threshold
        )
        return api.VerifyResponse(
            request_id=meta.request_id,
            p_yes=p,
            answer=answer,
            evidence=evidence,
            next=step,
            p_after=p_after,
        )
