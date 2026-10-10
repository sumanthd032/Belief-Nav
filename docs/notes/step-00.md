# Step 0 teaching note: the repository and how we work

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain how the project is organised.*

## 1. What Step 0 built, and why it matters
Step 0 built no application code. It built the **working system** around the code: the repository, the documents that explain the project, a log of every decision, a sixteen-step plan, and tools that enforce our rules automatically. A research system with many parts (phone app, server, mapping pipeline, web tool, datasets, user study) falls apart without this. With it, anyone can open the repository, read `HANDOFF.md`, and know exactly where the work stands.

## 2. How it works

**Two repositories.**
- `Belief-Nav` (this one) is where everything is built. It holds the living specifications in `docs/specs/`.
- `BeliefNav-research` is the read-only archive: 181 research papers, literature notes, the novelty audit and the early CPU prototypes. Papers are large and copyrighted, so they stay out of the code repository (decision D-0017).

**The document set.** Each file answers one question:
| File | Question it answers |
|---|---|
| `PROJECT.md` | What is BeliefNav and why is it new? |
| `ARCHITECTURE.md` | How are the parts connected? |
| `STEPS.md` | In what order do we build it, and when is each step done? |
| `DECISIONS.md` | Why is it built this way? What changed, and when? |
| `HANDOFF.md` | Where are we right now, and what is next? |
| `UX.md` | What does the app look and sound like? |

**The decision log.** Every choice gets an entry `D-NNNN` with its context, the options, the choice, the reasons and the consequences. If an examiner asks "why ARCore and not your own SLAM?", the answer is entry D-0001.

**The step cycle.** Each step starts with `/step-start` (plan and questions for the team) and ends with `/step-close` (tests, report, review, this kind of note, summary). The review at the end of each step can change the later steps, so the plan adapts to what we learn.

**Rules enforced by tools.**
- A *pre-commit hook* (a script git runs before every commit) blocks em dashes, emoji, files over 2 MB and anything that looks like a password or API key.
- A *commit-msg hook* blocks commit messages that do not follow Conventional Commits, are longer than 72 characters, or contain co-author lines.
- *CI* (GitHub Actions) runs the same checks on GitHub for every push, so a rule cannot be skipped by accident.
- `tools/sysmon.sh` shows RAM, swap, disk and temperature before heavy work.

## 3. Key files to open
- `tools/check_text.py`: the style checker (about 150 lines of Python).
- `tools/hooks/pre-commit`, `tools/hooks/commit-msg`: the git hooks.
- `.github/workflows/ci.yml`: the CI job.
- `.claude/skills/step-start/SKILL.md`, `.claude/skills/step-close/SKILL.md`: the step cycle.
- `design/brand/build_logo.py`: draws the logo as vector shapes.

## 4. Worked example: a commit that gets blocked
```
$ git commit -m "added stuff"
commit-msg: subject must follow Conventional Commits, for example:
  feat(belief): add GMF spawn and merge (S2.4)
Got: added stuff
```
The fix is a proper message such as `docs(readme): add the repository front page`. The type (`docs`) says what kind of change it is, the scope (`readme`) says where, and the subject says what, in the imperative mood.

## 5. Likely examiner questions
- **What is BeliefNav in one sentence?** A phone app that guides you indoors from a need ("I need to print") to a place that satisfies it, keeping track of which floor you might be on and never showing a confident arrow when it could be wrong.
- **What is new about it?** Five contributions, C1 to C5 (`PROJECT.md §8`): a calibrated floor belief without a barometer, camera prompts chosen by information gain, instructions valid on every likely floor, need search with a statistical guarantee, and a real-building benchmark.
- **How do you keep the project reproducible?** Every decision is logged, every version and model hash is pinned in `versions.md`, every experiment is registered in `EXPERIMENTS.md`, and tests run automatically on every push.
- **Why a separate code repository?** The research library is large and copyrighted; the code repository stays small and fast to clone (D-0017).
- **How is the work divided into steps?** Sixteen steps; the first four need only a laptop and the phone; the GPU server joins at Step 5 (`STEPS.md`).

## 6. How to demonstrate Step 0
1. Open the repository on GitHub and show `README.md`, then `PROJECT.md`.
2. Open `DECISIONS.md` and pick one decision (D-0005, the multi-floor belief) to explain.
3. In a terminal, run `tools/sysmon.sh`, then try a commit with a bad message to show the hook blocking it.
4. Show the green CI runs under the Actions tab.

## 7. Words to know
| Word | Meaning |
|---|---|
| Repository (repo) | A project folder tracked by git, with its full history |
| Commit | One saved change in the history, with a message |
| Hook | A script git runs automatically at a certain moment (before a commit, for example) |
| CI | Continuous integration: automatic checks on every push |
| Conventional Commits | A message format: `type(scope): subject` |
| Spec | A specification document that defines what the system must do |
| ADR / decision record | A short record of one design decision and its reasons |
