"""Analysis of the formative study (docs/15, S6.6).

Reads the Google Forms exports (``survey_A.csv``, ``survey_B.csv``,
``survey_C.csv``; question titles start with their ID, see
``study/formative/survey_form.md``) and, if present, ``observations.csv`` and
``staff_needs.csv`` from the same folder. Writes ``report.md``,
``metrics.json``, the need phrasings for NeedQA (``phrasings.jsonl``) and the
coding sheets for the need-category codebook.

Run from ``server/``:
    uv run python -m beliefnav_eval.formative analyze --data DIR --out DIR
    uv run python -m beliefnav_eval.formative kappa CODER1.csv CODER2.csv

The data folder holds personal answers: keep it under
``$BELIEFNAV_DATA/study/formative/`` (never in the repository).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from scipy import stats

from beliefnav_core.calibration.intervals import wilson_interval
from beliefnav_core.config import FormativeConfig

CONSENT_YES = "I am 18 or older and I agree to take part"
CATEGORIES = ("basic", "academic_admin", "medical_safety", "comfort", "named_place")

# Single-choice questions reported as proportions, and the ordinal ones
# reported with medians.
SINGLE = ("Q1", "Q2", "Q4", "Q5", "Q6", "Q7", "Q10", "Q13", "Q14", "Q20", "Q21", "Q22")
MULTI = ("Q8", "Q9", "Q23")
LIKERT = ("Q3", "Q17", "Q18", "Q19")
ORDINAL = {
    "Q7": ("Never", "Once", "A few times", "Often"),
    "Q10": (
        "Less than 2 min",
        "2 to 5 min",
        "5 to 10 min",
        "10 to 20 min",
        "More than 20 min",
    ),
}

_ID = re.compile(r"^\s*((?:Q\d+[a-z]?)|(?:S\d+[ab])|G)\.\s")
_GRID_ROW = re.compile(r"\[(.+)\]\s*$")


def column_key(header: str) -> str | None:
    """``Q7. Have you ...`` to ``Q7``; a grid row ``Q16. ... [Distance]`` to
    ``Q16[Distance]``; anything else (the timestamp) to None."""
    m = _ID.match(header)
    if not m:
        return None
    row = _GRID_ROW.search(header)
    return f"{m.group(1)}[{row.group(1)}]" if row else m.group(1)


def read_survey(data: Path) -> list[dict[str, str]]:
    """Consenting responses of all form versions, with keys by question ID
    and the form version under ``version``."""
    rows = []
    for path in sorted(data.glob("survey_*.csv")):
        version = path.stem.split("_", 1)[1]
        with path.open(newline="", encoding="utf-8-sig") as f:
            for i, raw in enumerate(csv.DictReader(f)):
                row = {"version": version, "respondent": f"{version}{i + 1:03d}"}
                for h, v in raw.items():
                    k = column_key(h or "")
                    if k:
                        row[k] = (v or "").strip()
                if row.get("Q0") == CONSENT_YES:
                    rows.append(row)
    return rows


def split_multi(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()] if value else []


def proportion(k: int, n: int, conf: float) -> dict:
    lo, hi = wilson_interval(k, n, conf) if n else (float("nan"), float("nan"))
    return {"k": k, "n": n, "p": k / n if n else None, "ci": [lo, hi]}


def single_choice(rows: list[dict], q: str, conf: float) -> dict:
    answers = [r[q] for r in rows if r.get(q)]
    return {
        a: proportion(c, len(answers), conf) for a, c in Counter(answers).most_common()
    }


def multi_choice(rows: list[dict], q: str, conf: float) -> dict:
    answered = [split_multi(r[q]) for r in rows if r.get(q)]
    counts = Counter(x for a in answered for x in a)
    return {a: proportion(c, len(answered), conf) for a, c in counts.most_common()}


def likert(values: list[str]) -> dict:
    v = np.array([int(x) for x in values if x.strip().isdigit()])
    if not len(v):
        return {"n": 0}
    return {
        "n": len(v),
        "median": float(np.median(v)),
        "counts": {
            str(i): int((v == i).sum()) for i in range(int(v.min()), int(v.max()) + 1)
        },
    }


def ordinal_median(rows: list[dict], q: str) -> str | None:
    order = ORDINAL[q]
    ranks = sorted(order.index(r[q]) for r in rows if r.get(q) in order)
    return order[ranks[(len(ranks) - 1) // 2]] if ranks else None


def compare(rows: list[dict], cfg: FormativeConfig) -> dict:
    """Newcomers against experienced respondents: chi-squared for Q7,
    Mann-Whitney for the Likert items (docs/15, Analysis plan)."""
    new = [r for r in rows if r.get("Q2") in cfg.newcomer_q2]
    old = [r for r in rows if r.get("Q2") and r.get("Q2") not in cfg.newcomer_q2]
    out: dict = {"newcomers": len(new), "experienced": len(old)}
    levels = ORDINAL["Q7"]
    table = np.array(
        [[sum(r.get("Q7") == a for r in g) for a in levels] for g in (new, old)]
    )
    table = table[:, table.sum(0) > 0]
    if table.shape[1] > 1 and (table.sum(1) > 0).all():
        chi2, p, dof, _ = stats.chi2_contingency(table)
        out["Q7_chi2"] = {"chi2": float(chi2), "dof": int(dof), "p": float(p)}
    for q in LIKERT:
        a = [int(r[q]) for r in new if r.get(q, "").isdigit()]
        b = [int(r[q]) for r in old if r.get(q, "").isdigit()]
        if a and b:
            u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
            out[f"{q}_mannwhitney"] = {"U": float(u), "p": float(p)}
    return out


def phrasings(rows: list[dict], data: Path) -> list[dict]:
    """Need phrasings for NeedQA: Q12 and the scenario answers (with the
    respondent's candidate place), plus the staff interview lists."""
    out = []
    for r in rows:
        for q in ("Q12a", "Q12b", "Q12c"):
            if r.get(q):
                out.append(
                    {"source": "Q12", "respondent": r["respondent"], "text": r[q]}
                )
        for k, v in r.items():
            m = re.fullmatch(r"S(\d+)a", k)
            if m and v:
                out.append(
                    {
                        "source": f"S{m.group(1)}",
                        "respondent": r["respondent"],
                        "text": v,
                        "place": r.get(f"S{m.group(1)}b", ""),
                    }
                )
    staff = data / "staff_needs.csv"
    if staff.exists():
        with staff.open(newline="", encoding="utf-8-sig") as f:
            for s in csv.DictReader(f):
                if s.get("need", "").strip():
                    out.append(
                        {
                            "source": "staff",
                            "respondent": s.get("interview", ""),
                            "text": s["need"].strip(),
                            "place": s.get("place", "").strip(),
                            "rank": s.get("rank", ""),
                        }
                    )
    for i, p in enumerate(out):
        p["id"] = f"N{i + 1:04d}"
    return out


def observations(data: Path, conf: float) -> dict | None:
    path = data / "observations.csv"
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    per_task = {}
    for t in sorted({r["task"] for r in rows}):
        rs = [r for r in rows if r["task"] == t]
        ok = [r for r in rs if r["success"].strip().upper() == "Y"]
        per_task[t] = {
            "success": proportion(len(ok), len(rs), conf),
            "time_s_median": float(np.median([float(r["time_s"]) for r in ok]))
            if ok
            else None,
            "wrong_turns_median": float(np.median([int(r["wrong_turns"]) for r in rs])),
            "wrong_floor_entries": int(sum(int(r["wrong_floor_entries"]) for r in rs)),
        }
    probe = {}
    for r in rows:
        if r.get("probe_answer", "").strip():
            probe[r["participant"]] = r
    right = [
        p
        for p in probe.values()
        if p["probe_answer"].strip() == p["probe_true_floor"].strip()
    ]
    return {
        "participants": len({r["participant"] for r in rows}),
        "tasks": per_task,
        "probe_accuracy": proportion(len(right), len(probe), conf),
        "probe_sure_median": float(
            np.median([int(p["probe_sure"]) for p in probe.values()])
        )
        if probe
        else None,
    }


def cohen_kappa(a: dict[str, str], b: dict[str, str]) -> dict:
    ids = sorted(set(a) & set(b))
    if not ids:
        return {"n": 0, "kappa": None}
    labels = sorted({a[i] for i in ids} | {b[i] for i in ids})
    idx = {c: k for k, c in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)))
    for i in ids:
        m[idx[a[i]], idx[b[i]]] += 1
    n = m.sum()
    po = np.trace(m) / n
    pe = float((m.sum(0) * m.sum(1)).sum() / n**2)
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return {"n": int(n), "agreement": float(po), "kappa": float(kappa)}


def read_codes(path: Path) -> dict[str, str]:
    """Codes of one coder; categories must come from the codebook."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        codes = {
            r["id"]: r["category"].strip()
            for r in csv.DictReader(f)
            if r.get("category", "").strip()
        }
    bad = sorted(set(codes.values()) - set(CATEGORIES))
    if bad:
        raise ValueError(f"{path}: unknown categories {bad}; use {CATEGORIES}")
    return codes


def analyze(data: Path, out: Path, cfg: FormativeConfig) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    rows = read_survey(data)
    conf = cfg.confidence
    doc: dict = {"config": cfg.model_dump(), "respondents": len(rows)}
    doc["by_version"] = dict(Counter(r["version"] for r in rows))
    doc["single"] = {q: single_choice(rows, q, conf) for q in SINGLE}
    doc["multi"] = {q: multi_choice(rows, q, conf) for q in MULTI}
    doc["likert"] = {q: likert([r.get(q, "") for r in rows]) for q in LIKERT}
    grid = sorted({k for r in rows for k in r if k.startswith("Q16[")})
    doc["likert"].update({k: likert([r.get(k, "") for r in rows]) for k in grid})
    doc["compare"] = compare(rows, cfg)

    q7 = [r["Q7"] for r in rows if r.get("Q7")]
    q13 = [r["Q13"] for r in rows if r.get("Q13")]
    doc["key_numbers"] = {
        "wrong_floor_ever": proportion(sum(a != "Never" for a in q7), len(q7), conf),
        "time_lost_median": ordinal_median(rows, "Q10"),
        "thinks_in_needs": proportion(
            sum(a in ("What I need", "Both") for a in q13), len(q13), conf
        ),
        "disambiguation_preference": doc["single"]["Q20"],
        "uncertainty_disclosure": doc["single"]["Q21"],
        "privacy": doc["single"]["Q22"],
    }

    ph = phrasings(rows, data)
    doc["phrasings"] = {
        "total": len(ph),
        "by_source": dict(Counter(p["source"] for p in ph)),
        "target": cfg.min_phrasings,
        "target_met": len(ph) >= cfg.min_phrasings,
    }
    (out / "phrasings.jsonl").write_text(
        "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in ph), encoding="utf-8"
    )
    rng = np.random.default_rng(cfg.seed)
    double = (
        set(
            rng.choice(
                len(ph), round(cfg.double_code_fraction * len(ph)), replace=False
            ).tolist()
        )
        if ph
        else set()
    )
    for name, keep in (("coding_sheet.csv", None), ("coding_double.csv", double)):
        with (out / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "source", "text", "category"])
            for i, p in enumerate(ph):
                if keep is None or i in keep:
                    w.writerow([p["id"], p["source"], p["text"], ""])
    doc["observations"] = observations(data, conf)
    (out / "metrics.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out / "report.md").write_text(report_md(doc), encoding="utf-8")
    return doc


def _pct(p: dict) -> str:
    if p.get("p") is None:
        return "n/a"
    lo, hi = (100 * x for x in p["ci"])
    return f"{100 * p['p']:.0f}% ({p['k']} of {p['n']}; 95% CI {lo:.0f} to {hi:.0f}%)"


def report_md(doc: dict) -> str:
    k = doc["key_numbers"]
    lines = [
        "# Formative study: survey report",
        "",
        f"Respondents who consented: {doc['respondents']} "
        f"(by form: {doc['by_version']}).",
        "",
        "## Key numbers (docs/15)",
        "",
        f"- Ever on the wrong floor or corridor (Q7): {_pct(k['wrong_floor_ever'])}",
        f"- Median time lost the last time (Q10): {k['time_lost_median']}",
        f"- Thinks in needs or both (Q13): {_pct(k['thinks_in_needs'])}",
        f"- Need phrasings collected: {doc['phrasings']['total']} "
        f"(target {doc['phrasings']['target']}; {doc['phrasings']['by_source']})",
        "",
    ]
    for title, q in (
        ("Disambiguation preference (Q20)", "Q20"),
        ("Uncertainty disclosure (Q21)", "Q21"),
        ("Camera images (Q22)", "Q22"),
    ):
        lines += [f"## {title}", ""]
        lines += [f"- {a}: {_pct(p)}" for a, p in doc["single"][q].items()]
        lines.append("")
    lines += ["## What made it hard (Q8)", ""]
    lines += [f"- {a}: {_pct(p)}" for a, p in doc["multi"]["Q8"].items()]
    lines += [
        "",
        "## Newcomers against experienced",
        "",
        f"`{json.dumps(doc['compare'])}`",
        "",
    ]
    obs = doc.get("observations")
    if obs:
        lines += [
            "## Observed sessions",
            "",
            f"Participants: {obs['participants']}; floor-awareness probe right: "
            f"{_pct(obs['probe_accuracy'])}, "
            f"sureness median {obs['probe_sure_median']}.",
            "",
        ]
        for t, v in obs["tasks"].items():
            lines.append(
                f"- {t}: success {_pct(v['success'])}, "
                f"median time {v['time_s_median']} s, "
                f"wrong-floor entries {v['wrong_floor_entries']}"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--data", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    k = sub.add_parser("kappa")
    k.add_argument("coder1", type=Path)
    k.add_argument("coder2", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "analyze":
        doc = analyze(args.data, args.out, FormativeConfig())
        print(report_md(doc))
    else:
        print(json.dumps(cohen_kappa(read_codes(args.coder1), read_codes(args.coder2))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
