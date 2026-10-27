"""Run the API on the server: the need service on the vLLM model, over TLS.

    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_api.serve

The model is served by vLLM on the loopback address (``beliefnav-vllm``
systemd unit); this process fits the need pipeline on it and serves
``/healthz``, ``/v1/need`` and ``/v1/verify`` on port 8443 with the
self-signed certificate that the app pins (docs/11 §5).

The need service answers on the current map of ``ServeConfig.need_building``
with its knowledge rules (``server/need/configs/<building>.json``, D-0207,
D-0208); without a published map or rules it answers on the simulated need
world. The calibrator, the classifier and the conformal thresholds are fitted
on the simulated world (building-independent features); fitting calls the
model a few thousand times, so the fitted state is cached under
``$BELIEFNAV_DATA/models/need-fitted`` and keyed by everything it depends on.
A new map version needs a restart of the service. Thresholds fitted on the
building's own needs (``beliefnav_eval.pj_need_eval --write-thresholds``,
D-0223) replace the simulated world's when their file exists.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import os
import pickle
import time
from pathlib import Path

from beliefnav_api.app import create_app
from beliefnav_api.feedback import FeedbackStore
from beliefnav_api.keys import DEFAULT_PATH, KeyStore
from beliefnav_api.localize.models import GpuModels
from beliefnav_api.localize.routes import LocalizeService
from beliefnav_api.studio.accounts import AccountStore
from beliefnav_api.studio.drafts import DraftStore
from beliefnav_api.studio.routes import Studio
from beliefnav_api.studio.web import StudioFiles
from beliefnav_api.tunnel import TunnelAddress
from beliefnav_core.config import NeedConfig
from beliefnav_core.config.base import Config, canonical_hash
from beliefnav_core.mapstore import MapStore
from beliefnav_need.cards import cards
from beliefnav_need.conformal import MondrianThresholds
from beliefnav_need.distances import Distances
from beliefnav_need.embed import HashingEmbedder
from beliefnav_need.fit import fit
from beliefnav_need.model import PromptTemplate
from beliefnav_need.pipeline import NeedPipeline
from beliefnav_need.retrieval import Retriever
from beliefnav_need.search import fit_thresholds
from beliefnav_need.service import Fitted, NeedService, StubVerifier
from beliefnav_need.vllm import VllmModel, VllmModelConfig
from beliefnav_need.vlm_verify import VerifierFit, VlmScorer, VlmVerifier
from beliefnav_sim import need_world as nw
from beliefnav_sim.need_sessions import (
    NeedSessionConfig,
    replay_items,
    verifier_calibrations,
)

log = logging.getLogger("beliefnav.serve")


class ServeConfig(Config):
    host: str = "0.0.0.0"
    port: int = 8443
    tls_dir: str = "~/.config/beliefnav/tls"
    # Hashed per-device keys, outside git (D-0089).
    api_keys: str = DEFAULT_PATH
    vllm_url: str = "http://127.0.0.1:8001"
    # The resident checkpoint (D-0086), for the records and the cache key.
    checkpoint: str = "Qwen/Qwen3-VL-8B-Instruct-FP8"
    revision: str = "9cdc6310a8cb770ce18efaf4e9935334512aee45"
    fit_pool: int = 3000
    fit_seed: int = 21
    train_needs: int = 600
    calibration_needs: int = 400
    alphas: tuple[float, ...] = (0.05, 0.1, 0.2)
    lam: float = 0.5
    vllm_wait_s: float = 900.0
    # The building the need service answers on (D-0208); "" for the simulator.
    need_building: str = "bmsce_pj"
    # The arrival-check fit of beliefnav_eval.verify_calib, under the data
    # root; without it /v1/verify keeps the OCR stand-in (S12.5).
    verifier_fit: str = "models/verifier/current.json"
    # Conformal thresholds fitted on the building's needs, under the data
    # root; without the file the simulated world's are served (D-0223).
    need_thresholds: str = "models/need-thresholds/{building}.json"


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def cache_key(cfg: ServeConfig, need_cfg: NeedConfig) -> str:
    fit_fields = (
        "checkpoint",
        "revision",
        "fit_pool",
        "fit_seed",
        "train_needs",
        "calibration_needs",
        "alphas",
        "lam",
    )
    parts = {
        "serve": canonical_hash({f: getattr(cfg, f) for f in fit_fields}),
        "need": canonical_hash(need_cfg),
        "templates": [PromptTemplate.load(n).sha256 for n in ("score", "expand")],
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def wait_for_vllm(model: VllmModel, cfg: ServeConfig) -> None:
    t0 = time.time()
    while True:
        try:
            model.post(
                f"{cfg.vllm_url}/v1/chat/completions",
                {
                    "model": model.cfg.model,
                    "messages": [{"role": "user", "content": "Ready?"}],
                    "max_tokens": 1,
                },
            )
            return
        except OSError:
            if time.time() - t0 > cfg.vllm_wait_s:
                raise
            time.sleep(5)


def build(cfg: ServeConfig) -> tuple[NeedService, StubVerifier]:
    need_cfg = NeedConfig()
    world = nw.build()
    model = VllmModel(
        VllmModelConfig(
            base_url=cfg.vllm_url, checkpoint=cfg.checkpoint, revision=cfg.revision
        )
    )
    wait_for_vllm(model, cfg)
    embedder = HashingEmbedder()
    pipe = NeedPipeline(
        world.scene,
        world.timetables,
        model,
        Retriever(cards(world.scene), embedder, need_cfg),
        need_cfg,
    )
    cache = data_root() / "models/need-fitted" / f"{cache_key(cfg, need_cfg)}.pkl"
    sim = NeedSessionConfig()
    if cache.exists():
        with cache.open("rb") as fh:
            pipe.calibrator, pipe.classifier, fitted = pickle.load(fh)
        log.info("fitted state loaded from %s", cache)
    else:
        t0 = time.time()
        needs = nw.generate(world, cfg.fit_pool, cfg.fit_seed)
        train = [n for n in needs if n.split == "train"][: cfg.train_needs]
        cal = [n for n in needs if n.split == "cal1"][: cfg.calibration_needs]
        fit(pipe, train, embedder)
        items = replay_items(
            world,
            pipe,
            cal,
            Distances(world.nav, step_free=False),
            need_cfg,
            sim,
            seed=cfg.fit_seed,
        )
        thresholds = {
            a: fit_thresholds(items, cfg.lam, a, need_cfg) for a in cfg.alphas
        }
        calib = verifier_calibrations((need_cfg.verifier_accept,), sim, cfg.fit_seed)
        fitted = Fitted(thresholds, cfg.lam, calib[need_cfg.verifier_accept])
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open("wb") as fh:
            pickle.dump((pipe.calibrator, pipe.classifier, fitted), fh)
        log.info("fitted in %.0f s, cached at %s", time.time() - t0, cache)
    served = served_building(cfg)
    if served is None:
        service = NeedService(pipe, world.nav, world.help_desk, fitted, need_cfg)
    else:
        scene, nav, help_desk = served
        live = NeedPipeline(
            scene,
            {},  # no timetables in the building (D-0206)
            model,
            Retriever(cards(scene), embedder, need_cfg),
            need_cfg,
            calibrator=pipe.calibrator,
            classifier=pipe.classifier,
        )
        own = building_thresholds(cfg)
        if own is not None:
            thresholds, meta = own
            fitted = dataclasses.replace(fitted, thresholds=thresholds)
            log.info(
                "conformal thresholds of %s, fitted on %s (%s)",
                cfg.need_building,
                meta.get("map_version"),
                meta.get("exp_id"),
            )
        service = NeedService(live, nav, help_desk, fitted, need_cfg)
    log.info("need service on %s", service.map_version)
    fit_path = data_root() / cfg.verifier_fit
    if fit_path.exists():
        fit_ = VerifierFit.load(fit_path)
        log.info("arrival checks on the model, %s", fit_.version)
        return service, VlmVerifier(VlmScorer(model), fit_)
    log.info("arrival checks on the OCR stand-in (no %s)", fit_path)
    return service, StubVerifier(fitted.verifier)


def thresholds_path(cfg: ServeConfig) -> Path:
    return data_root() / cfg.need_thresholds.format(building=cfg.need_building)


def building_thresholds(cfg: ServeConfig):
    """The building's own thresholds per alpha and the file's metadata, or
    None. Every served alpha must be in the file."""
    path = thresholds_path(cfg)
    if not path.exists():
        return None
    doc = json.loads(path.read_text())
    if float(doc["lam"]) != cfg.lam:
        raise ValueError(f"{path} was fitted at lambda {doc['lam']}, not {cfg.lam}")
    th = {
        float(a): MondrianThresholds.from_dict(t) for a, t in doc["thresholds"].items()
    }
    missing = set(cfg.alphas) - set(th)
    if missing:
        raise ValueError(f"{path} has no thresholds for alpha {sorted(missing)}")
    return th, {k: v for k, v in doc.items() if k != "thresholds"}


def served_building(cfg: ServeConfig, rules_dir: Path | None = None):
    """Scene graph, navigation graph and help desk of the building's current
    map, or None when it has no published map or no knowledge rules."""
    from beliefnav_core.paths import repo_root
    from beliefnav_core.schemas import maps as m
    from beliefnav_need.knowledge import KnowledgeRules

    b = cfg.need_building
    rules = (rules_dir or repo_root() / "server/need/configs") / f"{b}.json"
    maps = MapStore(data_root() / "maps")
    version = maps.current(b) if b else None
    if version is None or not rules.exists():
        return None
    bundle = maps.version_dir(b, version) / "bundle"
    scene = m.SceneGraph.model_validate_json((bundle / "scene_graph.json").read_text())
    nav = m.NavGraph.model_validate_json((bundle / "nav_graph.json").read_text())
    help_desk = KnowledgeRules.load(rules).help_desk
    if help_desk not in {n.id for n in scene.nodes}:
        raise ValueError(f"help desk {help_desk} is not in {version}")
    return scene, nav, help_desk


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = ServeConfig()
    tls = Path(cfg.tls_dir).expanduser()
    app = create_app(keys=KeyStore(cfg.api_keys))
    app.state.need, app.state.verifier = build(cfg)
    app.state.maps = MapStore(data_root() / "maps")
    app.state.feedback = FeedbackStore(data_root() / "feedback")
    app.state.tunnel = TunnelAddress()
    studio_web = Path(__file__).resolve().parents[4] / "apps/map-studio/dist"
    if studio_web.is_dir():
        app.mount(
            "/studio", StudioFiles(directory=studio_web, html=True), name="studio"
        )
    app.state.localize = LocalizeService(app.state.maps, GpuModels)
    try:
        t0 = time.time()
        warmed = app.state.localize.warm()
        log.info("localization ready for %s in %.0f s", warmed, time.time() - t0)
    except Exception:  # the API still serves maps, need and Studio
        log.exception("localization could not be loaded")
    app.state.studio = Studio(
        accounts=AccountStore(Path.home() / ".config/beliefnav/studio-accounts.json"),
        drafts=DraftStore(
            data_root() / "studio" / "drafts", app.state.maps, data_root()
        ),
        maps=app.state.maps,
        feedback=app.state.feedback,
    )
    uvicorn.run(
        app,
        host=cfg.host,
        port=cfg.port,
        ssl_certfile=str(tls / "server.crt"),
        ssl_keyfile=str(tls / "server.key"),
    )


if __name__ == "__main__":
    main()
