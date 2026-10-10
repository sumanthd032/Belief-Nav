---
name: step-close
description: Close a BeliefNav implementation step. Runs the acceptance tests, writes the step report and the review in DECISIONS.md and STEPS.md, updates the handoff, commits, pushes and gives the team a complete summary. Use when the user says "close step N", "finish step N" or runs /step-close N.
argument-hint: <step number>
---

# Close Step $ARGUMENTS

## 1. Verify
- Run every acceptance test listed for Step $ARGUMENTS in `STEPS.md` (and the matching `docs/10` tasks). Keep the commands and their output.
- Run `python3 tools/check_text.py --all` and every test suite that exists (`server`: `uv run pytest`; `apps/android`: `./gradlew test`; `apps/map-studio`: `npm test`).
- Check CI on GitHub: `gh run list --limit 5`.
- If any acceptance test fails, **do not close the step**. Report what failed, why, and the options, and ask the team.

## 2. Capture the state
- `tools/sysmon.sh` (laptop, and the server if the step used it).
- Versions installed during the step are in `versions.md`; components added are in `THIRD_PARTY.md`; experiments run are in `EXPERIMENTS.md`.
- `git log --oneline` for the step's commits.

## 3. Write the step report
Add a `Step report` entry to `DECISIONS.md` using the template at the top of that file, and add it to the index. Fill every field:
- **Planned versus done**, sub-task by sub-task, including anything skipped and why.
- **What was built**, with file paths and short commit hashes.
- **Tests and results**, with numbers and experiment IDs.
- **Problems met and how they were solved.**
- **System state** (sysmon summary, disk, installed software).
- **Decisions taken during the step** (links).
- **Review and analysis**: what we learned and what it changes later.
- **Open questions for the team.**

## 4. Write the teaching note (D-0032)
Create `docs/notes/step-NN.md` (two-digit step number) for the four team members, in plain words:
1. What this step built and why it matters for BeliefNav.
2. How it works, explained without code first, then mapped to the key files (paths) to open.
3. One worked example with real numbers from the tests.
4. Likely examiner questions, each with a short answer.
5. How to run it and how to demonstrate it in a review.
6. Words to know (short glossary).

## 5. Review and adapt the plan
- Fill in the **Review and adapt** section of Step $ARGUMENTS in `STEPS.md` (answer its questions; link the report).
- If the review changes later steps, edit those steps now and add a `Plan change` entry for each change.
- Update the status board: `Done`, close date, report ID.

## 6. Hand off
- Update `HANDOFF.md`: status, what the next step is, open questions, any machine facts learned.
- Update `CLAUDE.md` if a lasting fact changed (machines, commands).
- Commit: `docs(steps): close Step $ARGUMENTS` (the teaching note can be its own `docs(notes): ...` commit). Push to `origin main`.

## 7. Summarize for the team
Give a complete summary in plain words. Include:
1. What was built and why, in a few sentences.
2. Everything done on the system: installs (with sizes and locations), files and folders created, services, settings changed, commits and pushes.
3. Test results and key numbers.
4. Decisions taken (and which ones Claude chose as technical defaults).
5. Problems and how they were solved.
6. System state now.
7. What the review changed in the plan.
8. What the next step needs from the team.

Then stop and wait for the team before starting the next step.
