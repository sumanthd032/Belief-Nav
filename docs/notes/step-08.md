# Step 8 teaching note: Map Studio and maps v2 and v3

For the four of us, to read before a review or the viva. Decisions are cited as D-NNNN (`DECISIONS.md`); the step report is D-0141.

## 1. What Step 8 built, and why it matters

Step 7 turned our walks into a map automatically. An automatic map is never quite right: plates are misread, rooms are missing, a corridor stops short. Step 8 built Map Studio, a web app where a person reviews the map, fixes it and publishes a new version that the phone downloads. A product for any building needs this step: the building's staff, not us, will keep their map correct (`PRODUCT.md`).

While we used it on the PJ block, three weaknesses of the Step 7 map showed up and were fixed in the pipeline itself, so the next rebuild gets them right:

- names come from the door plates, read by a vision-language model, not from the wall plan;
- places we tapped (lifts, stairs, boards) sit on the object, not where we stood;
- stray 3D points far outside the building are left out of the 3D view.

The published map is now `bmsce_pj_v3-ccfe7001`: floors 5 and 6, 79 rooms, 40 teachers with their designation and areas of expertise.

## 2. How it works

**In words.** The server keeps every published map version. A person signs in to Map Studio and starts a *draft*: a private copy of the current version. Edits go into the draft only; each one is checked against the same data contracts the phone uses and written to an edit log. The Publish tab shows what changed and some checks (is every floor's graph in one piece?). Publishing builds a new bundle with a content hash, makes it the version the phone gets, and keeps the old one for roll back.

Names on the map come from the door plates. Every camera frame of the walk is shown to Qwen3-VL, the model already on the server, with a fixed prompt: "read every sign that names a room, a person or a department, with its box". A reading counts only if at least two frames agree, because on one blurred frame the model sometimes invents text. Each reading is then placed in 3D, using the 3D points inside its box or the rays from several views, and readings of one plate are grouped: "Dr. ROOPA R" with "ASSOCIATE PROFESSOR" next to the code "S-508" becomes the room "Dr. Roopa R, Harini S (S-508)".

A tapped place is moved onto its object: at the moment of the tap we know where the camera stood and where it looked, so we take the nearest wall-height 3D points straight ahead.

**Files to open.**

| What | File |
|---|---|
| Studio API: accounts, drafts, publish | `server/api/src/beliefnav_api/studio/` (`accounts.py`, `drafts.py`, `routes.py`) |
| The web app | `apps/map-studio/src/` (`ui/Workspace.tsx`, `views/FloorView.tsx`, `ui/Publish.tsx`) |
| Plate reading and name plates | `server/mapping/src/beliefnav_map/anchors.py` (`vlm_read`, `parse_vlm`, `nameplates`) |
| Tapped places on their objects | `server/mapping/src/beliefnav_map/frame.py` (`tap_target`) |
| Stray point filter | `server/beliefnav_core/src/beliefnav_core/points.py` |
| Thresholds | `TextAnchorConfig`, `NavGraphConfig`, `PublishConfig` in `server/beliefnav_core/src/beliefnav_core/config/components.py` |

## 3. Worked example with real numbers

The top lift lobby on floor 5 (E-08-01, D-0139).

- In the walk video, at 34 to 36 s the camera faces the glass door with the plate S-519; at 42 to 52 s it faces lift 1; at 57 to 60 s S-520; at 64 to 68 s lift 2.
- docTR read nothing useful in these frames. The vision reader read "S-519" in 3 views and "S-520" in 3, placed 0.8 m in front of the cameras.
- The lift taps had been placed where the operator stood, on the corridor centre line. `tap_target` moved lift 1 by 1.7 m and lift 2 by 2.3 m onto the lift wall, across from S-519 and S-520.
- Are the two position sources consistent? On 2,403 floor 5 frames the reconstruction and ARCore differ by 0.12 m (median), 0.33 m (90th percentile). So the map is not warped; only the placing was wrong.

Over the whole floor: the vision reader found 173 plate anchors against docTR's 20 room codes, and after the rebuild 15 of 15 moments that were wrong in the video showed the right room within 0.3 to 1.7 m.

## 4. Likely examiner questions

- **Why not take room names from the building plan?** We tried. The PJ block's fire-escape plan has names and doors that do not match the plates (its "PG LAB 10" is the plate "ISE-PG-CR 02"). Plates are what a visitor sees.
- **Can the vision model make up a name?** Yes, on a single blurred frame it did ("Dokter Gigi"). That is why a reading needs two views, every room is marked unverified, and a person checks names in Map Studio.
- **Does the model's output count as a probability anywhere?** No. It gives no confidence; the anchors' `ocr_conf` is 1.0 and nothing uses it as evidence. The localization OCR evidence is fitted in Step 9 (D-0142).
- **What stops a reviewer from breaking the phone's map?** Every edit is checked against the same contracts the phone parses, the draft is separate from the published version, publish writes a new content-hashed version, and roll back is one click.
- **How long does a floor review take?** The reviewer's pass took 16.5 minutes for 288 proposals, inside the 1 to 2 hour target; preparing the room list took longer and was done with tools (D-0141).
- **Do the stray 3D points hurt localization?** Mostly not: matching rejects outliers. They spoiled the 3D view, so they are filtered there; Step 9 measures recall with and without the filter.

## 5. How to run and demonstrate it

On the server (over Chrome Remote Desktop off campus, D-0132):

1. Open `https://127.0.0.1:8443/studio/` and sign in.
2. Start a draft; press `N` to step through proposals, `A` or `R` to decide.
3. Click a room: the inspector shows the plate source and the faculty details; "Select the node" shows where it joins the graph.
4. Tick "3D point cloud" for the 3D view; use Turn and Fit.
5. Publish tab: the change list, the checks, publish, and the version table with roll back.

To rebuild the plate readings: `cd server && ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu python ~/bn-data/experiments/plates_vlm/run.py OUT_DIR` (needs the vLLM service running). Tests: `cd server && uv run pytest`, `cd apps/map-studio && npm test`.

## 6. Words to know

- **Draft**: a private, editable copy of a published map version.
- **Publish**: turning a draft into a new map version with a content hash; the phone downloads the current one.
- **Text anchor**: a plate's text with its 3D position, used for room labels and for localization by text.
- **Vision-language model (VLM)**: a model that reads an image and answers in text; here Qwen3-VL-8B, already on our server.
- **Two-view rule**: a plate reading counts only if two frames agree.
- **Tap target**: the point on the object the camera faced at a tap.
- **Stray point**: a 3D point far from every camera, from a bad match or a window.
