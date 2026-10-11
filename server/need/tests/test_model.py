import os

import numpy as np
import pytest

from beliefnav_need.cards import cards
from beliefnav_need.hf import parse_list
from beliefnav_need.model import TEMPLATE_VERSION, PromptTemplate
from beliefnav_need.stub import StubModel, StubModelConfig
from beliefnav_need.text import stem, terms
from beliefnav_sim import need_world as nw

WORLD = nw.build()
CARDS = cards(WORLD.scene)


def test_templates_are_versioned_files():
    for name in ("score", "expand"):
        t = PromptTemplate.load(name)
        assert t.version == TEMPLATE_VERSION
        assert len(t.sha256) == 64
        assert t.system and t.user
    msgs = PromptTemplate.load("score").messages(need="I am thirsty", place="Water")
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "I am thirsty" in msgs[1]["content"]
    assert "open" in msgs[1]["content"], "the question is about the kind of place"


def test_stemmer_matches_word_forms():
    assert stem("charging") == stem("charger") == stem("charge")
    assert stem("classes") == stem("class")
    assert stem("copies") == stem("copy")
    assert "print" in terms("Where can I take a printout? printer")


def test_cards_cover_rooms_pois_and_objects():
    kinds = {c.kind for c in CARDS}
    assert kinds == {"ROOM", "POI", "OBJECT"}
    copy = next(c for c in CARDS if c.id == "F4-O-COPY")
    assert "photocopy" in copy.affordances
    assert "Print and copy counter" in copy.describe()


def test_stub_expands_with_its_lexicon():
    m = StubModel()
    assert m.expand("Where is the xerox?") == ["photocopy"]
    assert "first aid" in m.expand("I cut my finger, where is first aid?")
    assert m.expand("Someone fainted, I need help") == [], "a deliberate gap"


def test_stub_scores_are_deterministic_probabilities():
    m = StubModel()
    a = m.score("I need to print my assignment", CARDS)
    b = StubModel().score("I need to print my assignment", CARDS)
    assert np.array_equal(a, b)
    assert np.all((a > 0) & (a < 1))
    other = StubModel(StubModelConfig(seed=1)).score(
        "I need to print my assignment", CARDS
    )
    assert not np.array_equal(a, other), "the seed changes the noise"


def test_stub_ranks_relevant_places_first():
    m = StubModel()
    hits = 0
    total = 0
    for intent in nw.INTENTS:
        relevant = set(WORLD.relevant(intent))
        for text in intent.templates:
            s = m.score(text, CARDS)
            top = CARDS[int(np.argmax(s))].id
            hits += top in relevant
            total += 1
    assert hits / total > 0.75


def test_stub_matches_names():
    s = StubModel().score("Take me to CR 504", CARDS)
    assert CARDS[int(np.argmax(s))].id == "F5-R-CR504"


def test_parse_list_reads_model_output():
    assert parse_list('Sure: ["printer", "copy shop"]', 8) == ["printer", "copy shop"]
    assert parse_list("no list here", 8) == []
    assert parse_list('["a", 3, "b"]', 1) == ["a"]
    assert parse_list("[broken", 8) == []


@pytest.mark.skipif(
    os.environ.get("BELIEFNAV_HF_TESTS") != "1",
    reason="needs the llm group and a cached model (BELIEFNAV_HF_TESTS=1)",
)
def test_hf_model_scores_and_expands():
    from beliefnav_need.hf import HfModel

    m = HfModel()
    water = next(c for c in CARDS if c.id == "F5-O-WATER")
    office = next(c for c in CARDS if c.id == "F5-R-OFFICE")
    s = m.score("I am thirsty", [water, office])
    assert s.shape == (2,)
    assert s[0] > s[1]
    assert isinstance(m.expand("I need to print my assignment"), list)
