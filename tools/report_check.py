#!/usr/bin/env python3
"""Checks of the final report before it is submitted (S15.5, D-0218).

overlap: a plagiarism self-check. Every run of 8 consecutive words in the
report (up to the bibliography) is looked up in the text of each source
paper; shared runs are listed per paper, longest first. Paper titles in the
survey table and runs of numbers are expected; copied prose is not.

facts: every number in a sentence or table row that cites an experiment
(E-NN-NN) must appear in that experiment's row of EXPERIMENTS.md, and every
cited experiment and decision must exist. Flags need a look, not a fix:
targets, rounding and layout values show up too.

Usage:
    tools/report_check.py overlap REPORT_PDF PAPER_DIR [--out FILE.json]
    tools/report_check.py facts

PAPER_DIR is searched for PDFs (the research archive's research-papers).
Needs pdftotext (poppler).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GRAM = 8
NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w])")


def pdf_text(pdf: Path) -> str:
    out = subprocess.run(
        ["pdftotext", "-q", str(pdf), "-"],
        capture_output=True,
        text=True,
        errors="replace",
    )
    return out.stdout


def words(text: str) -> list[str]:
    text = re.sub(r"-\n(\w)", r"\1", text)
    return re.findall(r"[a-z0-9]+", text.lower())


def runs(idx: list[int]) -> list[tuple[int, int]]:
    out, start, prev = [], idx[0], idx[0]
    for k in idx[1:]:
        if k != prev + 1:
            out.append((start, prev))
            start = k
        prev = k
    out.append((start, prev))
    return out


def overlap(report_pdf: Path, paper_dir: Path, out: Path | None) -> None:
    raw = pdf_text(report_pdf)
    cut = raw.rfind("BIBLIOGRAPHY")
    rw = words(raw[:cut] if cut > 0 else raw)
    grams: dict[tuple[str, ...], list[int]] = {}
    for i in range(len(rw) - GRAM + 1):
        grams.setdefault(tuple(rw[i : i + GRAM]), []).append(i)
    covered: set[int] = set()
    found = []
    for pdf in sorted(paper_dir.rglob("*.pdf")):
        sw = words(pdf_text(pdf))
        sg = {tuple(sw[i : i + GRAM]) for i in range(len(sw) - GRAM + 1)}
        hit: set[int] = set()
        for g, starts in grams.items():
            if g in sg:
                for s in starts:
                    hit.update(range(s, s + GRAM))
        if not hit:
            continue
        covered |= hit
        spans = sorted(
            (
                {"words": b - a + 1, "text": " ".join(rw[a : b + 1])}
                for a, b in runs(sorted(hit))
            ),
            key=lambda s: -s["words"],
        )
        found.append({"source": pdf.stem, "matched_words": len(hit), "spans": spans})
    found.sort(key=lambda r: -r["matched_words"])
    share = 100 * len(covered) / max(len(rw), 1)
    n_pdf = len(list(paper_dir.rglob("*.pdf")))
    print(f"report words: {len(rw)}; in a shared {GRAM}-word run: ", end="")
    print(f"{len(covered)} ({share:.2f}%)")
    print(f"papers with any shared run: {len(found)} of {n_pdf}")
    longest: dict[str, str] = {}
    for r in found:
        for s in r["spans"]:
            longest.setdefault(s["text"], r["source"])
    for text, src in sorted(longest.items(), key=lambda x: -len(x[0].split()))[:40]:
        print(f"{len(text.split()):3d} | {text} | {src[:50]}")
    if out:
        out.write_text(
            json.dumps(
                {"words": len(rw), "covered": len(covered), "sources": found}, indent=1
            )
        )


def facts() -> int:
    rows = {}
    for line in (REPO / "EXPERIMENTS.md").read_text().splitlines():
        m = re.match(r"\| (E-\d\d-\d\d) \|", line)
        if m:
            rows[m.group(1)] = line
    decisions = set(
        re.findall(r"^### (D-\d{4})", (REPO / "DECISIONS.md").read_text(), re.M)
    )
    files = sorted((REPO / "report/chapters").glob("*.tex"))
    files.append(REPO / "report/frontmatter/abstract.tex")
    missing: set[str] = set()
    flags = []
    for f in files:
        lines = [
            x for x in f.read_text().splitlines() if not x.lstrip().startswith("%")
        ]
        for unit in re.split(r"(?<=[.;])\s+(?=[A-Z\\])|\\\\|\n\s*\n", "\n".join(lines)):
            missing |= {d for d in re.findall(r"D-\d{4}", unit) if d not in decisions}
            ids = re.findall(r"E-\d\d-\d\d", unit)
            if not ids:
                continue
            missing |= {i for i in ids if i not in rows}
            have = {
                n.replace(",", "") for i in ids for n in NUM.findall(rows.get(i, ""))
            }
            clean = re.sub(
                r"E-\d\d-\d\d|D-\d{4}|\\(ref|cite|label|includegraphics)(\[[^]]*\])?\{[^}]*\}",
                "",
                unit,
            )
            for n in sorted({n.replace(",", "") for n in NUM.findall(clean)}):
                trimmed = n.rstrip("0").rstrip(".") if "." in n else n
                if n in have or trimmed in have or re.fullmatch(r"\d|20\d\d", n):
                    continue
                where = ",".join(sorted(set(ids)))
                text = " ".join(clean.split())[:140]
                flags.append(f"{f.name} | {where} | {n} | {text}")
    print("missing experiments or decisions:", sorted(missing) or "none")
    print("numbers not found in their cited rows:", len(flags))
    for line in flags:
        print(line)
    return 1 if missing else 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("overlap")
    o.add_argument("report_pdf", type=Path)
    o.add_argument("paper_dir", type=Path)
    o.add_argument("--out", type=Path)
    sub.add_parser("facts")
    a = ap.parse_args()
    if a.cmd == "overlap":
        overlap(a.report_pdf, a.paper_dir, a.out)
        return 0
    return facts()


if __name__ == "__main__":
    sys.exit(main())
