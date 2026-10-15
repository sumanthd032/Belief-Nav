# Formative study materials (S6.6, docs/15)

The team runs the study; these files are the instruments and the analysis. Approval (gate G4) is recorded in D-0104.

| File | Part of docs/15 | Use |
|---|---|---|
| `survey_form.md` | Part 1 | Paste into Google Forms: three forms A, B and C, plus a separate follow-up form |
| `observation_sheet.md` | Part 2 | Print: one cover page per participant, one task page per task |
| `staff_interview_guide.md` | Part 3 | Print; 15 to 20 minutes per interview |
| `signage_audit_sheet.md` | Part 4 | Print; the team walks floors 5 and 6 |

## Before launch (docs/15 pilot checklist)
1. Build the three forms from `survey_form.md` and the follow-up form; fill in the team email and the follow-up link.
2. Pilot with five people: each finishes in 12 minutes or less, and no question confuses them. Fix the wording in the forms and in `survey_form.md` together.
3. Test the links and QR posters on an Android phone and an iPhone.
4. Run one practice observation session with the sheet.
5. Pick the look-alike spot for the floor-awareness probe from the audit (Part 4), and the real office on the other floor for task T2.

Share the three links in turn (A, B, C, A, ...) so that every scenario card gets answers.

## Data handling
- Responses stay on the college Google account. Only the CSV exports go to the server, into `$BELIEFNAV_DATA/study/formative/` (never into this repository): `survey_A.csv`, `survey_B.csv`, `survey_C.csv`, and the transcribed `observations.csv` and `staff_needs.csv`.
- The follow-up form's contacts are never exported with the survey and are deleted after the main study.
- Quotes in reports are anonymized; results are reported in aggregate (docs/15, Ethics).

## Analysis
From `server/`:
```
uv run python -m beliefnav_eval.formative analyze --data ~/bn-data/study/formative --out ~/bn-data/study/formative/analysis
```
It writes `report.md` and `metrics.json` (key numbers with 95% Wilson intervals, newcomers against experienced, the observed sessions), `phrasings.jsonl` (the need phrasings for NeedQA, target 300), `coding_sheet.csv` (every phrasing, for the need-category codebook) and `coding_double.csv` (a 25% sample for the second coder).

Codebook categories: `basic`, `academic_admin`, `medical_safety`, `comfort`, `named_place`. Each coder fills the `category` column of their own copy; then:
```
uv run python -m beliefnav_eval.formative kappa coder1.csv coder2.csv
```
