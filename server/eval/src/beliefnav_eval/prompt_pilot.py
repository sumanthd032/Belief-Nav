"""Prompt pilot analysis (S11.8, docs/18 §7).

Each pilot trial is one live guidance session the phone saved with "Save
guidance event logs" on: ``pilot-<model>-<time>-events.jsonl`` (the engine
input), ``-trace.jsonl`` (its beliefs and decisions) and ``-summary.json``. The
trial sheet names the spot and condition of each session, and the spot list
gives each spot's floor. Per trial this reports the time to the first
commitment on the spot's floor, wrong-floor commitments, the prompts shown and
what became of them, the metres walked before the commitment and the phone's
prompt latency; the summary groups trials by condition. A pilot of three to
four people is descriptive: its numbers size the main comparison (docs/09
§3.4), they test nothing.

Run from ``server/``:
    uv run python -m beliefnav_eval.prompt_pilot --sheet trials.csv \\
        --spots spots.json --logs DIR --out DIR [--exp-id E-11-nn]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

from beliefnav_core.config import Config

# The condition letters of docs/18 §4 and the decision layer's prompt_policy.
CONDITIONS = {"P": "NONE", "R": "RANDOM", "I": "INFO_GAIN"}
FLOOR_QUESTION = "floor_question"
NS_PER_S = 1e9


class PromptPilotConfig(Config):
    """Settings of the pilot analysis (docs/18 §7)."""

    # A trial counts as a success when the first commitment on the spot's floor
    # comes within this long of the session start; later ones are censored.
    trial_limit_s: float = 60.0


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def files_of(logs: Path, log: str) -> tuple[Path, Path, Path]:
    """The events, trace and summary files of session ``log``.

    ``log`` is the session's stem or the name of any of its files.
    """
    stem = log
    for suffix in ("-events.jsonl", "-trace.jsonl", "-summary.json"):
        stem = stem.removesuffix(suffix)
    return (
        logs / f"{stem}-events.jsonl",
        logs / f"{stem}-trace.jsonl",
        logs / f"{stem}-summary.json",
    )


def trial_metrics(
    events: list[dict],
    trace: list[dict],
    summary: dict | None,
    floor: int,
    cfg: PromptPilotConfig,
) -> dict:
    """The metrics of one trial on a spot of floor [floor] (docs/18 §7)."""
    start = next(e for e in trace if e["type"] == "session_start")
    t0 = start["t_ns"]
    limit = t0 + cfg.trial_limit_s * NS_PER_S
    policy = (start.get("configs") or {}).get("decision", {}).get("prompt_policy")
    decisions = [e for e in trace if e["type"] == "decision" and e["t_ns"] <= limit]
    correct = next(
        (d for d in decisions if d.get("committed_floor") == floor),
        None,
    )
    wrong = [d for d in decisions if d.get("committed_floor") not in (None, floor)]
    end = correct["t_ns"] if correct else limit

    prompts = [d["t_ns"] for d in decisions if d["action"] == "DISAMBIGUATE"]
    actions = [
        e
        for e in events
        if e["type"] == "user_action"
        and (
            e["action"] == "PROMPT_ALIGNED"
            or (e["action"] == "PROMPT_DISMISSED" and e.get("value") != FLOOR_QUESTION)
        )
    ]
    aligned = dismissed = 0
    align_s: list[float] = []
    for i, p in enumerate(prompts):
        nxt = prompts[i + 1] if i + 1 < len(prompts) else math.inf
        a = next((e for e in actions if p <= e["t_ns"] < nxt), None)
        if a is None:
            continue
        if a["action"] == "PROMPT_ALIGNED":
            aligned += 1
            align_s.append((a["t_ns"] - p) / NS_PER_S)
        else:
            dismissed += 1

    walked = 0.0
    last = None
    for e in events:
        if e["type"] != "ar_pose" or e.get("tracking") != "TRACKING":
            continue
        if not t0 <= e["t_ns"] <= end:
            continue
        m = e["T_A_Cgl"]
        p = (m[3], m[11])
        if last is not None:
            walked += math.hypot(p[0] - last[0], p[1] - last[1])
        last = p

    latency = (summary or {}).get("prompt_latency_ms") or []
    return {
        "policy": policy,
        "ttc_s": (correct["t_ns"] - t0) / NS_PER_S if correct else None,
        "wrong_commit_ticks": len(wrong),
        "first_wrong_s": (wrong[0]["t_ns"] - t0) / NS_PER_S if wrong else None,
        "prompts": len(prompts),
        "aligned": aligned,
        "dismissed": dismissed,
        "timed_out": len(prompts) - aligned - dismissed,
        "align_s_median": statistics.median(align_s) if align_s else None,
        "walked_m": round(walked, 2),
        "prompt_latency_ms_max": max(latency) if latency else None,
        "prompt_latency_ms_median": statistics.median(latency) if latency else None,
    }


def summarize(rows: list[dict], cfg: PromptPilotConfig) -> dict:
    """Per condition: successes, time to the correct floor, prompts, compliance.

    The censored median counts a trial without success as the trial limit.
    """
    out: dict = {}
    for letter in CONDITIONS:
        rs = [r for r in rows if r["condition"] == letter]
        if not rs:
            continue
        ttc = [r["ttc_s"] for r in rs if r["ttc_s"] is not None]
        prompts = sum(r["prompts"] for r in rs)
        latency = [
            r["prompt_latency_ms_max"]
            for r in rs
            if r["prompt_latency_ms_max"] is not None
        ]
        out[letter] = {
            "trials": len(rs),
            "successes": len(ttc),
            "ttc_s_median_successes": statistics.median(ttc) if ttc else None,
            "ttc_s_median_censored": statistics.median(
                [
                    r["ttc_s"] if r["ttc_s"] is not None else cfg.trial_limit_s
                    for r in rs
                ]
            ),
            "prompts_per_trial": prompts / len(rs),
            "aligned_share": sum(r["aligned"] for r in rs) / prompts
            if prompts
            else None,
            "dismissed_share": sum(r["dismissed"] for r in rs) / prompts
            if prompts
            else None,
            "trials_with_wrong_commit": sum(1 for r in rs if r["wrong_commit_ticks"]),
            "walked_m_median": statistics.median(r["walked_m"] for r in rs),
            "prompt_latency_ms_max": max(latency) if latency else None,
            "condition_mismatches": sum(1 for r in rs if r["condition_mismatch"]),
        }
    return out


def run(
    sheet: Path,
    spots: Path,
    logs: Path,
    out: Path,
    cfg: PromptPilotConfig,
    exp_id: str | None = None,
) -> dict:
    floors = {s["id"]: s["floor"] for s in json.loads(spots.read_text())}
    rows = []
    with sheet.open(newline="") as f:
        for t in csv.DictReader(f):
            ev_path, tr_path, su_path = files_of(logs, t["log"].strip())
            summary = json.loads(su_path.read_text()) if su_path.exists() else None
            m = trial_metrics(
                read_jsonl(ev_path),
                read_jsonl(tr_path),
                summary,
                floors[t["spot"].strip()],
                cfg,
            )
            letter = t["condition"].strip().upper()
            rows.append(
                {
                    "trial": t["trial"].strip(),
                    "participant": t["participant"].strip(),
                    "spot": t["spot"].strip(),
                    "condition": letter,
                    # The phone's logged policy must match the sheet (docs/18 §6).
                    "condition_mismatch": m["policy"] != CONDITIONS.get(letter),
                    **m,
                }
            )
    out.mkdir(parents=True, exist_ok=True)
    with (out / "trials.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    doc = {"config": cfg.model_dump(), "summary": summarize(rows, cfg)}
    (out / "metrics.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(
            run_manifest(
                exp_id,
                {"prompt_pilot": cfg},
                extra={"sheet": str(sheet), "spots": str(spots), "logs": str(logs)},
            ),
            out,
        )
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--sheet", type=Path, required=True, help="trial sheet CSV (docs/18 §6)"
    )
    ap.add_argument(
        "--spots", type=Path, required=True, help="spot list JSON (docs/18 §3)"
    )
    ap.add_argument(
        "--logs", type=Path, required=True, help="folder of the pulled guidance logs"
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exp-id", default=None, help="writes run.json (E-<step>-<nn>)")
    a = ap.parse_args(argv)
    doc = run(a.sheet, a.spots, a.logs, a.out, PromptPilotConfig(), a.exp_id)
    print(json.dumps(doc["summary"], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
