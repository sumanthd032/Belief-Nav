# Observed wayfinding session: observation sheet (S6.6, docs/15 Part 2)

Print one cover page per participant and one task page per task. Participants are 18 or older, new or rare visitors to the PJ block, and sign the consent form first. The observer walks 2 m behind and **does not help**, except for safety. No photos of people.

Transcribe each task page into one row of `observations.csv` (columns listed at the end) for the analysis script.

## Cover page

| Field | Record |
|---|---|
| Participant ID (P01, P02, ...) | |
| Date, observer | |
| Consent signed (Y/N) | |
| "How well do you know this building?" (1 to 5) | |
| Task order (for example T2, T1, T3) | |

**Floor-awareness probe.** Bring the participant to the look-alike spot chosen from the audit (Part 4) without saying the floor. Ask: "Which floor do you think you are on?" and "How sure are you, from 1 to 5?"

| Probe spot | True floor | Answer | Sure (1 to 5) |
|---|---|---|---|
| | | | |

## Task page (one per task)

Tasks: **T1** same-floor need, "You need drinking water." **T2** cross-floor named place, "Find [a real office on the other floor]." **T3** multi-option need, "You need to print one page."

| Field | Record |
|---|---|
| Participant ID, task, start location, start time | |
| Success (Y/N), time to destination (s) | |
| Wrong turns (count) | |
| Wrong-floor entries (count) | |
| Hesitations over 5 s (count) | |
| Help requests (count, from whom) | |
| Signs or landmarks used | |
| Signs misread or missing | |
| Route sketch on the printed floor plan (attach) | |
| Notable think-aloud quotes | |

**Post-task interview (5 min, after the last task):** What was hardest? What did you look at? What would have helped?

## `observations.csv` columns

`participant,task,familiarity,probe_true_floor,probe_answer,probe_sure,success,time_s,wrong_turns,wrong_floor_entries,hesitations,help_requests`

One row per task; the cover-page fields repeat on each row. `success` is Y or N.
