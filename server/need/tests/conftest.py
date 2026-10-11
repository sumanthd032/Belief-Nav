import pytest

from beliefnav_need.cards import cards
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.stub import StubModel
from beliefnav_sim import need_world as nw


@pytest.fixture(scope="session")
def world():
    return nw.build()


@pytest.fixture(scope="session")
def needs(world):
    return nw.generate(world, 4000, seed=5)


@pytest.fixture(scope="session")
def pipe(world, needs):
    embedder = HashingEmbedder()
    p = NeedPipeline(
        world.scene,
        world.timetables,
        StubModel(),
        Retriever(cards(world.scene), embedder),
    )
    return fit(p, [n for n in needs if n.split == "train"], embedder)
