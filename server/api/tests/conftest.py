from datetime import UTC, datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient

from beliefnav_api.app import create_app
from beliefnav_api.keys import HEADER, KeyStore
from beliefnav_core.config import NeedConfig
from beliefnav_need.cards import cards
from beliefnav_need.distances import Distances
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.search import fit_thresholds
from beliefnav_need.service import Fitted, NeedService, StubVerifier
from beliefnav_need.stub import StubModel
from beliefnav_sim import need_world as nw
from beliefnav_sim.need_sessions import (
    NeedSessionConfig,
    replay_items,
    verifier_calibrations,
)

ALPHAS = (0.05, 0.1, 0.2)
LAMBDA = 0.5
# Tuesday 09:45 in Bengaluru, just before the needs asked at 10:00.
NOW = datetime(2026, 10, 13, 4, 15, tzinfo=UTC)


@pytest.fixture(scope="session")
def world():
    return nw.build()


@pytest.fixture(scope="session")
def service(world):
    cfg = NeedConfig()
    needs = nw.generate(world, 3000, seed=21)
    e = HashingEmbedder()
    pipe = NeedPipeline(
        world.scene,
        world.timetables,
        StubModel(),
        Retriever(cards(world.scene), e),
        cfg,
    )
    fit(pipe, [n for n in needs if n.split == "train"], e)
    cal = [n for n in needs if n.split == "cal1"]
    sim = NeedSessionConfig()
    items = replay_items(
        world, pipe, cal, Distances(world.nav, step_free=False), cfg, sim, seed=21
    )
    thresholds = {a: fit_thresholds(items, LAMBDA, a, cfg) for a in ALPHAS}
    calib = verifier_calibrations((cfg.verifier_accept,), sim, seed=21)
    fitted = Fitted(thresholds, LAMBDA, calib[cfg.verifier_accept])
    return NeedService(pipe, world.nav, world.help_desk, fitted, cfg)


@pytest.fixture(scope="session")
def keys(tmp_path_factory):
    store = KeyStore(tmp_path_factory.mktemp("keys") / "api-keys.json")
    _, key = store.issue("test-phone")
    return store, key


@pytest.fixture(scope="session")
def app(service, keys):
    app = create_app(clock=lambda: NOW, keys=keys[0])
    app.state.need = service
    app.state.verifier = StubVerifier(service.fitted.verifier)
    return app


@pytest.fixture(scope="session")
def client(app, keys):
    return TestClient(app, headers={HEADER: keys[1]})


@pytest.fixture
def rng():
    return np.random.default_rng(0)
