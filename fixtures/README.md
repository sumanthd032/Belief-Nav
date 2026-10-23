# Fixtures

Small, versioned test data used by CI in both languages. Nothing here needs the building, the phone or the GPU. Large data never goes here; it lives under `$BELIEFNAV_DATA`.

| Folder | What it holds | Written by | Read by |
|---|---|---|---|
| `frames/` | Golden cases for every frame operation (`docs/07 §1`) | `uv run python -m beliefnav_core.frames.golden` (from `server/`) | `beliefnav_core` tests, `core-frames` tests |
| `config/defaults.json` | Defaults and hashes of every component config | `uv run python -m beliefnav_core.config.defaults` | `beliefnav_core` tests, `core-contracts` tests |
| `payloads/` | Example payloads of every contract, an event log (`eventlog/session.jsonl`) and `index.json` (file to model) | `uv run python -m beliefnav_core.schemas.export` | `beliefnav_core` tests, `core-contracts` tests |
| `buildings/mini_v0/` | Synthetic two-floor building in client-bundle form: nav graph, scene graph, text anchors, view signatures (JSON form), public places, floor rasters, client calibration, manifest with file hashes, and the generating `spec.json` | `uv run python -m beliefnav_sim.mini_building` | `beliefnav_sim` tests, `core-contracts` tests; Steps 2 and 3 simulate on it |
| `buildings/pj_sim_worst/`, `buildings/pj_sim_mild/` | PJ-block-like building, floors 4 to 6 (D-0042): CR f01 to f10, six invented cabin names per floor, LAB 1 to 5 on every floor (worst) or only on floor 5 (mild), two staircases, one lift, Wi-Fi fingerprints | `uv run python -m beliefnav_sim.pj_building` | `beliefnav_sim` tests; the Step 2 simulator and engine |
| `eventlogs/*.jsonl`, `eventlogs/*.trace.jsonl` | Two simulated sessions on the worst-case PJ building (one by stairs, one by lift) and the traces the Kotlin replay runner must reproduce | logs: `uv run python -m beliefnav_sim.regression`; traces: `replay --bundle fixtures/buildings/pj_sim_worst --log X.jsonl --out X.trace.jsonl` | `beliefnav_sim` tests (logs current), `replay` tests (traces within 1e-6) |
| `need/e05_08_phrasing_pairs.npz` | Real calibrator pairs of the server model (E-05-08, phrasing split): per pair the log-odds, retrieval similarity, overlap and name share, the label and the need group, for 240 training and 240 test needs | `beliefnav_eval.calib_fix --part server` (on the GPU server; copied from `$BELIEFNAV_DATA/experiments/E-05-08/pairs.npz`) | `beliefnav_need` tests (D-0092 regression) |
| `localization/p_correct_candidates.jsonl` | Real localization candidates of map `bmsce_pj_v3-ccfe7001` (E-09-05, the rows of the D-0150 fit): per candidate the walk, the six `phi` inputs and the correct label; 1,157 rows, 863 correct, no images or poses | `beliefnav_eval.localize_calib` rows (exact and coarse labels), fields selected and copied from the GPU server | `beliefnav_eval` tests (rule 6 regression of `p_correct`, D-0154) |

## Golden frame fixtures (`frames/`)
One file per operation, named after it (`alignment_from_fix.json`, `yaw_of.json`, ...). Each file has:
- `format` (`beliefnav-golden-frames`) and `version` (1);
- `op`, a short `description` and an absolute `tolerance` (1e-9);
- `cases`, each with a `name`, an `input` and an `expected` object.

Matrices are nested lists, row by row. Quaternions are `(x, y, z, w)`, the ARCore order. Angles are radians; angle results are compared after wrapping the difference to [-pi, pi), and quaternions are compared up to sign.

Cases named `random N` come from a fixed seed and are computed by the Python implementation, so they test that Python and Kotlin agree. The other cases have expected values written down by hand in the generator, so they test that both are correct. Do not edit the files by hand: change the generator and run it again. A Python test checks that the committed files match the generator.
