import numpy as np
import pytest

from beliefnav_core.config import NeedConfig
from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.retrieval import Retriever
from beliefnav_need.stub import StubModel
from beliefnav_sim import need_world as nw

WORLD = nw.build()
CARDS = cards(WORLD.scene)
RETRIEVER = Retriever(CARDS, HashingEmbedder())
MODEL = StubModel()


def test_hashing_embedder_is_normalised_and_deterministic():
    e = HashingEmbedder()
    a = e.embed(["I need to print", "water please"], "query")
    b = HashingEmbedder().embed(["I need to print", "water please"], "query")
    assert np.array_equal(a, b)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0)
    sim = e.embed(["printer"], "query") @ e.embed(["printing", "bench"], "passage").T
    assert sim[0, 0] > sim[0, 1]


def test_top_n_and_order():
    r = RETRIEVER.retrieve("Where can I take a printout?", ["print"])
    assert len(r.index) == NeedConfig().recall_top_n
    assert np.all(np.diff(r.similarity) <= 1e-12)
    assert CARDS[int(r.index[0])].id in {"F4-O-COPY", "F5-O-PRINTER-OFFICE"} or (
        "print" in CARDS[int(r.index[0])].affordances
    )


@pytest.mark.parametrize(
    ("need", "place"),
    [
        ("Take me to CR 504", "F5-R-CR504"),
        ("where is cr504", "F5-R-CR504"),
        ("I have to meet Dr. Mike", "F5-R-CAB1"),
        ("Where is the HOD office?", "F5-R-OFFICE"),
        ("directions to DR NOVEMBAR", "F5-R-CAB2"),
    ],
)
def test_named_places_are_always_recalled(need, place):
    i = next(k for k, c in enumerate(CARDS) if c.id == place)
    r = RETRIEVER.retrieve(need, [])
    assert i in r.named
    assert i in r.index.tolist()


def test_short_codes_do_not_match_by_accident():
    named = {CARDS[i].id for i in RETRIEVER.named("Take me to CR 540")}
    assert "F5-R-CR504" not in named


def test_recall_of_a_satisfying_place_on_training_needs():
    needs = [
        n
        for n in nw.generate(WORLD, 600, seed=11)
        if n.split == "train" and n.satisfying
    ]
    hits = 0
    for n in needs:
        r = RETRIEVER.retrieve(n.text, MODEL.expand(n.text))
        got = {CARDS[int(i)].id for i in r.index}
        hits += bool(got & set(n.satisfying))
    assert hits / len(needs) > 0.9
