# Conference paper (IEEE format)

**Status.** Not in the current plan (D-0219): no venue is chosen. The draft was last updated with the Step 6 results (2026-10-16) and is kept for a later paper.

A six-page IEEE conference paper on BeliefNav, written from the project's measured results.

## Build
```
sudo dnf install texlive-ieeetran     # once: the IEEEtran class and bibliography style
cd paper
latexmk main.tex                     # writes build/main.pdf
```

## Contents
- `main.tex`: the paper. `references.bib`: a copy of the report's bibliography (only cited entries are printed).
- `figures/`: the floor 5 track (E-06-01), the aliasing chart (E-06-04, drawn by `report/scripts/plots.py`), and the integrity and walking plots of Steps 2 and 3.

Every number traces to `EXPERIMENTS.md`. Results that do not exist yet (the user study) are named only as future work.
