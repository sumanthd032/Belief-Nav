# 13: Publication Strategy (Venues, Timeline, Paper Plans)

**Status.** Not in the current plan (D-0219): no paper venue is chosen. This document is kept as the reference for a later paper.

## 1. Recommendation

| Priority | Venue | Why it fits | Format / timing |
|---|---|---|---|
| **1 (flagship)** | **ACM IMWUT** (presented at UbiComp/ISWC) | Rewards *real systems on real phones in real buildings* with sensing + interaction + user studies. A multi-component system with a strong thesis (dual uncertainty, integrity) and rigorous evaluation is exactly its profile. Journal format (long papers, revisions allowed) suits a large system | 4 issues/year (Mar/Jun/Sep/Dec). Submission deadlines are quarterly; commonly **Feb 1 / May 1 / Aug 1 / Nov 1**. *Verify on dl.acm.org/journal/imwut.* Target: **May 1, 2027** cycle (fallback Aug 1, 2027) |
| 2 (alternative or second paper) | **IEEE ISMAR** (journal track → IEEE TVCG) | Accepts AR localization/VPS systems (e.g., OpenFLAME, ISMAR 2025) and AR guidance studies. Best home for the *human-in-the-loop active relocalization + uncertainty-adaptive AR cues* contribution if it is split off | Usually a spring deadline (≈March). *Check the ISMAR 2027 CFP when it appears* |
| 3 (datasets) | **NeurIPS Datasets & Benchmarks** | BMSCE-MF + NeedQA as a benchmark for aliasing-aware localization and need grounding | ≈May-June 2027. *Verify* |
| Safety net / early result | **IPIN 2027** (indoor positioning), **IEEE Sensors Journal / IEEE TIM**, UbiComp/ISWC posters & demos | Low-risk outlets for the floor-integrity piece or the decisive two-floor experiment | IPIN ≈ spring-summer; journals rolling |
| Systems (stretch) | **ACM MobiSys** | Possible for a systems-heavy version (latency, edge offload, integrity) | MobiSys 2027 (verified): abstract **Nov 27, 2026**, paper **Dec 4, 2026**. Too early for this project; consider MobiSys 2028 |
| Not recommended now | CVPR/ICCV/ECCV | Need a new learning method that wins on benchmarks. Our contributions are system/decision-level | n/a |

**Avoid double publication:** if two papers are written, split the contributions cleanly. Paper A (IMWUT) = full system + need-driven search + user study. Paper B (ISMAR) = active relocalization and uncertainty cue design with its own focused study. Each must cite the other as under review.

---

## 2. Flagship paper (IMWUT): working outline

**Working title:** *BeliefNav: Integrity-Aware, Need-Driven AR Navigation in Look-Alike Multi-Floor Buildings with a Single Smartphone*

**Contribution order, from the novelty audit (docs/03 §6):**
1. **H1** (headline): C1 integrity-aware floor belief + C2 human-as-actuator IG camera prompts (with the modality comparison) + C3 hypothesis-robust instructions.
2. **H2:** C4 conformal search for needs with a certified loop.
3. **H3:** C5 coupled benchmark.

For an **ISMAR** version, keep H1 and present needs only as the application scenario, because language-goal AR navigation already appeared at ISMAR 2025 (Yang et al.).

1. **Introduction.** The problem (phones in look-alike buildings are *confidently wrong*; needs map to many uncertain places). A **motivating measurement** (decisive experiment P1.4: wrong-floor rate of a state-of-the-art pipeline in our building). The thesis (dual uncertainty, act on it). Contributions (3-4 bullets). Headline results.
2. **Related work.** Visual localization & VPS; aliasing/multi-floor/text/radio; active & human-in-the-loop localization; need/demand-driven navigation and scene graphs; conformal prediction for language grounding; AR navigation UX; integrity.
3. **Formative study** (recommended for IMWUT). An online survey (N ≈ 60-100 students/visitors) of wayfinding pain points and how people phrase needs, plus observation of 10 newcomers. It seeds NeedQA and grounds the design requirements.
4. **System design.** Mapping; localization belief and integrity; active relocalization; robust guidance; need grounding and expected-cost search; verification; AR rendering.
5. **Implementation.** Android/ARCore + edge GPU, models, latencies, licences.
6. **Technical evaluation.** RQ1-RQ4 (docs/09) with ablations.
7. **User study.** RQ5.
8. **Discussion.** Generalization to other buildings, privacy, limitations (correlated failures, map staleness, network dependence), ethics.
9. **Conclusion.** Plus artifact release (code, datasets, models).

**Figures to plan early:**
1. The teaser: two identical corridors + belief ellipses + prompt.
2. System diagram.
3. Integrity-availability curves.
4. IG prompt example sequence.
5. Coverage vs set size.
6. Expected-cost search vs greedy.
7. User-study box plots.
8. Failure gallery.

---

## 3. Timeline (anchored to the implementation plan, docs/10)

| Period (approx.) | Activities | Publication milestone |
|---|---|---|
| Oct-Nov 2026 | P0-P2, plus the decisive two-floor experiment (P1.4) | n/a |
| Dec 2026-Jan 2027 | P3-P4 (MVP), formative survey | Optional IPIN / workshop paper on the wrong-floor problem and integrity metrics |
| Feb-Mar 2027 | P5-P6 (belief, active prompts) | ISMAR 2027 (if splitting Paper B), *check CFP* |
| Mar-Apr 2027 | P7-P8 (needs, datasets) | n/a |
| Apr-May 2027 | P9 user study, P10 writing | **IMWUT May 1, 2027** (or Aug 1, 2027) |
| May-Jun 2027 | Dataset paper | NeurIPS 2027 D&B (*verify date*) |

---

## 4. Practical advice
- **Pre-register hypotheses** for the user study (OSF) to strengthen IMWUT/ISMAR reviews.
- **Artifact release:** a GitHub repo with Docker/uv, model download scripts, and a small sample of the dataset with blurred images. Use permissive licences for code and CC BY-NC for data.
- **Authorship and guide:** include the guide (Dr. H. S. Guruprasad) per department norms, and agree author order early.
- **Writing:** keep a running `paper/` folder (LaTeX, ACM `acmart` template for IMWUT) from P3 on. Write related work while the system is being built.
- **arXiv:** post a preprint at submission time (IMWUT allows preprints; check the current policy).
