# Conference paper (IEEE format)

**Status.** Brought up to the final results at the team's request (2026-10-28, D-0236). No venue is chosen; the prompt pilot and the user study stay out of the plan (D-0219), so the paper names the user study only as future work.

A six-page IEEE conference paper on BeliefNav, written for the idea, with the PJ block of BMSCE as the case study, from the project's measured results.

## Build
```
sudo dnf install texlive-ieeetran     # once: the IEEEtran class and bibliography style
cd paper
latexmk main.tex                     # writes build/main.pdf
```
Keep it at six pages: `pdfinfo build/main.pdf | grep Pages`.

## Contents
- `main.tex`: the paper. `references.bib`: a copy of the report's bibliography (only cited entries are printed).
- `figures/`: the plain-localizer outcomes (E-06-04, drawn by `report/scripts/plots.py`), Map Studio's 3D view of floor 5 (D-0235) and three live guidance screenshots (2026-10-27), copied from `report/figures/screens/`.

Every number traces to `EXPERIMENTS.md`. On 2026-10-28 the text before the references shared 0.20% of its words in 8-word runs with the 181 papers of the research archive, all of them a run of chart numbers (`tools/report_check.py`, cutting at the "R EFERENCES" heading of the IEEE layout).
