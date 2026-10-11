# Step 3 teaching note: the need engine in simulation

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain how BeliefNav turns "I need to print my assignment" into a short list of places and a walking order, and why we can put a number on how often it fails.*

## 1. What Step 3 built, and why it matters
Step 3 built the server side of contribution C4, the need engine, and tested it on a synthetic version of the PJ block:
- a **need world**: the look-alike floors of Step 2 plus printers, a copy counter, water dispensers, benches, a charging station, first-aid kits, notice boards, opening hours, class timetables, and hidden outages (a printer that is broken for a while);
- a **model interface** with two backends: a deterministic stub for tests and simulation, and a small open model (Qwen2.5-0.5B-Instruct) on the laptop CPU;
- **retrieval**, **calibration**, **conformal sets** per need class, the **clarifying question** and the **help-desk fallback**;
- **cost-aware sets**, which prefer places that are cheap to walk to;
- the exact **visiting-order planner** (a dynamic program) and greedy baselines;
- **verification** at each place, with replanning and a one-tap check by the person;
- **Learn-then-Test certification** of the whole loop;
- the **API**: `/v1/need`, `/v1/verify`, `/healthz`, with the OpenAPI document in `schemas/`.

## 2. How it works

**Understand and find.** The model rewrites the need into affordances ("print", "photocopy"). Retrieval keeps the 40 places whose text is closest to the need and its affordances. Any room the need names ("CR 504", "Dr. Golf") is always kept.

**Score.** For each kept place the model answers one question: "Could this place satisfy the need when it is open and working? Yes or No." The probability of "Yes" is read from the model's token probabilities. A small logistic calibrator turns it, with the retrieval similarity and the affordance overlap, into `s_tilde`, a calibrated chance that the place is the right *kind* of place.

**Time.** Opening hours, timetables and recent verification reports give the availability `a`. A lecture in CR 504 makes `a = 0` for "a free classroom"; a "printer broken" report lowers `a` and then fades back to normal with a half-life fitted on data. The satisfaction probability is `p = s_tilde x a`.

**The set.** A conformal threshold, fitted per need class on held-out needs, keeps every place with `1 - p` below it. The guarantee: with probability at least `1 - alpha`, the set holds *at least one* place that satisfies the need. One good place is enough for a need. If the set is larger than six, the app asks one question ("Which floor would suit you?"); if it is empty, it sends the person to the department office (the help desk).

**Named rooms** are not guessed: "take me to LAB 3" means one of the three LAB 3 rooms on floors 4 to 6, visited nearest first, and the person reads the door plate.

**Cost-aware sets (our addition).** Standard conformal sets are as small as possible. We score `p - lambda x distance / 50 m` instead, fit a threshold for each lambda on one calibration split, and pick the lambda with the least expected walking on another. Coverage stays guaranteed for each lambda.

**The walking order.** Given the set, the dynamic program finds the visiting order with the least *expected* walking, allowing the person to give up and go to the help desk when the rest is far and unlikely. It is exact, checked against brute force for every case up to 8 places.

**Verification.** At each place the phone checks (for now, by reading signs such as CLOSED). A "yes" ends the search; a clear "no" fails the place and the plan continues; a doubtful "no" is settled by a one-tap question to the person.

**Certification.** Learn-then-Test replays calibration needs through the whole loop for a grid of settings (lambda, set level, verifier threshold) and certifies those whose rate of bad outcomes (ending at a wrong place, or giving up although a good place existed) is at most 15%, with 90% confidence.

**Key files to open.**
| Topic | File |
|---|---|
| Need world and needs | `server/sim/src/beliefnav_sim/need_world.py` |
| Model interface, stub, CPU model | `server/need/src/beliefnav_need/{model,stub,hf}.py`, prompts in `prompts/` |
| Retrieval and embedders | `server/need/src/beliefnav_need/{retrieval,embed}.py` |
| Calibration, classes, conformal, question | `server/need/src/beliefnav_need/{calibrate,classify,conformal,clarify}.py` |
| Availability and the report cache | `server/need/src/beliefnav_need/availability.py` |
| Costs, sets and the DP | `server/need/src/beliefnav_need/{distances,search,planner}.py` |
| Verification and certification | `server/need/src/beliefnav_need/{verify,certify}.py` |
| Service and API | `server/need/src/beliefnav_need/service.py`, `server/api/src/beliefnav_api/app.py` |
| Evaluation | `server/eval/src/beliefnav_eval/step3.py`, report `server/eval/reports/step03.md` |

## 3. Worked example with real numbers
In the simulation (the double-loop floors of D-0061), 24,000 synthetic needs were split ten times at random. At alpha = 0.1 (a 90% promise), the share of test needs whose set contained a satisfying place was **0.910** for basic needs, **0.914** for academic and admin, **0.921** for comfort, and **0.966** for medical and urgent. The first three lie inside the required band of 0.88 to 0.95. Medical is above it: the first-aid kits all have an availability prior of 0.95, so many needs share one score, and a threshold cannot cut between equal scores. That error is on the safe side. The median set held **3** places; one need in four got a clarifying question.

Walking: with lambda chosen on held-out needs (0.25 or 0.5), the average walk to a satisfying place fell from **58 m to 48 m** (16 to 17% less in all five splits) at about the same coverage, at the price of more clarifying questions (31 to 46% of needs against 25%). The exact walking order was 1.4 to 2.3% shorter than the best greedy rule.

Certification: with alpha_out = 0.15, 79 to 98 of 120 settings were certified in each split, and **every one** of them kept its bad-outcome rate at or below 0.15 on fresh needs (worst 0.144).

What did **not** hold: when the test needs used phrasings never seen in calibration, coverage fell to 0.74 to 0.90 and only 31 of 75 certified settings held. Conformal guarantees assume calibration needs look like real needs. This is why NeedQA (Step 13) must collect many phrasings from many people, and why calibration must be redone when the model or the prompt changes.

## 4. Likely examiner questions
- **Why a set of places and not the single best one?** A model can be wrong. The set comes with a guarantee: with 90% probability it holds a place that works. One good place is enough for a need.
- **Is the conformal method yours?** No. The "at least one acceptable option" construction is standard (KnowNo, CoRL 2023). Our addition is scoring sets by the expected *walking* cost of searching them (cost-aware sets) and certifying the whole loop including verification.
- **What does the 90% depend on?** On calibration needs being like real needs (exchangeability). Our template-shift experiment shows what happens when they are not.
- **Why not let the language model read the opening hours?** Time is exact data. Hours, timetables and outage reports enter through `a`, so a small model never has to compare clock times (D-0053).
- **How do you pick the walking order?** A dynamic program over which places have been visited. It is exact, about 9 ms for 12 places, and checked against brute force up to 8.
- **What if the printer is broken?** The verifier says no, the place is failed, and the plan continues to the next place. The report stays in a cache and fades back to normal with a half-life fitted on data (1.5 h in the simulation).
- **Does it run on a laptop?** The whole pipeline runs with the stub. The small open model runs too, but slowly: about 20 s per need on four CPU threads, and it ranks places less well than the stub (AUROC 0.75 against 0.98, E-03-06). The server GPU and a larger model come in Step 5.

## 5. How to run and demonstrate it
```
cd server && uv run pytest                                  # all Python tests
../tools/thermal-guard.sh uv run python -m beliefnav_eval.step3   # E-03-01 to E-03-05, about 40 minutes
uv sync --group llm                                         # optional: PyTorch CPU and transformers
HF_HUB_OFFLINE=1 uv run --group llm python -m beliefnav_eval.step3_llm   # E-03-06
```
For a review: open `server/eval/reports/step03.md` and the figures `step03_coverage.png` and `step03_tradeoff.png`. To show the API, run the contract tests (`uv run pytest api/tests -v`): they send a need, get a clarifying question for "Which classroom is free now?" on a Saturday evening, answer it, and see the help-desk fallback for "Where is the xerox?" on a Sunday night.

## 6. Words to know
| Word | Meaning |
|---|---|
| Need class | Basic, academic and admin, medical and urgent, or comfort; each gets its own threshold |
| Conformal set | The places kept by a threshold fitted on held-out needs, with a coverage guarantee |
| Coverage | Share of needs whose set holds at least one place that satisfies them |
| alpha | The allowed miss rate of the set (0.1 means 90% coverage) |
| Mondrian | Calibrating each class separately |
| PAC threshold | A slightly stricter threshold that holds for this particular calibration set with 90% confidence |
| Availability `a` | Chance the place is open, free and working now |
| Cost-aware set | A set scored by probability minus a walking penalty, lambda per 50 m |
| Learn-then-Test | A test that certifies settings whose risk is below a target, with error control over the whole grid |
| Bad outcome | Ending at a place that does not work, or giving up while a good place existed |
| Exchangeable | Calibration and real needs come from the same process, in any order |
