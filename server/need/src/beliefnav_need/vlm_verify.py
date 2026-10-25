"""The arrival check on the resident vision-language model (S12.5, docs/07
§6.3).

The phone sends one frame at the place with the question for its kind (open,
present, working, free seat) and the text it read. The model answers Yes or
No about the frame; its log-odds go through a Platt layer per question,
fitted on labelled frames (``beliefnav_eval.verify_calib``), into ``p_yes``.
A deciding sign the phone read (CLOSED, OUT OF ORDER) still settles the
answer, as in the stand-in. The sensitivity and specificity of the answer at
``tau`` come from the same frames and drive the Bayes update and the next
step (``verify.next_step``).

Without a calibration file the API keeps the OCR stand-in: an uncalibrated
model probability is never served (docs/07 §9).
"""

from __future__ import annotations

import base64
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from beliefnav_core.config.base import Config
from beliefnav_core.schemas import api
from beliefnav_need.cards import PlaceCard
from beliefnav_need.model import PromptTemplate, sigmoid
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.service import StubVerifier, StubVerifierConfig
from beliefnav_need.verify import VerifierCalibration
from beliefnav_need.vllm import logodds

VERIFY_TEMPLATE = "verify"
# Re-encoding after turning the frame upright.
JPEG_QUALITY = 90


class VlmVerifierConfig(Config):
    """The question asked for each ``QuestionTemplate``."""

    open_question: str = (
        "Is this place open and usable right now: door open or unlocked, "
        "lights on, no closed sign?"
    )
    present_question: str = (
        "Is this place or the thing it names visible in the picture?"
    )
    working_question: str = (
        "Does the thing this place names look like it is working, with no "
        "out-of-order sign?"
    )
    free_seat_question: str = "Is there a free seat visible in the picture?"
    # The phone sends the camera's image as the sensor gives it: on the A56
    # held upright that is turned a quarter left, so it is turned back here
    # (counter-clockwise degrees). A phone held sideways gets a turned image;
    # VerifyMeta carries no roll.
    upright_rotation_deg: int = -90
    top_logprobs: int = 20


@dataclass(frozen=True)
class Platt:
    a: float
    b: float

    def __call__(self, lo: float) -> float:
        return float(sigmoid(np.array([self.a * lo + self.b]))[0])


@dataclass(frozen=True)
class VerifierFit:
    """What ``verify_calib`` fits: a Platt layer per question (``pooled`` for
    questions with too few frames) and the answer's confusion at ``tau``."""

    version: str
    platt: dict[str, Platt]
    pooled: Platt
    calibration: VerifierCalibration
    template_sha256: str

    def p_yes(self, question: str, lo: float) -> float:
        return self.platt.get(question, self.pooled)(lo)

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "platt": {q: [p.a, p.b] for q, p in self.platt.items()},
            "pooled": [self.pooled.a, self.pooled.b],
            "calibration": {
                "tau": self.calibration.tau,
                "sensitivity": self.calibration.sensitivity,
                "specificity": self.calibration.specificity,
            },
            "template_sha256": self.template_sha256,
        }

    @classmethod
    def from_dict(cls, d: dict) -> VerifierFit:
        return cls(
            version=d["version"],
            platt={q: Platt(*ab) for q, ab in d["platt"].items()},
            pooled=Platt(*d["pooled"]),
            calibration=VerifierCalibration(**d["calibration"]),
            template_sha256=d["template_sha256"],
        )

    @classmethod
    def load(cls, path: Path) -> VerifierFit:
        return cls.from_dict(json.loads(path.read_text()))


def image_url(jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()


def upright(jpeg: bytes, rotation_deg: int) -> bytes:
    if rotation_deg % 360 == 0:
        return jpeg
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg))
    buf = io.BytesIO()
    img.rotate(rotation_deg, expand=True).save(buf, "JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


class VlmScorer:
    """Raw log-odds of Yes for a frame, a place and a question."""

    def __init__(self, model, cfg: VlmVerifierConfig | None = None):
        self.model = model
        self.cfg = cfg or VlmVerifierConfig()
        self.template = PromptTemplate.load(VERIFY_TEMPLATE)

    def logodds(self, jpeg: bytes, place: PlaceCard, question: str) -> float:
        [system, user] = self.template.messages(
            place=place.describe(),
            question=getattr(self.cfg, f"{question.lower()}_question"),
        )
        messages = [
            system,
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url(
                                upright(jpeg, self.cfg.upright_rotation_deg)
                            )
                        },
                    },
                    {"type": "text", "text": user["content"]},
                ],
            },
        ]
        out = self.model._chat(
            messages,
            max_tokens=1,
            logprobs=True,
            top_logprobs=self.cfg.top_logprobs,
        )
        return logodds(out["choices"][0]["logprobs"]["content"][0]["top_logprobs"])


class VlmVerifier(StubVerifier):
    """The served verifier once a fit exists; the stand-in's OCR rule first."""

    def __init__(
        self,
        scorer: VlmScorer,
        fit: VerifierFit,
        cfg: StubVerifierConfig | None = None,
    ):
        super().__init__(fit.calibration, cfg)
        self.scorer = scorer
        self.fit = fit

    def p_yes_frame(
        self,
        jpeg: bytes | None,
        place: PlaceCard | None,
        question: str,
        ocr: Sequence[str],
    ) -> tuple[float, str]:
        p, evidence = self.p_yes(ocr)
        if evidence.startswith("read ") or jpeg is None or place is None:
            return p, evidence
        lo = self.scorer.logodds(jpeg, place, question)
        return self.fit.p_yes(question, lo), f"camera frame ({self.fit.version})"

    def handle(
        self,
        meta: api.VerifyMeta,
        pipe: NeedPipeline,
        t: datetime,
        frame: bytes | None = None,
    ) -> api.VerifyResponse:
        place = next((c for c in pipe.cards if c.id == meta.scene_node), None)
        p, evidence = self.p_yes_frame(
            frame, place, meta.question_template.value, [o.text for o in meta.ocr]
        )
        return self.respond(meta, pipe, t, p, evidence)
