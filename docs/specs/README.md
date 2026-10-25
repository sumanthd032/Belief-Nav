# Specification set

These documents define what BeliefNav must do and how. They are the reference for every step in `STEPS.md`. If code and a spec disagree, the spec wins, unless an accepted entry in `DECISIONS.md` says otherwise. When a decision changes a spec, the spec is edited in the same commit.

## How to cite
- `docs/NN §x` means section x of `docs/specs/NN-*.md`. Example: `docs/07 §3.5` is the commitment rule in the algorithms spec.
- Decisions are cited by ID: `D-0015` is entry D-0015 in `DECISIONS.md`.
- Task IDs such as `P1.4` come from `docs/10` (the task catalogue). `STEPS.md` says which step delivers each task.
- Paths that start with `research-papers/` or `feasibility-lab/` point to the research archive repository, `sumanthd032/BeliefNav-research` (private). It holds the paper library (PDFs), literature notes, the novelty audit and the CPU prototypes. Clone it next to this repository when you need them.

## Index

| No. | Document | What it answers |
|---|---|---|
| 02 | [Literature Survey](02-Literature-Survey.md) | What exists in visual localization, multi-floor aliasing, AR guidance, needs and conformal prediction |
| 03 | [Novelty and Contributions](03-Novelty-and-Contributions.md) | The five claims (C1 to C5), safe wording, what is never claimed |
| 04 | [Requirements (SRS)](04-Requirements-Specification-SRS.md) | Functional and non-functional requirements, use cases |
| 05 | [System Architecture (HLD)](05-System-Architecture-HLD.md) | Components, runtime flows, deployment, technology stack |
| 06 | [Detailed Design (LLD)](06-Detailed-Design-LLD.md) | Repository layout, data models, service pipelines, app threads, budgets |
| 07 | [Core Algorithms](07-Core-Algorithms-and-Formulations.md) | Frames, 4-DoF filter, multi-hypothesis belief, information gain, conformal sets, search, calibration |
| 08 | [Mapping Pipeline and Place Graph](08-Mapping-Pipeline-and-Place-Graph.md) | Scanning protocol, SfM, text anchors, place graph, nav graph, bundles |
| 09 | [Evaluation Plan](09-Evaluation-Plan.md) | Research questions, datasets, metrics, baselines, user study, statistics |
| 10 | [Task Catalogue](10-Implementation-Plan.md) | Task IDs (P0.1 to P10) with acceptance tests and gates |
| 11 | [System Requirements](11-System-Requirements-Hardware-Software.md) | GPU server, phone, laptop, network, evaluation kit |
| 12 | [Risk Register](12-Risk-Register.md) | Risks R1 to R25 with mitigations and fallbacks |
| 13 | [Publication Strategy](13-Publication-Strategy.md) | Venues, paper outline, timeline (not in the current plan, D-0219) |
| 15 | [Formative Study](15-Formative-Study-and-Survey-Instruments.md) | Survey, observation, interview and audit instruments |
| 16 | [Feasibility Assessment](16-Feasibility-Assessment.md) | Feasibility verdict and gates G1 to G4 |
| 17 | [Mobile Feasibility](17-Mobile-Android-Feasibility.md) | Phone-side findings H1 to H16 and device tests T1 to T10 |
| 18 | [Prompt Pilot Protocol](18-Prompt-Pilot-Protocol.md) | Spots, conditions, procedure, measures and consent of the S11.8 prompt pilot (not in the current plan, D-0219) |

The architecture decision records are in `DECISIONS.md` (entries D-0001 to D-0016 and later).
