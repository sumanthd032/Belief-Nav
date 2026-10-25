"""RQ3, active disambiguation in simulation (docs/09 §3.4, S13.4), until the
prompt pilot of the final visit (docs/18).

E-02-05's closed loop with today's engine (Steps 10 and 11 changed it): the
same worst-case scenarios, each run with the simulated user following the
engine's information-gain prompts, turning to a random direction from the
same action set when prompted, or ignoring prompts (passive); the engine
commits at the deployed threshold; Wi-Fi evidence off (the PJ map has none)
and on.

Run from ``server/``:
    uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.rq3 --out DIR
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from beliefnav_core.config import BeliefConfig, FusionConfig
from beliefnav_eval import metrics, runs
from beliefnav_eval.step2 import Step2Config, _bundle, _median_ci
from beliefnav_sim.session import SimConfig, make_scenario
from beliefnav_sim.world import World

POLICIES = {"engine": "IG prompts", "random": "random prompts", "passive": "passive"}


def run(out: Path, exp_id: str | None = None) -> dict:
    from beliefnav_eval.engine import Engine

    cfg, sim, base = Step2Config(), SimConfig(), BeliefConfig()
    world = World.pj("worst")
    rng = np.random.default_rng(cfg.seed_closed_loop)
    scenarios = [make_scenario(world, rng, sim, i) for i in range(cfg.n_closed_loop)]
    rows: dict[str, dict] = {}
    for wifi_name, beta_wifi in (("Wi-Fi off", 0.0), ("Wi-Fi on", 1.0)):
        belief = base.model_copy(update={"fusion": FusionConfig(beta_wifi=beta_wifi)})
        for policy, label in POLICIES.items():
            with Engine(
                _bundle("worst"), {"belief": belief.model_dump(mode="json")}
            ) as eng:
                res = [
                    runs.run_closed_loop(
                        eng, world, sc, sim, cfg.seed_closed_loop * 1000 + i, policy
                    )
                    for i, sc in enumerate(scenarios)
                ]
            ttc = [metrics.time_to_correct_commit(r, 0.0) for r in res]
            got = [x for x in ttc if x is not None]
            med, lo, hi = _median_ci(got, cfg)
            integ = metrics.integrity(res, 0.0)
            rows[f"{wifi_name}/{label}"] = {
                "wifi": wifi_name,
                "policy": label,
                "median_ttc_s": med,
                "ci": [lo, hi],
                "success_within_s": sum(
                    x is not None and x <= cfg.success_window_s for x in ttc
                )
                / len(ttc),
                "mean_prompts": float(np.mean([r.prompts for r in res])),
                "misleading": integ.misleading,
                "availability": integ.availability,
            }
            print(wifi_name, label, rows[f"{wifi_name}/{label}"]["median_ttc_s"])
    doc = {
        "scenarios": cfg.n_closed_loop,
        "tau": base.commit.min_weight,
        "success_window_s": cfg.success_window_s,
        "rows": rows,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "rq3.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(exp_id, {"step2": cfg, "sim": sim, "belief": base}), out
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    run(a.out, a.exp_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
