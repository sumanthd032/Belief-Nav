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

## Known licence notes from the design phase
These are recorded so the Step 15 review is quick (from `D-0013` and the research archive's findings):
- Permissive: ALIKED (BSD-3-Clause), LightGlue (Apache-2.0), MegaLoc (MIT), RoMa v2 (MIT), COLMAP and GLOMAP (BSD), docTR (Apache-2.0), OWLv2 (Apache-2.0), Florence-2 (MIT).
- Restricted: SuperPoint and SuperGlue pretrained weights, MASt3R, Reloc3r, Doppelgangers++ and ACE (non-commercial); SALAD code (GPL-3.0); Ultralytics YOLOE and YOLO-World (AGPL-3.0).
