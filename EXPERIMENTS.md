# Experiment registry

Every experiment, benchmark, device test and field trial gets one row here and a folder of raw outputs under `$BELIEFNAV_DATA/experiments/<id>/` on the machine that ran it. The paper's numbers must all trace back to rows in this table (`docs/04` NFR-REPRO-01).

## Rules
1. **ID format:** `E-<step>-<nn>`, for example `E-02-03` is the third experiment of Step 2. IDs are never reused.
2. **Every run logs:** git commit, full config (and its hash), map version (if any), model hashes, prompt-template version, calibrator versions, data split, machine, and the exact command.
3. **Raw outputs stay out of git.** The folder holds `run.json` (everything in rule 2), the metrics, plots and logs. Only small summaries are committed (under `server/eval/reports/` or the step's report).
4. **Negative and surprising results are recorded too**, with a sentence on what they mean.
5. **Simulated results are labelled as simulated** in the Data column.
6. A result that changes a plan or a parameter policy gets a `DECISIONS.md` entry, linked in the Notes column.

## Folder layout for one experiment
```
$BELIEFNAV_DATA/experiments/E-02-03/
  run.json        # commit, config + hash, versions, machine, command, start and end time
  metrics.json    # every number reported
  plots/          # figures
  logs/           # stdout, stderr, event logs or traces
  README.md       # one paragraph: question, setup, result, meaning
```

## Registry

| ID | Date | Step | Question | Data | Command or entry point | Key result | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| E-02-01 | 2026-10-11 | 2 | How much does the server's reported fix covariance need inflating? | Simulated (100 PJ worst-case sessions on the double-loop floors, 2,121 correct fixes) | `uv run python -m beliefnav_eval.step2` | Mean NEES 10.03 for 4 DoF; inflation 2.51 brings it to 3.99 (interval 3.88 to 4.12) | Done | Rerun on the double-loop floors (D-0062); straight-corridor results in D-0051 |
| E-02-02 | 2026-10-11 | 2 | Integrity against availability, against trusting the best fix and a single-hypothesis tracker | Simulated (150 test sessions per case, worst and mild) | same | tau 0.97: misleading 0.14% (CI 0.09 to 0.23%) at 66.3% availability; best fix 26.0%; single hypothesis 11.0%; median TTC 3.0 s. Straight corridor: 0.26% at 75.4%, 29.2%, 21.4% | Done | D-0049, D-0050, D-0063 |
| E-02-03 | 2026-10-11 | 2 | What does each cue contribute? | Simulated (same 150 worst-case sessions) | same | Wi-Fi off raises misleading to 0.21%; constant p_D 0.10% and no map matching 0.09% (slightly better, as before); text, motion and floor answer change little in passive sessions; one hypothesis 11.0% | Done | D-0063 |
| E-02-04 | 2026-10-11 | 2 | Can Learn-then-Test certify tau_commit for a 1% misleading rate? | Simulated (600 calibration sessions per case) | same | tau 0.99 certified in both cases (fresh misleading 0.05%, upper bound 0.11%, availability 62.7%). Straight corridor: only tau 0.999 | Done | D-0063 |
| E-02-05 | 2026-10-11 | 2 | Do information-gain prompts shorten time to correct commit, against passive and random prompts? | Simulated closed loop (80 scenarios x 3 policies, Wi-Fi off and on, tau 0.97) | same | No: median TTC 3.6 s for IG and random, 3.0 to 3.3 s passive; IG prompts mislead more (0.24 to 0.34% against 0.17%); about 5 prompts per session | Done (negative) | D-0051, D-0063 |
| E-02-06 | 2026-10-11 | 2 | How often is a robust common prefix available while the belief is ambiguous? | Simulated (150 worst-case sessions, prompts off) | same | 46.5% of uncommitted ticks carry a usable prefix of at least 4 m (straight corridor: 49.9%) | Done | |
| E-03-01 | 2026-10-11 | 3 | Does coverage per need class stay in the NFR-COV-01 band, with exchangeable data and under a phrasing (template) shift? | Simulated (24,000 synthetic needs on the double-loop floors, stub model, 10 random splits per protocol) | `uv run python -m beliefnav_eval.step3` | Exchangeable: mean coverage in band for 11 of 12 class and alpha cells (0.910 to 0.921 at alpha 0.1); medical at alpha 0.1 over-covers (0.966) because availability priors tie many scores. Template shift: 0.74 to 0.90 at alpha 0.1, sd up to 0.35 | Done | D-0057, D-0063 |
| E-03-02 | 2026-10-11 | 3 | How large are the sets, how often is a question asked, how often is the set empty? | Same | same | Alpha 0.1, exchangeable: median size 3.0 (NFR-COV-02 met), mean 5.0, question 24.9%, empty 7.2%. Alpha 0.05: median 8.4, question 54% (needs the retriever misses push the threshold up). Template shift at 0.1: median 4.4 | Done | D-0063 |
| E-03-03 | 2026-10-11 | 3 | Do cost-aware sets shorten walking at equal coverage, and does the DP beat greedy orders? | Simulated closed loop (5 exchangeable splits, alpha 0.1) | same | Lambda* 0.25 to 0.5; realised walking 58 m to 48 m (15.7 to 17.4% less, all 5 splits) at coverage 0.908 to 0.925 for both; questions 31 to 46% against 25%. DP 1.4 to 2.3% shorter than the best greedy rule | Done | D-0063 |
| E-03-04 | 2026-10-11 | 3 | Do Learn-then-Test certified settings of (lambda, level, tau_v) hold on fresh needs? | Simulated closed loop (3 exchangeable splits, 1 template-shift split, 120 settings) | same | Exchangeable: 79 to 98 settings certified, all hold (max fresh risk 0.144 against 0.15). Template shift: 31 of 75 hold (max 0.204) | Done | Certification needs exchangeable phrasing (NeedQA, D-0060) |
| E-03-05 | 2026-10-11 | 3 | Are the need scores calibrated? | Simulated (195,680 test pairs) | same | ECE 0.021 for s_tilde against kind of place, 0.010 for p against satisfying now | Done | |
| E-03-06 | 2026-10-11 | 3 | Does the pipeline run with small open models on the laptop CPU, and how do they compare with the stub? | 36 synthetic test-template needs, 360 (need, place) pairs | `HF_HUB_OFFLINE=1 uv run --group llm python -m beliefnav_eval.step3_llm` | Qwen2.5-0.5B-Instruct: AUROC 0.746 (stub 0.979, whose lexicon was written for this world), top candidate relevant 72%; E5-small recall at 40 83% (hashing 92%); about 20 s per need on 4 CPU threads, so NFR-LAT-02 needs the server GPU | Done | `server/eval/reports/step03_llm.md`; model choice is Step 5 |
| E-04-01 | 2026-10-11 | 4 | What camera modes, depth support and frame timing does ARCore give on the A56? | Galaxy A56, ARCore 1.56, a room at home | Diagnostics, Save capability report (benchmark build); `tools/pull-device-reports.sh` | 3 back-camera modes, all 30 fps with a 1920x1080 texture; CPU image 640x480, 1280x720 or 1920x1080 (R1 does not bite). Depth supported, no EIS. 30.0 fps, tracking 100%. ARCore timestamps are 376,183 s ahead of System.nanoTime(), so docs/06 6.3's clock assumption fails on this phone. Thermal SEVERE (skin 45 C) after 20 min of camera use while charging | Done | Boot-clock lag to confirm in T4 (S4.8) |
| E-04-02 | 2026-10-11 | 4 | T2: are routine VGA encode and high-resolution readback fast enough without dropping frames? | Galaxy A56, 1920x1080 CPU image mode | Diagnostics, Run capture test (T2) (benchmark build) | Pass on all five criteria: routine convert plus encode p95 19.4 ms (limit 20), readback GL time p95 14.0 ms (limit 30), 0 dropped frames, readback upright (correlation 0.9999998), texture intrinsics logged. CPU image timestamp is 2.9 ms before the frame timestamp. Debug build: routine p95 40 ms (fail) | Done | Pairing uses frame timestamps; timing tests use the benchmark build |
| E-04-03 | 2026-10-11 | 4 | T4: which clock do ARCore frame times use, and what residual remains against the IMU? | Galaxy A56, hand-held capture session `20261011T133511Z-SM-A566E` (1:44, 3,066 tracked frames, 26,011 gyro samples, peak 3.3 rad/s) | `uv run python -m beliefnav_eval.t4_clock --session SESSION_FOLDER` | Boot clock (ARCore time minus boot clock at the GL thread: median -226 ms); gyro against ARCore rotation residual 0.17 ms, correlation 0.996: pass (limit 5 ms) | Done | D-0071; `server/eval/reports/step04_t4.md` |
