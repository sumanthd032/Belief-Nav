# Runbook: map a new building

This runbook takes a building from nothing to live guidance: capture, map, review, calibration, need search and the location code. Every command was checked against the code; the whole sequence has so far been run end to end only on the PJ block, so expect small surprises on a second building and record them in `DECISIONS.md`.

The examples use the building id `bmsce_newb`, the location code `NEWBCD` and the run name `newb_v1`. Replace them with the real ones.

| Phase | Where | Measured on the PJ block |
|---|---|---|
| 1. Prepare | Laptop, phone | |
| 2. Capture | Building | One long day for two floors and two people (S1 walks of 27.0 and 22.9 minutes); S2 on a later day |
| 3. Sessions to the server | Laptop, server | |
| 4. Building config | Server | |
| 5. Build the map | Server | Plate reading about 9 minutes; a cached rerun about a minute |
| 6. Publish and review | Server, Map Studio | 16.5 minutes of review per floor |
| 7. Localization calibrators | Server | The evaluation harness about 15 s per run |
| 8. Need search | Server, team | A team check of every drafted need |
| 9. Go live | Server, phone | A test walk |

## 1. Prepare

**Decide first (the team):**
- The building id (lowercase, for example `bmsce_newb`) and a short location code (for example `NEWBCD`).
- Which floors to map, and where the map origin is: a lift lobby on one floor, with a second lift lobby at least 10 m away along a main corridor (this sets the +x axis, `FrameConfig`).
- Permission to scan the building.

**Phone (the scanning phone only):**
```
cd apps/android
./gradlew :app:assembleMapmakerDebug
~/Android/Sdk/platform-tools/adb install -r app/build/outputs/apk/mapmaker/debug/app-mapmaker-debug.apk
```
- Developer options: turn **Wi-Fi scan throttling off**, so the walks log dense Wi-Fi fingerprints (the join step uses them). Visitors' phones keep throttling.
- Lock auto-rotation, set the brightness high, and check the recording path setting.

**Kit:** a printed log sheet (session, floor, start time, start heading, notes), tape for a start mark on each floor, a measuring tape.

## 2. Capture

The full protocol is `docs/08 §2`. In short, per floor:

1. **S1, the mapping walk.** Start and end on the floor's tape mark (the closure shows the drift). Walk every corridor **in both directions** at about 0.8 m/s, phone upright at chest height, tilted about 10 degrees down. At every junction, room door and point of interest, stop and turn slowly through a full circle (about 6 s). Walk one loop through public rooms.
2. **Taps.** Tap the floor number in the **first seconds** of every session and after every climb; these labels are a hard rule for matching. Tap "Lift door" at every lift door, "Stairs start/end" on stairs, and "POI here" with a voice note at useful places.
3. **The origin.** At the origin lobby, make a "POI here" tap with the note **origin**, then the "Lift door" taps of that lobby within 60 s. Tap the doors of the other lift lobby in the same session.
4. **Stair bridges.** One continuous recording per staircase per pair of floors: start 15 m into floor k's corridor, tap Stairs start, climb, tap Stairs end, set floor k+1, walk 15 m in. Never stop tracking; turn slowly on landings. Note the start time and heading on the sheet.
5. **Lift lobbies,** only where one lift serves two mapped floors: scan the lobby on each floor with Lift door taps; never inside the car.
6. **Scale.** Two tape-measured spans per floor between features the camera sees (door-frame edges), and a photo of each posted floor plan.
7. **Validate on site** after the first S1 (laptop, sessions pulled as in phase 3). Any FAIL stops scanning until its cause is fixed:
   ```
   cd server && uv run beliefnav-map validate $BELIEFNAV_DATA/sessions/session_ID
   ```
8. **S2, the held-out walk,** at another time of day, ideally another day: the same route, faster. S2 **never goes into the map**; it is the only truth for the calibrators in phase 7, so it cannot be skipped. Together the S2 walks of a floor should pass within about 4 m of the whole S1 track.

The phone heats fast: rest it 15 to 20 minutes after any session over 15 minutes, or split S1 into halves.

## 3. Sessions to the server

On the laptop:
```
tools/pull-sessions.sh            # all sessions into $BELIEFNAV_DATA/sessions/
```
Zip them and upload with Chrome Remote Desktop's file upload (D-0094), or bring a USB drive to the server. On the server, move them into `~/bn-data/sessions/` and delete the copy in the Windows Downloads folder. Then validate them all:
```
cd ~/beliefnav/server
~/.local/bin/uv run beliefnav-map validate ~/bn-data/sessions/session_ID...
```

## 4. Building config

Create `server/mapping/configs/bmsce_newb.json`. A starting point:
```json
{
  "reconstruct": {"mapper": "arcore", "floor_plane_prior": true},
  "qa": {"floor_height_m": 3.5, "floor_extent_m": [60.0, 40.0]},
  "frame": {"origin_poi_note": "origin"},
  "navgraph": {"max_node_spacing_m": 2.0, "lift_floor_step": 1},
  "anchors": {"every_nth_keyframe": 1, "reader": "vlm"}
}
```

| Key | Set it to |
|---|---|
| `reconstruct.mapper` | `arcore`: cameras are placed where ARCore says and only points are triangulated (D-0107). The default `incremental` folds look-alike corridors |
| `reconstruct.floor_plane_prior` | `true`: keeps each floor's cameras level |
| `reconstruct.join_layout_shared` | `true` **only** if the floors share one plan, as in the PJ block (D-0124); otherwise leave it out |
| `reconstruct.exclude_frames` | Leave out at first; add a session id (or `id#segment`) here if its ARCore track broke |
| `qa.floor_height_m`, `qa.floor_extent_m` | Storey height and the outer size of a floor in metres, from the plan or the tape |
| `frame.origin_poi_note` | The note of the origin tap (`origin`). Without it the map keeps the ARCore frame of its largest session |
| `navgraph.lift_floor_step` | `1`, or `2` where one lift serves the odd floors and another the even ones, as in the PJ block |
| `anchors.reader` | `vlm` reads door plates with the resident Qwen3-VL (D-0138); `doctr` needs no vLLM but reads fewer plates |
| `matches.seed_matches`, `localizability.*` | Leave out: in `pj_block.json` they point at PJ files |

Commit the config. Data never goes into the repository.

## 5. Build the map

The plate-reading stage needs the vLLM service, while the heavy stages want the whole GPU. So run in two passes; the second pass reuses every finished stage. List the S1, bridge and lobby sessions, **not S2**:
```
cd ~/beliefnav/server
S=~/bn-data/sessions
RUN="beliefnav-map run $S/session_S1_F1 $S/session_S1_F2 $S/session_BRIDGE_1 --name newb_v1 --config mapping/configs/bmsce_newb.json"

../tools/with-services-stopped.sh ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu $RUN --until frame
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu $RUN
~/.local/bin/uv run beliefnav-map status ~/bn-data/mapping_runs/newb_v1
```
Stages in order: validate, keyframes, features, pairs, matches, reconstruct, qa, frame, anchors, navgraph, pois, localizability. To redo one after a config change, add `--force STAGE`. To stop a run, kill its python PID; never use `pkill -f`.

Open the reports in `~/bn-data/mapping_runs/newb_v1/stages/`:
- `qa/qa.html`, the quality gate: registration, reprojection, floor heights against `floor_height_m`, **3D points seen from two floors (must be zero)**, scale against your tape spans.
- `navgraph/nav_graph.html`: every corridor present, stairs and lifts joined between the right floors.
- `anchors/anchors.html`: plates read; `pois/pois.html`: proposals for the review.

If a floor is missing or folded, check the session's tracking first (a broken ARCore track is the usual cause; see `docs/notes/step-07.md`).

## 6. Publish and review
```
~/.local/bin/uv run beliefnav-map publish ~/bn-data/mapping_runs/newb_v1 --building bmsce_newb --label v1
```
This writes the version into `~/bn-data/maps/bmsce_newb/`. Review it in Map Studio (`https://127.0.0.1:8443/studio/` on the server; accounts: `uv run python -m beliefnav_api.studio.accounts create USER ROLE`): correct rooms from the plates and the plan photos, add places, set opening hours, mark staff-only rooms, accept or reject proposals, then publish. Faculty details for room captions can come from the college's public faculty pages (D-0140).

## 7. Localization calibrators

The API refuses a map version without calibrators with HTTP 503 (D-0155). The calibrators need truth for the S2 queries.

1. **Joint run for the truth**, one per floor with S2 walks: a config `server/mapping/configs/bmsce_newb_gt.json` with the same `reconstruct` and `qa` blocks, and a run of that floor's S1 **plus** its S2 walks. This run is never published.
   ```
   ../tools/with-services-stopped.sh ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \
     beliefnav-map run $S/session_S1_F1 $S/session_S2_F1 --name newb_gt_f1 \
     --config mapping/configs/bmsce_newb_gt.json --until reconstruct
   ```
2. **Truth, evaluation, calibrators.** `MAP` is the published version folder, `V` its name:
   ```
   G="$HOME/.local/bin/uv run --env-file $HOME/.config/beliefnav/server.env --group gpu python -m"
   $G beliefnav_eval.ground_truth --run ~/bn-data/mapping_runs/newb_gt_f1 --map MAP --held-out S2_SESSION_ID --out ~/bn-data/experiments/newb_gt
   $G beliefnav_eval.localize_eval --map MAP --gt ~/bn-data/experiments/newb_gt --out ~/bn-data/experiments/newb_eval
   $G beliefnav_eval.localize_calib --candidates ~/bn-data/experiments/newb_eval/candidates.jsonl --map-version V
   ```
   `localize_eval` writes `report.md` (recall, wrong floor, wrong place, latency). The calibrators go to `$BELIEFNAV_DATA/localization/V/calibrators`.
3. `systemctl --user restart beliefnav-api`, wait about 10 s, then `tools/server-health.sh`: the localization line must show `V` with its calibrator.

Later versions: a Studio publish copies the calibrators. A new reconstruction needs them refitted; re-register the old truth with `ground_truth --refine ~/bn-data/experiments/newb_gt --map NEW_MAP --out DIR` instead of a new joint run, then repeat `localize_eval` and `localize_calib`.

## 8. Need search

**Limit:** localization serves every building in the map store, but need search answers on **one** building, `ServeConfig.need_building` in `server/api/src/beliefnav_api/serve.py` (D-0208). Switching it to the new building takes need search away from the PJ block. That is the team's decision; record it in `DECISIONS.md`. On any other building, visitors still have name and room search, and the phone's offline keyword match (D-0213).

1. **Knowledge rules:** `server/need/configs/bmsce_newb.json`, modelled on `bmsce_pj.json`: the help desk place, and rules that match places by kind, label or caption and give them opening hours and affordances.
2. Set `need_building = "bmsce_newb"`, then `systemctl --user restart beliefnav-api`.
3. **Draft needs** (vLLM running). First check the need list in `beliefnav_eval/pj_needs.py`: entries with no affordance (printing, photocopy, first aid, canteen, charging) are drafted as needs the building cannot meet, which is true of the PJ block and may be wrong here.
   ```
   $G beliefnav_eval.pj_needs --bundle MAP/bundle --out ~/bn-data/experiments/newb_needs --set id_prefix=newb
   ```
4. **The team checks** each draft in `sheet.csv`: right, wrong, or corrected place. No repository tool turns the sheet back into a drafts file; for the PJ block a one-off `check_needs.py` beside the drafts kept the right and corrected rows (E-12-04). The result is `checked_kept.jsonl` in the drafts format.
5. **Fit the thresholds** for this building, then restart the API:
   ```
   $G beliefnav_eval.pj_need_eval --bundle MAP/bundle --drafts ~/bn-data/experiments/newb_needs/checked_kept.jsonl --out ~/bn-data/experiments/newb_need_eval --write-thresholds
   ```
   Without this step the thresholds of the simulated building are served, and coverage falls short of the promise (84.4% against 90% on the PJ block before its refit).

Refit after any Studio publish that changes place content.

## 9. Go live
```
cd ~/beliefnav/server
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env python -m beliefnav_api.codes set NEWBCD bmsce_newb --name "New block, BMSCE"
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env python -m beliefnav_api.codes list
```
Visitors enter the code (or scan it from a poster) and the phone downloads the bundle. Run `tools/server-health.sh`, then walk once with the visitor app on campus Wi-Fi: a first commitment on each floor, a named search, a need search (if served) and one arrival.

## Checklist
- [ ] Building id, code, floors and origin agreed; permission given
- [ ] S1 per floor, stair bridges, lobbies; floor taps early; origin tap
- [ ] Tape spans and plan photos; validation passed on site
- [ ] S2 per floor on another day
- [ ] Sessions on the server and validated
- [ ] Config committed; map built; QA read (zero two-floor points)
- [ ] Published, reviewed in Map Studio, republished
- [ ] Truth, evaluation and calibrators; health shows the calibrator
- [ ] Need search: decided, rules, drafts checked, thresholds written
- [ ] Location code set; test walk done; decisions recorded
