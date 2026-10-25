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
- The text follows the repository's writing rules (no dashes, no emoji); `python3 tools/check_text.py report/chapters/*.tex` checks it.
