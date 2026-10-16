# Step 7 teaching note: the offline mapping pipeline and map v1

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain how the PJ block map was built, why look-alikes made it hard, and what map v1 does and does not cover.*

## 1. What Step 7 built, and why it matters
Step 7 turns walking scans into a map the app can use:
- **the pipeline** `beliefnav-map`: resumable stages from the scans to a quality-checked map (validate, keyframes, features, pairs, matches, reconstruct, QA, frame, text anchors, navigation graph, POI proposals, localizability);
- **the map store and bundle**: each building and version in `~/bn-data/maps/<building_id>/<version>/`, with a small client bundle (152 KB for the PJ block) that the phone downloads from `GET /v1/buildings/{building_id}/bundle`;
- **map v1 of the PJ block**, `bmsce_pj_v1-11ea271f`: floor 5 complete, floor 6 partly.

Why it matters: every later step (localization in Step 9, the app in Step 10, the belief in Step 11) runs on this map. And building it produced fresh evidence for our first claim (C1): look-alike places fool a map builder just as they fool a localizer.

## 2. How it works

**From video to a 3D map.** The phone recorded video with ARCore's pose for every frame. We keep a keyframe every 0.3 m or 10 degrees (and a blurred one if a gap grows too long), find local features (ALIKED) and match them between pairs of keyframes (LightGlue). Instead of letting COLMAP guess where each camera was, we place the cameras where ARCore says and only triangulate the 3D points; a bundle adjustment then lets the poses move a little (D-0107).

**Which pairs may be matched.** This is where look-alikes are stopped. Two keyframes are matched only if they are on the same floor, neither is on a stair climb, and they are not on two different stair bridges. Without these rules, two different staircases matched each other with 670 points in agreement, because the staircases are built the same way (E-07-04).

**Joining the walks.** Each walk (floor 5, floor 6, five stair bridges) has its own ARCore frame. We join them by matching 3D points between walks, keep only links whose Wi-Fi agrees (a walk's scans must land within 8 m of where the other walk heard similar Wi-Fi), and add the strongest links first, rejecting any later link that disagrees.

**Placing floor 6.** Floor 6's own walk broke after a tracking loss: ARCore kept saying "tracking" while its frame had turned by 20 to 45 degrees. Its good part (segment 2) was placed by laying its corridors over floor 5's (the floors share one layout), and the stair bridges chose between the look-alike placements: under the right one, two bridges start within 7 m of where floor 5's Wi-Fi heard them; under the half-turn they are 34 and 68 m off. The floor's height comes from the bridges' own climb (about 3.6 m), and a flat-floor prior keeps every floor's cameras level.

**The map frame M.** The origin is on the floor at the lifts next to the Ganesha idol on floor 5, with +x along the middle corridor to the other lift lobby (D-0117).

**Products.** Text anchors (OCR of signs), a navigation graph (corridors traced from where we walked), view signatures and localizability (how well each place and direction localizes), POI proposals (OWLv2, only for review), and the bundle with hashes.

**Key files to open.**
| Topic | File |
|---|---|
| Stages and their order | `server/mapping/src/beliefnav_map/stages.py` |
| Pair rules | `server/mapping/src/beliefnav_map/pairs.py` |
| Joining walks, Wi-Fi check, layout step | `server/mapping/src/beliefnav_map/join.py`, `layout.py` |
| QA (gate G3) | `server/mapping/src/beliefnav_map/qa.py` |
| Map frame, anchors, graph | `frame.py`, `anchors.py`, `navgraph.py` |
| Store, bundle, publish | `server/beliefnav_core/src/beliefnav_core/mapstore.py`, `server/mapping/src/beliefnav_map/publish.py` |
| PJ block settings | `server/mapping/configs/pj_block.json` |
| Results | `EXPERIMENTS.md` E-07-04 to E-07-10; decisions D-0113 to D-0130 |

## 3. Worked example with real numbers
Floor 6 segment 2 overlaid floor 5's corridors in two good ways:

| Candidate | Overlay (path within 1.5 m) | Bridge `093835Z` start vs Wi-Fi | Bridge `093608Z` start vs Wi-Fi |
|---|---|---|---|
| A | 96% | 34 m off | 68 m off |
| B | 91% | 7.1 m | 7.0 m |

The overlay alone prefers A, a half turn of the floor. The bridges, an independent signal, pick B. With B, floor 6's corridors land on floor 5's (100% within 1.5 m, rms 0.69 m), the floors are 3.69 m apart (the building: 3.57 m), and the staircases stack.

## 4. Likely examiner questions
- **Why not let COLMAP find the camera poses?** On the PJ floors the plain mapper folded corridors onto each other (E-06-03). ARCore's poses are accurate over short distances, which is exactly where the mapper fails.
- **How do you stop floors merging?** A keyframe is only matched with keyframes on its own floor, and the QA counts 3D points seen from two floors: zero in map v1.
- **Why is floor 6 only partly mapped?** ARCore's track broke during the floor 6 walk; the broken part cannot be placed by any rigid move, so it is left out (D-0126) and floor 6 is rescanned after the build (D-0128).
- **Did the map pass gate G3?** Partly: registration, gravity, contamination and floor height pass; reprojection is 1.53 px against 1.5, floor heights are 98% within 0.5 m against all, and floor 6's scale cannot be checked on a partial floor. The misses are stated and carried.
- **Why so few room plates?** The scan walk looks down the corridors, so plates are seen at grazing angles: 6 of 21 were read. Rooms are entered from the plan in Map Studio (S8.5).
- **Is the localizability map useful yet?** It is calibrated (ECE 0.036) but not better than a constant, because almost every held-out trial succeeded. More held-out walks are needed.
- **What do the POI proposals do?** Nothing until a person approves them: they are review suggestions (6 of 7 tapped POIs were found).

## 5. How to run and demonstrate it
On the server (services are paused during long runs):
```
cd ~/beliefnav/server
S=~/bn-data/sessions
../tools/with-services-stopped.sh ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \
  beliefnav-map run $S/session_20261015T065300Z-SM-A566E $S/session_20261015T084619Z-SM-A566E \
  $S/session_20261015T0933*Z-SM-A566E $S/session_20261015T0936*Z-SM-A566E $S/session_20261015T0938*Z-SM-A566E \
  $S/session_20261015T0941*Z-SM-A566E $S/session_20261015T0943*Z-SM-A566E \
  --name s7_pj_join --config mapping/configs/pj_block.json
uv run beliefnav-map publish ~/bn-data/mapping_runs/s7_pj_join --building bmsce_pj --label v1
```
With everything cached the run takes a minute. For a review, open in `~/bn-data/mapping_runs/s7_pj_join/stages/`: `qa/qa.html` (G3), `navgraph/nav_graph.html` (the corridors per floor), `anchors/anchors.html` (signs read), `pois/pois.html` (proposals) and `localizability/localizability.html`.

## 6. Words to know
- **Keyframe**: a video frame kept for mapping.
- **Bridge**: a scan walk up one staircase from floor 5 to floor 6.
- **Join / link**: the turn and shift that put one walk's frame into another's.
- **Look-alike (aliasing)**: two places that look the same to the camera, such as two staircases built alike.
- **Layout placement**: putting a floor over another of the same layout by overlaying their corridors.
- **Floor-plane prior**: telling the optimiser that a floor's cameras are all at one height.
- **Gate G3**: the map quality check (registration, reprojection, floor heights, contamination, scale).
- **Bundle**: the small set of files the phone downloads for a building.
- **Localizability `L`**: the calibrated chance that a query from a place and direction localizes right.
