import csv
import json

from beliefnav_eval.prompt_pilot import PromptPilotConfig, run, trial_metrics

S = 1_000_000_000
T0 = 1_000 * S


def pose(t_s: float, x: float, z: float) -> dict:
    m = [1.0, 0.0, 0.0, x, 0.0, 1.0, 0.0, 1.4, 0.0, 0.0, 1.0, z, 0.0, 0.0, 0.0, 1.0]
    return {
        "type": "ar_pose",
        "t_ns": T0 + int(t_s * S),
        "T_A_Cgl": m,
        "tracking": "TRACKING",
    }


def decision(t_s: float, action: str, state: str, floor: int | None = None) -> dict:
    d = {
        "type": "decision",
        "t_ns": T0 + int(t_s * S),
        "action": action,
        "state": state,
    }
    if floor is not None:
        d["committed_floor"] = floor
    return d


def start(policy: str) -> dict:
    return {
        "type": "session_start",
        "t_ns": T0,
        "configs": {"decision": {"prompt_policy": policy}},
    }


def user(t_s: float, action: str, value: str | None = None) -> dict:
    e = {"type": "user_action", "t_ns": T0 + int(t_s * S), "action": action}
    if value is not None:
        e["value"] = value
    return e


def test_a_followed_prompt_then_the_right_floor():
    trace = [
        start("INFO_GAIN"),
        decision(1.0, "DISAMBIGUATE", "PROMPTING"),
        decision(1.5, "INITIALIZE", "AMBIGUOUS"),
        decision(5.0, "GUIDE", "COMMITTED", 5),
    ]
    events = [
        pose(0.0, 0.0, 0.0),
        pose(2.0, 3.0, 4.0),
        user(3.0, "PROMPT_ALIGNED"),
        # After the commitment: not counted as walked.
        pose(6.0, 6.0, 8.0),
    ]
    m = trial_metrics(
        events, trace, {"prompt_latency_ms": [42.0, 18.0]}, 5, PromptPilotConfig()
    )
    assert m["policy"] == "INFO_GAIN"
    assert m["ttc_s"] == 5.0
    assert (m["prompts"], m["aligned"], m["dismissed"], m["timed_out"]) == (1, 1, 0, 0)
    assert m["align_s_median"] == 2.0
    assert m["walked_m"] == 5.0
    assert m["wrong_commit_ticks"] == 0
    assert m["prompt_latency_ms_max"] == 42.0


def test_a_wrong_commitment_a_skip_and_a_timeout():
    trace = [
        start("RANDOM"),
        decision(1.0, "DISAMBIGUATE", "PROMPTING"),
        decision(3.0, "GUIDE", "COMMITTED", 6),
        decision(20.0, "DISAMBIGUATE", "PROMPTING"),
        decision(70.0, "GUIDE", "COMMITTED", 5),
    ]
    events = [
        user(2.0, "PROMPT_DISMISSED"),
        # The floor question's "Not sure" is not a prompt skip.
        user(21.0, "PROMPT_DISMISSED", "floor_question"),
    ]
    m = trial_metrics(events, trace, None, 5, PromptPilotConfig())
    assert m["ttc_s"] is None
    assert m["wrong_commit_ticks"] == 1
    assert m["first_wrong_s"] == 3.0
    assert (m["prompts"], m["aligned"], m["dismissed"], m["timed_out"]) == (2, 0, 1, 1)
    assert m["prompt_latency_ms_max"] is None


def test_run_joins_the_sheet_spots_and_logs_and_flags_a_wrong_condition(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()

    def save(stem: str, policy: str, commit_s: float):
        trace = [start(policy), decision(commit_s, "GUIDE", "COMMITTED", 4)]
        (logs / f"{stem}-trace.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in trace)
        )
        (logs / f"{stem}-events.jsonl").write_text(
            json.dumps(pose(0.0, 0.0, 0.0)) + "\n"
        )

    save("pilot-a", "NONE", 12.0)
    save("pilot-b", "INFO_GAIN", 4.0)
    save("pilot-c", "INFO_GAIN", 8.0)
    spots = tmp_path / "spots.json"
    spots.write_text(json.dumps([{"id": "S1", "node": "F4-C-15", "floor": 4}]))
    sheet = tmp_path / "trials.csv"
    with sheet.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["trial", "participant", "spot", "condition", "log", "notes"])
        w.writerow(["1", "P-7K2Q", "S1", "P", "pilot-a-events.jsonl", ""])
        w.writerow(["2", "P-7K2Q", "S1", "I", "pilot-b", ""])
        w.writerow(["3", "P-3MXR", "S1", "R", "pilot-c", "set I by mistake"])
    doc = run(sheet, spots, logs, tmp_path / "out", PromptPilotConfig())
    s = doc["summary"]
    assert s["P"]["ttc_s_median_successes"] == 12.0
    assert s["I"]["ttc_s_median_successes"] == 4.0
    assert s["R"]["condition_mismatches"] == 1
    assert s["I"]["condition_mismatches"] == 0
    rows = list(csv.DictReader((tmp_path / "out" / "trials.csv").open()))
    assert [r["condition_mismatch"] for r in rows] == ["False", "False", "True"]
