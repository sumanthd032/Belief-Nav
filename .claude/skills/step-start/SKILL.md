---
name: step-start
description: Start a BeliefNav implementation step. Reads the plan and the handoff, checks the machine, then presents the plan and every question for the team before any work begins. Use when the user says "start step N", "begin step N" or runs /step-start N.
argument-hint: <step number>
---

# Start Step $ARGUMENTS

Follow these stages in order. Do not write code or install anything until stage 5 is done.

## 1. Read
- `HANDOFF.md` (status, open questions, next action).
- The **Step $ARGUMENTS** section of `STEPS.md`, including the review notes of the previous step.
- The latest step report and any `Proposed` entries in `DECISIONS.md`.
- The specs the step cites (`docs/NN §x`), only the sections needed.

## 2. Check preconditions
- The previous step is closed on the status board in `STEPS.md`. If not, stop and ask the team whether to close it first or to start anyway (and record the answer).
- `git status` is clean, the branch is `main`, and `git config core.hooksPath` prints `tools/hooks` (otherwise run `tools/install-hooks.sh`).
- Run `tools/sysmon.sh`. Note free RAM, swap, disk and temperature. If a warning appears, report it before proposing heavy work.
- Check that the machine is the one the step needs (laptop, phone, GPU server).

## 3. Prepare the plan
Write a short plan for the team, in plain words:
- The goal of the step in two sentences.
- The sub-tasks in order, each with what it produces.
- **What will change on the system:** software to install (name, version, approximate size, where), folders created, services started, anything outside the repository.
- Expected commits (roughly one per sub-task).
- Risks and the fallback for each.
- What "done" means (the acceptance tests).

## 4. Ask every question
- List everything you need from the team: decisions that are theirs, API keys or tokens (say why and where they will be stored), files, machine access, building time, people.
- Use `AskUserQuestion` for choices with clear options (recommended option first, marked "(Recommended)"). Put free-form needs in the message.
- Never assume an answer. If something is unknown, ask.

## 5. Record and begin
After the team answers:
- Add one `DECISIONS.md` entry for each decision taken (and update the index table).
- Mark the step `In progress` with today's date on the status board in `STEPS.md`.
- Update `HANDOFF.md` (current step, decisions, next sub-task).
- Commit: `docs(steps): start Step $ARGUMENTS`.
- Begin the first sub-task. From here on, commit after every finished sub-task and do not pause again until the step closes, unless a decision is genuinely the team's.
