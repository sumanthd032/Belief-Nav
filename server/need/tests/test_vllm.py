import math

import pytest

from beliefnav_need.cards import PlaceCard
from beliefnav_need.vllm import VllmModel, VllmModelConfig, p_yes


def lp(token, p):
    return {"token": token, "logprob": math.log(p)}


def test_p_yes_renormalises_over_yes_and_no():
    assert p_yes([lp("Yes", 0.6), lp("No", 0.2), lp("Maybe", 0.1)]) == pytest.approx(
        0.75
    )


def test_p_yes_sums_token_variants():
    top = [lp("Yes", 0.3), lp(" yes", 0.1), lp("No", 0.4)]
    assert p_yes(top) == pytest.approx(0.5)


def test_p_yes_floors_a_missing_answer_at_the_lowest_listed():
    top = [lp("Yes", 0.9), lp("Sure", 0.05), lp("The", 0.01)]
    assert p_yes(top) == pytest.approx(0.9 / 0.91)


class FakeServer:
    def __init__(self):
        self.bodies = []

    def __call__(self, url, body):
        self.bodies.append((url, body))
        if body.get("logprobs"):
            top = [lp("Yes", 0.8), lp("No", 0.2)]
            return {"choices": [{"logprobs": {"content": [{"top_logprobs": top}]}}]}
        return {"choices": [{"message": {"content": '["printer", "copier"]'}}]}


def place():
    return next(iter(_cards()))


def _cards():
    from beliefnav_need.cards import cards
    from beliefnav_sim import need_world as nw

    return cards(nw.build().scene)


def test_score_asks_for_one_token_with_logprobs():
    fake = FakeServer()
    m = VllmModel(VllmModelConfig(concurrency=2), post=fake)
    p = place()
    out = m.score("print my notes", [p, p])
    assert out.tolist() == pytest.approx([0.8, 0.8])
    url, body = fake.bodies[0]
    assert url.endswith("/v1/chat/completions")
    assert body["max_tokens"] == 1 and body["top_logprobs"] == 20
    assert body["temperature"] == 0.0
    assert body["messages"][0]["role"] == "system"


def test_expand_parses_the_json_list():
    m = VllmModel(post=FakeServer())
    assert m.expand("print my notes") == ["printer", "copier"]


def test_place_card_type():
    assert isinstance(place(), PlaceCard)
