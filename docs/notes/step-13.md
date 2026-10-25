# Step 13 teaching note: the offline evaluation

For the four of us, to read before a review or the viva. Decisions are cited as D-NNNN (`DECISIONS.md`); the step report is D-0215, the plan change after it D-0216, the experiments are E-13-01 to E-13-07 (`EXPERIMENTS.md`).

## 1. What Step 13 built, and why it matters

A paper is judged on its evidence. Each claim (C1 to C4, `docs/03`) needs a table that compares our system with something simpler, on the same data, with numbers anyone can regenerate. Step 13 built that evidence from the recordings we already have on the server: the floor 5 and 6 scans, the held-out walks of the campus day, the live reports and the checked PJ needs.

The step's main product is one command, `python -m beliefnav_eval.tables`, that rebuilds every offline table of `docs/09` from logs. That is acceptance test P8.3. When the final visit adds new logs, the same command gives the new tables, with no hand editing.

The step was cut down on purpose (D-0214): the released datasets (claim C5: survey-grade ground truth, NeedQA, packaging) need building days, many people and a permission, so the paper claims C1 to C4 only.

## 2. How it works

**In words.** The harness has seven parts. Each part runs one experiment from saved data and writes a JSON file, then a renderer turns the JSON into a Markdown table. All tables land in one file, `tables.md`.

1. **RQ1, localization against baselines.** The same 129 held-out floor 5 photos are localized by four systems. B-classic is the classic recipe (NetVLAD retrieval, SuperPoint features). B-hloc is today's common practice (SALAD retrieval, SuperPoint). Ours-SH and Ours-MH are our server pipeline with one or several hypotheses. To be fair, each system gets a map built the same way from the same camera poses, so only the pipeline differs. Our pipeline on the published map is added as a separate row.
2. **RQ2, belief ablations.** The phone's own belief engine (the Kotlin code, D-0023) replays the campus recordings with their server answers. Then it replays them again with one part switched off at a time: no multi-hypothesis, no gravity gate, no map matching, no `p_D`, no text, no Wi-Fi, no motion events. Each run gives misleading and wrong-floor rates, availability, and time to a correct commit.
3. **RQ3, camera prompts in simulation.** The simulated building of Step 2 with today's engine: a simulated person follows information-gain prompts, turns in a random direction, or ignores prompts. The field version is the prompt pilot at the final visit (`docs/18`).
4. **RQ4, need search.** The checked PJ needs (E-12-04) are scored once by the served model. Then simple baselines (keyword match, embedding nearest neighbour, the model's top 1 and top 3) and our conformal set are compared on coverage. Visiting orders (our DP, nearest first, most probable first, best probability-to-distance ratio, model's top 1 then the help desk) are compared on metres walked.
5. **S13.5, integrity.** The campus recordings run through the belief with and without its multi-cue parts, and wrong floor and wrong place are reported apart (D-0109).
6. **S13.6, costs.** Latency per stage and bytes per query from the live reports, battery from the T1 run, and a load test: 1, 4 and 8 simulated phones send real photos to the live server at once.
7. **Failures.** 50 failed queries were shown as contact sheets and their causes coded (by Claude, not by people, which the paper must say).

**Files to open.**

| What | File |
|---|---|
| The one command, every renderer | `server/eval/src/beliefnav_eval/tables.py` |
| RQ1 baselines and the fair maps | `server/eval/src/beliefnav_eval/rq1.py`, `netvlad.py`, `model_bench.py` |
| RQ2 belief ablations on field data | `server/eval/src/beliefnav_eval/rq2.py` (ablations from `step2.py`) |
| RQ3 prompt policies in simulation | `server/eval/src/beliefnav_eval/rq3.py` |
| RQ4 need baselines and visiting orders | `server/eval/src/beliefnav_eval/rq4.py`, `pj_need_eval.py` |
| Integrity and calibration transfer | `server/eval/src/beliefnav_eval/s13_5.py`, `integrity.py` |
| Costs and the load test | `server/eval/src/beliefnav_eval/s13_6.py` |
| Tests | `server/eval/tests/test_tables.py` |

## 3. Worked example with real numbers

**How many phones can one server serve?** The load test (E-13-06) found that the GPU answers 7.8 queries a second, whether 1, 4 or 8 phones send at once; more phones only make each answer wait longer (p50 126, 507 and 998 ms).

- A phone that has committed to its position queries about once every 8 s, so one GPU keeps up with 7.8 x 8 = 62 such phones, "about 60".
- A phone still finding its position queries every 1.5 s, so 7.8 x 1.5 = 11.7, "about 12" at once.

**How sure is "no wrong floor"?** In the field replays the belief committed on 1,246 ticks and none was on the wrong floor (E-11-05). Zero errors does not mean a zero rate. The 95% Wilson upper bound for 0 of n is z^2 / (n + z^2) with z = 1.96: 3.84 / (1,246 + 3.84) = 0.31%. So we say "at most 0.31% at 95% confidence".

**Coverage against its target.** At alpha 0.1, a conformal set should contain a satisfying place for about 90% of needs; NFR-COV-01 accepts 88 to 95%. Ours reaches 84.4%, with 6.4 places a set, because its thresholds were fitted on the simulated building, not on PJ. That is below target, so the paper reports it as it is and does not claim coverage on PJ until a refit.

## 4. Likely examiner questions

- *Are the baselines fair?* Yes on the inputs: same photos, same truth, and maps built the same way from the same poses for every pipeline. What differs is the pipeline: the baselines have no gravity check and no place clustering.
- *Your recall is about the same as B-hloc (48.1% against 47.3%). So what is the gain?* Ours placed none of the photos in the wrong spot, against 14.1% for B-classic and 2.9% for B-hloc, and it is 4 to 14 times faster. For AR, a wrong answer is worse than no answer. On the published map, whose reconstruction is denser, ours reaches 93.8%.
- *Why do the text, Wi-Fi and motion ablations change nothing?* The campus recordings carry no such events, so switching them off changes nothing. The table says so. Those cues are tested in simulation (E-02-03) until the final visit's guidance logs arrive.
- *Prompts do not make anything faster in simulation. Why keep C2?* In simulation the look-alikes are resolved by the first few answers, so there is no time to save. What the simulation does show is that information-gain prompts mislead far less often than random ones (0.07% against 0.34%). The time question is for the field pilot and the user study; until then we word C2 as keeping integrity, not as saving time.
- *Why does the DP visiting order lose to best ratio (89 against 85 m)?* The DP minimises the expected walk under the model's probabilities, and on PJ those probabilities are miscalibrated (ECE 0.074). With wrong inputs the optimal plan is not optimal in reality. We report it as a negative result.
- *Can you show calibration on a floor the model never saw?* Not yet. Map truth has no floor 6 frames, and floor 6 is not rescanned at the final visit, so the floor 5 to floor 6 transfer is a stated limit (D-0216).
- *Who decided the failure causes?* Claude coded them from images. That is not a human annotation, and the paper says so.
- *Why no released dataset?* It needs survey equipment, dozens of writers and annotators, and the college's permission. The team dropped claim C5 (D-0214).

## 5. How to run it and demonstrate it

On the server, from `server/`:

```
~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env --group gpu \
  python -m beliefnav_eval.tables --out ~/bn-data/experiments/tables --reuse
```

With `--reuse` it only renders the saved results, in a few seconds, so it is safe in a review. Open `~/bn-data/experiments/tables/tables.md` to show every table. Without `--reuse` it reruns every experiment: RQ1 needs the GPU, and RQ4 needs the vLLM service running. `--only rq1,rq4` picks tables. The load test runs only with `python -m beliefnav_eval.s13_6 --load`, and only when nobody is using the app.

On the laptop, the logic is covered by the tests: `cd server && uv run pytest eval/tests/test_tables.py -v`.

## 6. Words to know

- **Ablation:** switching off one part of a system to see what that part contributes.
- **Baseline:** a simpler, known method that we compare against.
- **Misleading:** the belief is committed (the AR route is shown) and the position is wrong.
- **Availability:** the share of time the belief is committed, so the AR route can be shown.
- **Integrity-availability curve:** misleading rate against availability as the commit threshold moves; a better system gives fewer errors at the same availability.
- **Bootstrap interval:** a confidence interval found by resampling whole sessions many times (2,000 here).
- **Coverage:** the share of needs whose set holds at least one place that satisfies them.
- **Conformal set:** a set of candidate places sized so that coverage is guaranteed at a chosen level, 1 minus alpha.
- **Help desk:** the fallback when the search fails; on PJ, the ISE office (D-0206).
- **P8.3:** the acceptance test of this step: every table generated from logs.
