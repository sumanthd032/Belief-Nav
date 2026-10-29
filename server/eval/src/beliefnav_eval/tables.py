"""Every offline table of docs/09 from one command (S13.4, P8.3).

Each table has a producer (it runs the experiment from the logs, replays and
recordings on the server and writes its JSON) and a renderer (Markdown).
``--reuse`` renders from the JSON already written; ``--only`` picks tables.
The tables land in ``OUT/tables.md``, each producer's output in its folder.

Run from ``server/`` (GPU for rq1, the vLLM service for rq4):
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \\
        python -m beliefnav_eval.tables --out $BELIEFNAV_DATA/experiments/tables
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def pct(x, nd: int = 1) -> str:
    return "n/a" if x is None else f"{100 * x:.{nd}f}%"


def num(x, nd: int = 0) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def table(head: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


# Producers -----------------------------------------------------------------


def produce_rq1(d: Path) -> None:
    from beliefnav_eval.rq1 import Rq1Config, run

    run(d, Rq1Config(), "E-13-01")


def replay_logs() -> list[Path]:
    e = data_root() / "experiments"
    logs = sorted((e / "s11_1_walks_replay").glob("*.events.jsonl"))
    logs += sorted((e / "s11_1_t7_t8_replay").glob("*.events.jsonl"))
    live = e / "s11_1_live_replay"
    logs += [
        p
        for p in sorted(live.glob("live-*.events.jsonl"))
        if not p.name.startswith("live-SM-A566E-20261024-051841")  # no answers
    ]
    return logs


def produce_rq2(d: Path) -> None:
    from beliefnav_eval.rq2 import Rq2Config, run
    from beliefnav_eval.s13_5 import S135Config, visit_guides

    s135 = S135Config()
    bundle = data_root() / s135.bundle
    run(
        bundle,
        replay_logs(),
        d,
        Rq2Config(),
        "E-13-02",
        visit_guides(s135),
        data_root() / s135.visit_bundle,
    )


def produce_rq3(d: Path) -> None:
    from beliefnav_eval.rq3 import run

    run(d, "E-13-03")


def produce_rq4(d: Path) -> None:
    from beliefnav_eval.rq4 import Rq4Config, run

    run(d, Rq4Config(), "E-13-04")


def produce_s13_5(d: Path) -> None:
    from beliefnav_eval.s13_5 import S135Config, run

    run(d, replay_logs(), S135Config(), "E-13-05")


def produce_s13_6(d: Path) -> None:
    from beliefnav_eval.s13_6 import S136Config, run

    # The load test runs against the live API: only on request
    # (python -m beliefnav_eval.s13_6 --load), its result is kept.
    old = (
        json.loads((d / "s13_6.json").read_text())
        if (d / "s13_6.json").exists()
        else {}
    )
    doc = run(d, S136Config(), load=False, exp_id="E-13-06")
    if "gpu_load" in old and "gpu_load" not in doc:
        doc["gpu_load"] = old["gpu_load"]
        (d / "s13_6.json").write_text(json.dumps(doc, indent=1) + "\n")


# Renderers -----------------------------------------------------------------


def render_rq1(d: Path) -> str:
    doc = json.loads((d / "rq1.json").read_text())
    rows = []
    for name, m in doc["systems"].items():
        oracle = name == "Ours-MH"
        rows.append(
            [
                name,
                f"{m['retrieval']} + {m['local']}",
                pct(m["recall_0.25m_2deg"]),
                pct(m["recall_0.5m_5deg"]),
                pct(m["recall_1.0m_10deg"]),
                pct(m["oracle_recall_1m"]) if oracle else "",
                pct(m["wrong_floor_rate"]),
                pct(m["wrong_place_rate"]),
                pct(m["answered"]),
                num(m["latency_ms"]["p50"]),
            ]
        )
    return "\n".join(
        [
            "## RQ1: localization accuracy (docs/09 §3.2)",
            "",
            f"{doc['queries']} held-out floor 5 queries (E-09-01 reference truth), "
            "one per 2 m, 640 px; every system on a map built the same way (its local "
            "features triangulated at the published poses). Recall needs the right "
            "floor too; Ours-MH adds the oracle over its hypotheses within 1 m and "
            "10 deg.",
            "",
            table(
                [
                    "system",
                    "retrieval + local",
                    "0.25 m, 2 deg",
                    "0.5 m, 5 deg",
                    "1 m, 10 deg",
                    "oracle top-k",
                    "wrong floor",
                    "wrong place",
                    "answered",
                    "p50 ms",
                ],
                rows,
            ),
        ]
    )


def render_rq2(d: Path) -> str:
    doc = json.loads((d / "rq2.json").read_text())
    rows = []
    for name, r in doc["rows"].items():
        ci = r["misleading_ci_sessions"]
        if r.get("cue_logged") is False:
            note = "cue not in the recordings"
        elif r["same_as_full"]:
            note = "no change on these recordings"
        else:
            note = ""
        rows.append(
            [
                name,
                pct(r["availability"]),
                pct(r["misleading"], 2),
                pct(r["misleading_session_mean"], 2)
                + (f" ({pct(ci[0], 1)} to {pct(ci[1], 1)})" if ci else ""),
                pct(r["wrong_floor"], 2),
                r["wrong_floor_episodes"],
                num(r["ttc_s_median"], 1),
                note,
            ]
        )
    return "\n".join(
        [
            "## RQ2: belief ablations on field data (docs/09 §3.3)",
            "",
            f"{len(doc['logs'])} campus recordings replayed through the phone's engine "
            "(held-out walks, T7 and T8 with server answers; live reports), FULL's "
            "query schedule for every row; at the deployed commit threshold. "
            "Intervals: 95% bootstrap over sessions. Curves in rq2.json.",
            "",
            table(
                [
                    "belief",
                    "availability",
                    "misleading (ticks)",
                    "per-session mean (95% CI)",
                    "wrong floor",
                    "wrong-floor episodes",
                    "median TTC s",
                    "note",
                ],
                rows,
            ),
        ]
    )


def render_rq3(d: Path) -> str:
    doc = json.loads((d / "rq3.json").read_text())
    rows = [
        [
            r["wifi"],
            r["policy"],
            f"{num(r['median_ttc_s'], 1)} "
            f"({num(r['ci'][0], 1)} to {num(r['ci'][1], 1)})",
            pct(r["success_within_s"]),
            num(r["mean_prompts"], 1),
            pct(r["misleading"], 2),
            pct(r["availability"]),
        ]
        for r in doc["rows"].values()
    ]
    return "\n".join(
        [
            "## RQ3: camera prompts in simulation (docs/09 §3.4)",
            "",
            f"{doc['scenarios']} worst-case simulated scenarios, closed loop with "
            f"today's engine at tau {doc['tau']}; the user follows the IG prompt, "
            "turns at random when prompted, or ignores prompts. The field "
            "comparison is the prompt pilot of the final visit (docs/18).",
            "",
            table(
                [
                    "Wi-Fi",
                    "condition",
                    "median TTC s (95% CI)",
                    f"correct within {doc['success_window_s']:.0f} s",
                    "prompts",
                    "misleading",
                    "availability",
                ],
                rows,
            ),
        ]
    )


def render_rq4(d: Path) -> str:
    doc = json.loads((d / "rq4.json").read_text())
    b = doc["baselines"]
    rows = [
        [
            name,
            pct(r["coverage"]),
            num(r["mean_set"], 1),
            pct(r["singleton_rate"]),
            pct(r.get("clarification_rate")) if "clarification_rate" in r else "",
        ]
        for name, r in b.items()
    ]
    rk = doc["ranking"]
    p = doc["policies"]
    prow = [
        [
            name,
            num(r["mean_walk_m"]),
            num(r["median_walk_m"]),
            pct(r["p_fallback"]),
            num(r["mean_visits"], 2),
        ]
        for name, r in p.items()
    ]
    alpha = doc["config"]["alpha"]
    return "\n".join(
        [
            "## RQ4: need understanding and search on the PJ map (docs/09 §5)",
            "",
            f"{doc['needs']} checked development needs (E-12-04; model-drafted, "
            f"checked automatically, D-0211); alpha {alpha}; satisfiable needs only "
            "for coverage. A top-1 baseline is a set of one.",
            "",
            table(["method", "coverage", "mean set", "singletons", "clarified"], rows),
            "",
            f"Ranking of the calibrated score: AUROC {rk['auroc']:.3f}, top-1 "
            f"{pct(rk['top1'])}, MRR {rk['mrr']:.3f}, ECE of p_c {rk['ece_p_c']:.3f} "
            f"({rk['pairs']} pairs).",
            "",
            "Search policies over our set from the need's true start, perfect check "
            "at each place; a failure walks to the help desk and adds the fallback "
            "penalty.",
            "",
            table(
                [
                    "policy",
                    "mean walk m",
                    "median walk m",
                    "help desk",
                    "places visited",
                ],
                prow,
            ),
            "",
            "Clarification policy (D-0059), on needs whose set exceeds K_max: the "
            "realized walk plus the question's effort (clarify_cost_m).",
            "",
            table(
                ["policy", "needs", "mean cost m", "help desk", "asked"],
                [
                    [
                        name,
                        r["n"],
                        num(r["mean_cost_m"]),
                        pct(r["p_fallback"]),
                        pct(r["asked"]),
                    ]
                    for name, r in doc.get("clarification", {}).items()
                ],
            ),
        ]
    )


def render_s13_5(d: Path) -> str:
    doc = json.loads((d / "s13_5.json").read_text())

    def ci(c):
        return f"{pct(c[0], 2)} to {pct(c[1], 2)}"

    rows = [
        [
            name,
            r["committed_ticks"],
            pct(r["availability"]),
            f"{pct(r['wrong_floor_tick_rate'], 2)} ({ci(r['wrong_floor_tick_ci'])})",
            f"{pct(r['wrong_place_tick_rate'], 2)} ({ci(r['wrong_place_tick_ci'])})",
            r["misleading_ticks"],
            r["hazardous_ticks"],
        ]
        for name, r in doc["integrity"].items()
    ]
    trows = [
        [
            k,
            r["role"],
            r["n"],
            pct(r["accuracy"]),
            num(r["mean_p"], 2),
            num(r["ece"], 3),
        ]
        for k, r in doc["transfer_p_correct"].items()
    ]
    return "\n".join(
        [
            "## Integrity with and without the multi-cue belief (docs/09 §3.6)",
            "",
            "The RQ2 recordings through the engine; per committed tick, Wilson 95% "
            "intervals. Single visual: one hypothesis, every non-visual cue off. "
            "Misleading: error above the engine's protection level; hazardous: "
            "wrong by more than 2 m while the protection level is within it. Place "
            "errors include the ARCore window-fit reference's own noise (E-11-05).",
            "",
            table(
                [
                    "belief",
                    "committed ticks",
                    "availability",
                    "wrong floor (95% CI)",
                    "wrong place (95% CI)",
                    "misleading",
                    "hazardous",
                ],
                rows,
            ),
            "",
            "## Calibration transfer of p_correct, floor 5 to floor 6 (docs/09 §3.8)",
            "",
            "p_correct was fitted on floor 5 only. Map truth has no floor 6 frames, "
            "so the held-out floor is judged by the ARCore window fit alone, a weak "
            "reference with few right-floor answers to fit on floor 6.",
            "",
            table(["answers", "role", "n", "correct", "mean p", "ECE"], trows),
        ]
    )


def render_s13_6(d: Path) -> str:
    doc = json.loads((d / "s13_6.json").read_text())
    lat = [
        [k, num(v["p50"]), num(v["p95"]), v["n"]] for k, v in doc["latency_ms"].items()
    ]
    bw = doc["bandwidth"]
    bt = doc["battery"]
    parts = [
        "## System costs (docs/09 §7)",
        "",
        "Latency per answered query from the phone's live reports on the campus "
        "Wi-Fi (network: round trip less the server's total). They ran before "
        "the GPU clocks were locked (D-0180), which since saves about 23 ms of "
        "server time on a routine query (E-10-05).",
        "",
        table(["stage", "p50 ms", "p95 ms", "queries"], lat),
        "",
        f"Bandwidth during the live tests ({num(bw['minutes'], 1)} min, "
        f"{num(bw['queries_per_min'], 1)} queries a minute, the 1.5 s period of an "
        "uncommitted phone): "
        f"{num(bw['up_kb_per_min'])} kB a minute up ({num(bw['query_kb_p50'], 1)} kB "
        f"a query), {num(bw['down_kb_per_min'])} kB down. Committed guidance queries "
        "every 8 s or 6 m, about a fifth of that.",
        "",
        f"Battery and heat (T1, {bt['source']}): {num(bt['drop_pct'])}% in "
        f"{num(bt['minutes'], 1)} min of guidance, "
        f"{num(bt['drop_pct_per_30_min'], 1)}% per 30 min; thermal status at most "
        f"{bt['thermal_status_max']}.",
    ]
    if "gpu_load" in doc:
        rows = [
            [
                n,
                num(v["answers_per_s"], 1),
                num(v["latency_p50_ms"]),
                num(v["latency_p95_ms"]),
                num(v["gpu_memory_max_mb"] / 1024, 1),
            ]
            for n, v in doc["gpu_load"].items()
        ]
        parts += [
            "",
            "GPU load: held-out query frames sent to the live /v1/localize by "
            "simulated clients, each sending as fast as answers return (the "
            "resident language model shares the GPU).",
            "",
            table(
                ["clients", "answers per s", "p50 ms", "p95 ms", "GPU memory GB"], rows
            ),
        ]
    return "\n".join(parts)


def produce_failures(d: Path) -> None:
    """The coded episodes are a judgement from images (made automatically
    here), not a computation; the codes file is the input."""
    src = data_root() / "experiments/s13_failures/codes.json"
    d.mkdir(parents=True, exist_ok=True)
    (d / "codes.json").write_text(src.read_text())


def render_failures(d: Path) -> str:
    from collections import Counter

    doc = json.loads((d / "codes.json").read_text())
    eps = doc["episodes"]
    kinds = sorted({e["kind"] for e in eps})
    prim = Counter(e["primary"] for e in eps)
    contrib = Counter(c for e in eps for c in e["contributing"])
    rows = []
    for cause, n in prim.most_common():
        by = Counter(e["kind"] for e in eps if e["primary"] == cause)
        rows.append([cause, n, contrib.get(cause, 0), *[by.get(k, 0) for k in kinds]])
    for cause, n in contrib.items():
        if cause not in prim:
            rows.append([cause, 0, n, *[0 for _ in kinds]])
    return "\n".join(
        [
            "## Failure taxonomy (docs/09 §7)",
            "",
            f"{len(eps)} localization failures: {doc['source']}.",
            "",
            table(["cause", "primary", "also present", *kinds], rows),
        ]
    )


@dataclass(frozen=True)
class Table:
    name: str
    produce: Callable[[Path], None]
    render: Callable[[Path], str]


TABLES = (
    Table("rq1", produce_rq1, render_rq1),
    Table("rq2", produce_rq2, render_rq2),
    Table("rq3", produce_rq3, render_rq3),
    Table("rq4", produce_rq4, render_rq4),
    Table("s13_5", produce_s13_5, render_s13_5),
    Table("s13_6", produce_s13_6, render_s13_6),
    Table("failures", produce_failures, render_failures),
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", default=None, help="comma-separated table names")
    ap.add_argument("--reuse", action="store_true", help="render saved results")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    parts = ["# BeliefNav offline tables (S13.4)", ""]
    for t in TABLES:
        d = a.out / t.name
        if not a.reuse and (only is None or t.name in only):
            t.produce(d)
        # --only recomputes the tables it names; tables.md keeps every table
        # with saved results.
        if d.exists():
            parts += [t.render(d), ""]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "tables.md").write_text("\n".join(parts))
    print(a.out / "tables.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
