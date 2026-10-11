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
| E-02-01 | 2026-10-11 | 2 | How much does the server's reported fix covariance need inflating? | Simulated (100 PJ worst-case sessions, 1,708 correct fixes) | `uv run python -m beliefnav_eval.step2` | Mean NEES 10.06 for 4 DoF; inflation 2.52 brings it to 3.99 (interval 3.87 to 4.14) | Done | `server/eval/reports/step02.md` |
| E-02-02 | 2026-10-11 | 2 | Integrity against availability, against trusting the best fix and a single-hypothesis tracker | Simulated (150 test sessions per case, worst and mild) | same | tau 0.97: misleading 0.26% (CI 0.18 to 0.37%) at 75.4% availability; best fix 29.2%; single hypothesis 21.4%; median TTC 4.7 s. Worst and mild identical in passive logs (routine VGA frames rarely read plates) | Done | D-0049, D-0050 |
| E-02-03 | 2026-10-11 | 2 | What does each cue contribute? | Simulated (same 150 worst-case sessions) | same | Wi-Fi off doubles misleading (0.48%); text, motion, map matching, floor answer change nothing in passive sessions; constant p_D does *better* (0.09% at 77.8%); one hypothesis 21.4% | Done | Review of Step 2 (D-0051) |
| E-02-04 | 2026-10-11 | 2 | Can Learn-then-Test certify tau_commit for a 1% misleading rate? | Simulated (600 calibration sessions per case) | same | Only tau 0.999 certified (p = 0.042); 0.995 fails (p = 0.139). Per-session Hoeffding-Bentkus bounds need more sessions; tau 0.999 leaves 5% availability | Done (negative) | D-0051 |
| E-02-05 | 2026-10-11 | 2 | Do information-gain prompts shorten time to correct commit, against passive and random prompts? | Simulated closed loop (80 scenarios x 3 policies, Wi-Fi off and on, tau 0.97) | same | No: median TTC about 5.4 s for all three; IG prompts mislead more (0.7%) than random (0.14%) or passive (0.3 to 0.5%), from floor-digit misreads of the plates they aim at | Done (negative) | D-0051 |
| E-02-06 | 2026-10-11 | 2 | How often is a robust common prefix available while the belief is ambiguous? | Simulated (150 worst-case sessions, prompts off) | same | 49.9% of uncommitted ticks carry a usable prefix of at least 4 m | Done | |
| E-03-01 | 2026-10-11 | 3 | Does coverage per need class stay in the NFR-COV-01 band, with exchangeable data and under a phrasing (template) shift? | Simulated (24,000 synthetic needs, stub model, 10 random splits per protocol) | `uv run python -m beliefnav_eval.step3` | Exchangeable: mean coverage in band for 11 of 12 class and alpha cells (0.910 to 0.921 at alpha 0.1); medical at alpha 0.1 over-covers (0.966) because availability priors put many scores at one value. Template shift: 0.75 to 0.89 at alpha 0.1, sd up to 0.26 | Done | D-0057 |
| E-03-02 | 2026-10-11 | 3 | How large are the sets, how often is a question asked, how often is the set empty? | Same | same | Alpha 0.1, exchangeable: median size 3.0 (NFR-COV-02 met), mean 5.0, question 24.8%, empty 7.1%. Template shift: median 3.6 | Done | |
| E-03-03 | 2026-10-11 | 3 | Do cost-aware sets shorten walking at equal coverage, and does the DP beat greedy orders? | Simulated closed loop (5 exchangeable splits, alpha 0.1) | same | Lambda* 0.25 to 0.5; realised walking 42.2 m to 36.5 m (11.8 to 14.1% less, all 5 splits), coverage 0.908 to 0.922 for both; questions 30% against 25%. DP 1.8 to 3.0% shorter than the best greedy rule | Done | |
| E-03-04 | 2026-10-11 | 3 | Do Learn-then-Test certified settings of (lambda, level, tau_v) hold on fresh needs? | Simulated closed loop (3 exchangeable splits, 1 template-shift split, 120 settings) | same | Exchangeable: 60 to 78 settings certified, all hold (max fresh risk 0.145 against 0.15). Template shift: 16 of 58 hold (max 0.194) | Done | Certification needs exchangeable phrasing (NeedQA, Step 13) |
| E-03-05 | 2026-10-11 | 3 | Are the need scores calibrated? | Simulated (195,680 test pairs) | same | ECE 0.027 for s_tilde against kind of place, 0.013 for p against satisfying now | Done | |
| E-03-06 | 2026-10-11 | 3 | Does the pipeline run with small open models on the laptop CPU, and how do they compare with the stub? | 36 synthetic test-template needs, 360 (need, place) pairs | `HF_HUB_OFFLINE=1 uv run --group llm python -m beliefnav_eval.step3_llm` | Qwen2.5-0.5B-Instruct: AUROC 0.709 (stub 0.979, whose lexicon was written for this world), top candidate relevant 64%; E5-small recall at 40 83% (hashing 94%); about 21 s per need on 4 CPU threads, so NFR-LAT-02 needs the server GPU | Done | `server/eval/reports/step03_llm.md`; model choice is Step 5 |
