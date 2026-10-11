"""Small simulated event logs committed as replay regression fixtures.

Two sessions on the worst-case PJ building, from a fixed seed: the first
session that takes the stairs between floors and the first that takes the
lift. The Kotlin replay tests replay them and compare the trace with the
committed expected trace (``*.trace.jsonl``).

Run from ``server/``:  uv run python -m beliefnav_sim.regression
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from beliefnav_core.paths import fixtures_dir
from beliefnav_core.schemas import eventlog as ev
from beliefnav_core.schemas import maps as m
from beliefnav_sim.session import SimConfig, make_scenario, simulate
from beliefnav_sim.world import World

SEED = 2026
MAX_TRIES = 200


def sessions() -> dict[str, list]:
    """Name to events, for one stairs session and one lift session."""
    world = World.pj("worst")
    cfg = SimConfig()
    rng = np.random.default_rng(SEED)
    found: dict[str, list] = {}
    for i in range(MAX_TRIES):
        sc = make_scenario(world, rng, cfg, i)
        kinds = {
            world.edge(u, v).kind for u, v in zip(sc.route, sc.route[1:], strict=False)
        }
        name = (
            "pj_worst_lift"
            if m.EdgeKind.LIFT in kinds
            else "pj_worst_stairs"
            if m.EdgeKind.STAIRS in kinds
            else None
        )
        if name and name not in found:
            found[name] = simulate(world, sc, cfg, seed=SEED * 1000 + i)
        if len(found) == 2:
            return found
    raise RuntimeError("no stairs and lift sessions found")


def default_dir() -> Path:
    return fixtures_dir() / "eventlogs"


def render() -> dict[str, str]:
    return {
        f"{name}.jsonl": "".join(ev.dump_event(e) + "\n" for e in events)
        for name, events in sessions().items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=default_dir())
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in render().items():
        (args.out / name).write_text(text, encoding="utf-8")
        print(args.out / name)


if __name__ == "__main__":
    main()
