import io
import uuid
from datetime import datetime

from PIL import Image

from beliefnav_core.schemas import api
from beliefnav_need.cards import PlaceCard
from beliefnav_need.verify import VerifierCalibration
from beliefnav_need.vlm_verify import (
    Platt,
    VerifierFit,
    VlmScorer,
    VlmVerifier,
    upright,
)


def jpeg(w=8, h=4) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h)).save(buf, "JPEG")
    return buf.getvalue()


class FakeModel:
    def __init__(self, yes: float, no: float):
        self.yes, self.no, self.sent = yes, no, []

    def _chat(self, messages, **extra):
        self.sent.append((messages, extra))
        top = [
            {"token": "Yes", "logprob": self.yes},
            {"token": "No", "logprob": self.no},
        ]
        return {"choices": [{"logprobs": {"content": [{"top_logprobs": top}]}}]}


PLACE = PlaceCard("p", "ROOM", "CR 1", 5, "n", (), ("lecture",), (), "")
FIT = VerifierFit(
    version="t",
    platt={"OPEN": Platt(1.0, 0.0)},
    pooled=Platt(0.5, -1.0),
    calibration=VerifierCalibration(0.5, 0.9, 0.8),
    template_sha256="x",
)


def test_frames_are_turned_upright_and_sent_with_the_question():
    img = Image.open(io.BytesIO(upright(jpeg(8, 4), -90)))
    assert img.size == (4, 8)
    model = FakeModel(-0.1, -2.4)
    lo = VlmScorer(model).logodds(jpeg(), PLACE, "OPEN")
    assert abs(lo - 2.3) < 1e-9
    messages, extra = model.sent[0]
    content = messages[1]["content"]
    assert content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "open" in content[1]["text"] and "CR 1" in content[1]["text"]
    assert extra["max_tokens"] == 1 and extra["logprobs"]


def test_the_fit_round_trips_and_falls_back_to_the_pooled_layer():
    fit = VerifierFit.from_dict(FIT.to_dict())
    assert fit == FIT
    assert fit.p_yes("OPEN", 0.0) == 0.5
    assert abs(fit.p_yes("PRESENT", 2.0) - 0.5) < 1e-9  # pooled: 0.5 * 2 - 1


def test_a_closed_sign_settles_the_check_before_the_model():
    v = VlmVerifier(VlmScorer(FakeModel(-0.05, -3.0)), FIT)
    p, ev = v.p_yes_frame(jpeg(), PLACE, "OPEN", ["CLOSED"])
    assert p == v.cfg.p_negative and ev == "read CLOSED"
    p, ev = v.p_yes_frame(jpeg(), PLACE, "OPEN", ["S-508"])
    assert p > 0.9 and ev == "camera frame (t)"


def test_the_verifier_answers_with_the_step():
    v = VlmVerifier(VlmScorer(FakeModel(-3.0, -0.05)), FIT)

    from types import SimpleNamespace

    pipe = SimpleNamespace(
        cards=[PLACE], nodes={}, cfg=SimpleNamespace(replan_threshold=0.3)
    )

    meta = api.VerifyMeta(
        request_id=uuid.uuid4(),
        map_version="b_v1-aaaa",
        scene_node="p",
        question_template=api.QuestionTemplate.OPEN,
        prior=0.6,
    )
    r = v.handle(meta, pipe, datetime(2026, 10, 26, 11), frame=jpeg())
    assert r.answer == api.VerifyAnswer.NO and r.next == api.VerifyNext.NEXT
