# Final project report

LaTeX source of the final project report (Project Work-2, 23IS7PWPW2), in the department's format.

## Build
```
cd report
latexmk main.tex          # writes build/main.pdf
```
Needs TeX Live with latexmk (Fedora: `sudo dnf install texlive-scheme-medium latexmk`). The department format uses the `background` package for the page border; when it is missing, `main.tex` draws the same border with eso-pic (`sudo dnf install texlive-background` to use the original package).

Charts in `figures/plots/*.pdf` are drawn from numbers in `EXPERIMENTS.md`:
```
cd server && uv run python ../report/scripts/plots.py
```
The floor 5 plan is drawn from a client bundle (the phone's "Copy the map files to reports" export, here map v8):
```
cd server && uv run python ../report/scripts/floor_plan.py ~/bn-data/device/SM-A566E/map-bmsce_pj_v8-131ef013 --floor 5
```

## Layout
- `main.tex`: preamble, page styles, order of the parts.
- `frontmatter/`: cover, certificate, declaration, acknowledgement, abstract.
- `chapters/`: chapters 1 to 9 and the conclusion.
- `figures/`: TikZ diagrams (`fig-*.tex`), app screenshots (`screens/`), plots (`plots/`), the college logo.
- `references.bib`: the bibliography, built from the paper library's catalogues.

## Rules followed
- The whole PDF is at most 120 pages, front matter and bibliography included (team, D-0218). Check with `pdfinfo build/main.pdf | grep Pages` after every change.
- Every number traces to an experiment in `EXPERIMENTS.md` (its identifier is given in the text) or to a cited paper. Nothing is reported that was not measured.
- Places where later results belong are marked with LaTeX comments that start with `% RESULT:`; find them with `grep -rn "% RESULT" report/`.
- Before submission run `python3 tools/report_check.py facts` and `python3 tools/report_check.py overlap report/build/main.pdf PAPER_DIR` (PAPER_DIR: the research archive's `research-papers`). On 2026-10-28: 0.54% of the report's words lay in an 8-word run shared with any of the 181 papers (70 papers), all of them cited titles or runs of numbers; every cited experiment and decision exists; all 53 cited references are real.
- The text follows the repository's writing rules (no dashes, no emoji); `python3 tools/check_text.py report/chapters/*.tex` checks it.
