# 18: Prompt Pilot Protocol (P6.4, S11.8)

**Status.** Not in the current plan (D-0219): no paper venue is chosen, and the pilot exists to give a paper its evidence. The protocol is kept for a later paper.

The first field comparison of camera prompts (claim C2): no prompts, random prompts and information-gain prompts, from aliased start spots in the PJ block, with three to four participants at the final visit (D-0190). It runs in about 1 to 1.5 hours with one phone. The numbers it gives are descriptive: they size the main comparison of docs/09 §3.4 (20 spots, 3 conditions, 2 operators) and show whether people follow the prompts. They are not a test of C2.

## 1. Questions
1. Time to the correct floor: from the start of guidance to the first commitment on the spot's floor, per condition.
2. Integrity: commitments on a wrong floor (expected: none).
3. Compliance: the share of prompts lined up, skipped or left to time out, and how long lining up takes.
4. Effort: metres walked before the commitment.
5. Prompt latency on the phone, from the camera frame the prompt was chosen on to the prompt on screen (docs/10 P6.2: under 100 ms).

## 2. Participants and roles
- Three to four adults who do not know the PJ corridors well (D-0190), recruited by the team. No names or contact details go into any data; each person gets a random code such as P-7K2Q, written on the paper consent sheet only.
- Two team members run it. E1 sets up each trial, hands over the phone and gives the instruction. E2 fills in the trial sheet, keeps time and watches the way ahead for safety.

## 3. Start spots
Six spots for the trials (S1 to S6) and one more for practice (S0). A good spot (S11.9):
- stands on a corridor that looks like the one directly above or below it, so the server's answers name more than one floor there;
- shows a floor-deciding door plate (one whose text is not on every floor) from only one or two directions, so turning at random rarely finds one, while the right turn does;
- has nothing floor-deciding in view along the start direction;
- is safe to stand and turn in, and does not block a door or the stairs.

Candidates come from the map before the visit, through the phone's own visibility test:

```
cd apps/android && ./gradlew :replay:installDist
replay/build/install/replay/bin/replay spots MAP_BUNDLE_DIR > spots-candidates.jsonl
```

The first line holds the settings (`PilotSpotConfig`); each further line is a candidate with its node, floor, look-alike floors, the map headings from which a plate reads, a start heading with none, and `start_toward`, the neighbouring node in the start direction. Fewest plate directions come first. On site the team checks each chosen spot against the list above and writes `spots.json`:

```json
[
  {"id": "S1", "node": "F5-C-12", "floor": 5, "start_toward": "F5-C-11",
   "destination": "a room on the same floor, 20 to 40 m on", "note": "facing the stairwell end"}
]
```

## 4. Conditions
Set per trial in Developer, "Prompt pilot condition"; the guidance sheet then shows "Pilot P", "Pilot R" or "Pilot I" under the instruction.

| Letter | Condition | `DecisionConfig.prompt_policy` | What the person sees |
|---|---|---|---|
| P | No prompts | `NONE` | Walking guidance only, along the route start shared by the likely floors |
| R | Random prompts | `RANDOM` | A prompt at the same moments as I, in a direction drawn from the same eight actions |
| I | Information gain | `INFO_GAIN` | The prompt of docs/07 §4 |

Everything else stays at the defaults, including one prompt open at a time, the 10 s timeout and the 4 s gap after it (D-0192). Participants hear only that the app may ask them to point the camera somewhere.

## 5. Design
Within subjects. Every participant does S0 (practice, condition I, not analysed) and then S1 to S6 once each, in route order. The condition rotates so that each spot meets every condition and each condition gets eight trials over four people:

| Participant | S1 | S2 | S3 | S4 | S5 | S6 |
|---|---|---|---|---|---|---|
| 1st | P | R | I | P | R | I |
| 2nd | R | I | P | R | I | P |
| 3rd | I | P | R | I | P | R |
| 4th | P | R | I | P | R | I |

A person sees each spot once, so no one learns a spot's answer.

## 6. Procedure

**Before the visit (phone, laptop).**
- The current benchmark build is installed, and the phone has its device key and the current map (Home shows the building).
- Developer: "Save guidance event logs" on; "Record camera images during guidance" off; rehearsal off ("Use the server"); look-alike floor off.
- `tools/server-health.sh` passes on the server.
- The phone is charged above 80 % and cool; a power bank is in the bag.
- Printed: `spots.json` as a table, the rotation table above, blank trial sheets and consent sheets.

**Per participant.**
1. Read the consent text (§8) aloud or hand it over; on agreement, write the person's code on the consent sheet and have it signed. Nothing is recorded before that.
2. Practice at S0 with condition I: show the status chip, a prompt with its ring and tick, and "Skip".
3. Say: "Hold the phone up in front of you and follow what the screen says. If it asks you to point the camera somewhere, turn until you feel a tick and hold still. If it says walk, walk slowly. We stop when the screen shows the floor, or after a minute."

**Per trial.**
1. E1 sets the condition in Developer, opens Home, picks the spot's destination and starts guidance while standing on the spot facing `start_toward`, then hands the phone over facing the same way. E2 checks that the sheet shows the right "Pilot" letter.
2. The participant follows the app. E2 notes the start time.
3. The trial ends when the status chip shows a floor, or at 60 s; E1 taps End. E2 notes the end, any problem and the session time shown in the log name.
4. Between trials the phone stays in hand or in a pocket, never on a hot surface; if it warns about heat, pause.

**Trial sheet** (`trials.csv`, one row per trial):

```
trial,participant,spot,condition,log,notes
1,P-7K2Q,S1,P,pilot-SM-A566E-20261030-101502,
```

`log` is the stem of the session's files on the phone, `pilot-<model>-<UTC date>-<UTC time>`.

**After the visit.** `tools/pull-device-reports.sh` copies the logs to `$BELIEFNAV_DATA/device/<model>/`; the `pilot-*` files, `spots.json` and the trial sheet go to `$BELIEFNAV_DATA/experiments/E-11-nn/` with a registry row in `EXPERIMENTS.md`. Paper consent sheets stay with the team, apart from the data.

## 7. Measures and analysis
Per trial, from the phone's own files (`-events.jsonl`, `-trace.jsonl`, `-summary.json`):

```
cd server && uv run python -m beliefnav_eval.prompt_pilot --sheet trials.csv \
    --spots spots.json --logs DIR --out DIR --exp-id E-11-nn
```

- `ttc_s`: first decision committed to the spot's floor, from the session start; none within `trial_limit_s` (60 s) is a failure.
- `wrong_commit_ticks`, `first_wrong_s`: decisions committed to another floor.
- `prompts`, `aligned`, `dismissed`, `timed_out`, `align_s_median`: prompts shown and what became of each (the floor question's "Not sure" is not counted).
- `walked_m`: horizontal ARCore track until the commitment or the limit.
- `prompt_latency_ms_*`: from the guidance summary.
- `condition_mismatch`: the phone's logged `prompt_policy` differs from the sheet; such trials are reported and left out of the comparison.

`metrics.json` gives per condition the successes, the median time among successes and the median with failures counted as 60 s, prompts per trial, the lined-up and skipped shares, trials with a wrong commitment, the median walk and the worst prompt latency. With 24 trials the comparison stays descriptive: per-spot differences between conditions and their spread, which set the size of the main comparison.

## 8. Consent text (draft for approval)
The guide confirms whether the department needs an approval for this pilot before it runs (D-0028). Draft:

> **BeliefNav navigation pilot.** You are invited to try a navigation app on our phone in this building, for about 15 minutes. The app shows where to walk and may ask you to point the camera at a sign.
>
> While you use it, the phone sends camera frames to the project's computer on campus to work out where it is; the frames are used at once and not stored. The phone records what the app does and when the screen is touched: positions in the building map, times and the app's answers. It records no name, no face and no camera image. The record carries only a code such as P-7K2Q, which appears on this sheet and nowhere else.
>
> You can stop at any time without giving a reason, and you can ask us later to delete your record by quoting your code. The records are kept by the project team for this study and deleted when the project ends. Taking part has no effect on any marks or grades.
>
> I have read this and agree to take part. Code: ________ Signature: ________ Date: ________

## 9. What the data is and is not
- Kept: event logs with poses, server answers, decisions and taps; the guidance summary (frame rate, heat, prompt latency); the trial sheet and spot list. No images: the image switch stays off (PRIVACY.md).
- Not kept: query images (the server holds them in memory only, `CONTRIBUTING.md` rule 7), names, contact details.
