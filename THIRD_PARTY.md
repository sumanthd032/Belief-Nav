# Third-party components

Every library, model, dataset, font and piece of adapted code that BeliefNav uses is recorded here **when it is added**, with its source and licence. During development any component may be used (D-0027). Step 15 (S15.2) reviews this list before release and replaces anything that cannot ship with the app, the server or the datasets.

## How to add an entry
- One row per component. For code adapted from elsewhere (even a few lines), add a row with the file path in our repository and a link to the original.
- "Ships in" says where the component ends up: `app`, `server`, `map-studio`, `tooling`, `research-only` (baselines, ground truth, experiments).
- Licence values: use the SPDX identifier when there is one (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `GPL-3.0-only`, `AGPL-3.0-only`, `CC-BY-NC-4.0`, `OFL-1.1`), otherwise a short description ("research use only").

## Components

| Component | Version | Source | Licence | Ships in | Added | Notes |
|---|---|---|---|---|---|---|
| Noto Sans (Bold) | 20251201 (Fedora package) | Google Fonts / Noto project | OFL-1.1 | tooling (glyph outlines in the logo wordmark) | Step 0 | Outlines converted to paths in `design/brand/*.svg` |
| fontTools | 4.66.1 | github.com/fonttools/fonttools | MIT | tooling | Step 0 | `design/brand/build_logo.py` |
| NumPy | 2.5.4 | numpy.org | BSD-3-Clause | server | Step 1 | Arrays and linear algebra in `beliefnav_core` |
| SciPy | 1.18.1 | scipy.org | BSD-3-Clause | server | Step 1 | Statistics, optimisation, isotonic regression |
| Pydantic | 2.14.0 | github.com/pydantic/pydantic | MIT | server | Step 1 | Data models and JSON Schema export |
| Matplotlib | 3.11.2 | matplotlib.org | PSF-based (Matplotlib licence) | server | Step 1 | Reliability diagrams and evaluation plots |
| pytest | 9.1.1 | pytest.org | MIT | tooling | Step 1 | Python tests |
| Hypothesis | 6.168.5 | hypothesis.works | MPL-2.0 | tooling | Step 1 | Property-based tests |
| jsonschema | 4.26.0 | github.com/python-jsonschema/jsonschema | MIT | tooling | Step 1 | Validates example payloads against `schemas/` |
| Ruff | 0.17.0 | github.com/astral-sh/ruff | MIT | tooling | Step 1 | Python lint and format |
| uv | 0.12.21 | github.com/astral-sh/uv | MIT OR Apache-2.0 | tooling | Step 1 | Python environments and build backend |

## Known licence notes from the design phase
These are recorded so the Step 15 review is quick (from `D-0013` and the research archive's findings):
- Permissive: ALIKED (BSD-3-Clause), LightGlue (Apache-2.0), MegaLoc (MIT), RoMa v2 (MIT), COLMAP and GLOMAP (BSD), docTR (Apache-2.0), OWLv2 (Apache-2.0), Florence-2 (MIT).
- Restricted: SuperPoint and SuperGlue pretrained weights, MASt3R, Reloc3r, Doppelgangers++ and ACE (non-commercial); SALAD code (GPL-3.0); Ultralytics YOLOE and YOLO-World (AGPL-3.0).
