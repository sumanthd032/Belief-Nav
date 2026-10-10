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
