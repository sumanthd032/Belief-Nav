# 02: Literature Survey

**Corpus:** **181 PDFs** (≈1.7 GB) in `research-papers/`, organized in five folders. Each folder has `CATALOGUE.md` (abstracts), `INDEX.md` (per-paper notes: relevance and threat to novelty) and `FINDINGS.md` (synthesis). Searches covered 2009-Sep 2026, with emphasis on 2023-2026.

**How papers were found:**
- Web search with varied phrasings; arXiv API and OpenAlex citation snowballing (who-cites / cited-by from each key paper).
- Venue proceedings (CVPR/ICCV/ECCV, ICRA/IROS/RSS/CoRL, ISMAR/IEEE VR/CHI/UIST, IMWUT/MobiSys/SenSys, IPIN, TACCESS/ASSETS).
- GitHub repositories and their issues, plus official platform documentation.
- An adversarial **novelty audit** that searched for prior art on each planned contribution.

| Folder | PDFs | Theme |
|---|---|---|
| `01-visual-localization-core` | 48 | Retrieval, features, matching, SfM, feed-forward 3D, benchmarks, ground truth |
| `02-indoor-aliasing-multifloor-text-radio` | 31 | Aliasing, floor identification, scene text, radio/magnetic, floor plans, active and human-in-the-loop localization, ARCore drift |
| `03-intent-semantics-scenegraphs-llm` | 60 | Need/demand-driven navigation, scene graphs, LLM grounding, conformal prediction, search |
| `04-ar-navigation-hci-mobile-systems` | 23 | AR navigation systems, guidance design, evaluation, privacy, edge offloading |
| `05-novelty-audit` | 19 | Closest-threat papers for each claim + NOVELTY_AUDIT.md |

---

## 1. Visual localization and visual positioning systems (VPS)

**Coarse-to-fine localization is the standard.** HF-Net/hloc (Sarlin et al., CVPR 2019) retrieves candidate images globally, then matches locally (2D-3D) and solves PnP. Google's large-scale VIO + server localization (Lynen et al., IJRR 2020) is the lineage of commercial VPS (Google Live View, Immersal, Niantic, MultiSet). *The architecture itself is not a contribution today.*

**Place recognition (VPR):**
- NetVLAD (CVPR 2016) has been superseded by foundation-model descriptors: AnyLoc (RA-L 2023), SALAD (CVPR 2024, GPL-3.0 code), BoQ (CVPR 2024) and **MegaLoc** (2025, MIT; best indoor numbers, e.g., Baidu Mall R@1 87.7).
- **Pooling floors collapses accuracy:** VPR reaches 85-90% R@1 within one floor of a repetitive building but 58-66% when floors are pooled (TextInPlace, IROS 2025).

**Local features and matchers:**
- **Sparse:** SuperPoint (non-commercial weights), **ALIKED** (BSD-3), XFeat (CVPR 2024, mobile-friendly), **LightGlue** (ICCV 2023, Apache-2.0). LightGlue takes ~7-15 ms per pair on desktop GPUs. Its ONNX export *disables* adaptive depth.
- **Dense and semi-dense:** LoFTR, EfficientLoFTR (CVPR 2024), RoMa v2 (2025, MIT). RoMa v2 reaches InLoc DUC1 67.7 / 84.3 / 94.4%, vs. sparse SP+LG 46-49 / 68-72 / 80-86% at (0.25 / 0.5 / 1 m, 10°). Lines help in low texture: LIMAP (CVPR 2023), UPAL (2026).

**Feed-forward 3D foundation models:**
- MASt3R (2024), MASt3R-SfM, VGGT (CVPR 2025), VGGT-Long/SLAM, MapAnything (2025), Reloc3r (CVPR 2025), FastForward (2025), and scene-coordinate regression (ACE 2023, R-SCoRe 2025).
- They are impressive, but mostly non-commercially licensed. They are useful as baselines and for ground truth, not as the deployable core.

**Structure-from-motion:**
- COLMAP 4.x adds a **pose-prior mapper** and a **multi-component global mapper** (GLOMAP lineage, ECCV 2024). Global SfM is now fast at building scale.
- **Doppelgangers** (ICCV 2023, MIT) and Doppelgangers++ (CVPR 2025, NC) detect look-alike image pairs at mapping time. They prevent false merges, which is exactly the risk with identical floors.

**Benchmarks and ground truth:**
- LaMAR (ECCV 2022): phones in multi-floor buildings. On the CAB building, ~47% of queries at (1°, 10 cm) and ~60% at (5°, 1 m). Sequences add ~20 percentage points; radio priors cut time-to-recall from > 10 s to 3.6 s.
- InLoc (CVPR 2018, two similar floors); NAVER Labs (CVPR 2021); ScanNet++ (2023).
- *On the Limits of Pseudo Ground Truth* (Brachmann et al., ICCV 2021) warns that SfM-based ground truth biases the evaluation. We therefore use independent survey ground truth.

**Gap:** the metric engine is solved *when the right place is chosen*. **Choosing the right place and floor, with calibrated confidence, is open** (folder 01, FINDINGS §6).

---

## 2. Perceptual aliasing, multi-floor and floor identification

**VPR uncertainty:** learned variances (Bayesian Triplet Loss, ICCV 2021; STUN, IROS 2022) underperform simple distance-based statistics (CVPR 2024 benchmark AUC-PR 0.28 / 0.54 vs. 0.69). Training-free score statistics and geometric verification (0.87-0.95) are best. Newer work: KappaPlace (2026), "Through the Lens of Doubt" (2025), sequence matching (SeqNet, RA-L 2021).

**Floors without a barometer:**
- **Wi-Fi floor identification:** > 96% F with few labels (GRAFICS, ICDCS 2022), but only ~82% in a hard stairwell/elevator test (Zhang 2026).
- **Barometers** have 1-3 hPa per-device offsets (≈ 9-27 m) and need references. Differential barometry reaches 0.29 m RMSE (2026). *The Galaxy A56 has no barometer anyway.*
- **Lifts** can be detected from the IMU: UnLoc FSM 24/24 (MobiSys 2012); ELESON F1 0.92 (TMC 2025).
- **Closed lifts break VIO:** no commercial VIO reconciles them (ADVIO, ECCV 2018); Elevator-VIGS (2026).
- **ARCore drifts most on stairs:** 3.98 m on a 114 m stair loop vs. 0.12 m on a 145 m corridor (Kim et al., 2022).

**Gap:** no calibrated, barometer-free **floor posterior for phone AR**.

---

## 3. Scene text and signage
- **Text as a landmark:** TextPlace (ICCV 2019), TextSLAM (TPAMI 2023), OCRAPOSE (2017), text spotting inside Monte Carlo localization (Zimmerman et al., IROS 2022).
- **TextInPlace** (IROS 2025): text re-ranking lifts pooled-floor R@1 from ~66% to ~85%.
- **TWC-SLAM** (IROS 2025): text alone fails on duplicated signs (P = 52-61%); text + Wi-Fi reaches P = 90-93%, with hard thresholds, on LiDAR robots.
- **SignLoc** (2025): directional signs + a multi-floor nav graph + a Monte Carlo filter on a robot. Whole-sign parsing accuracy is only 0.43-0.69, and the robot stops to read.
- **Crabb, Cheraghi, Coughlan** (Sensors 2023): phone VIO + sign detection + floor plan in a particle filter. Non-unique signs give multimodal clumps; it covers a single floor, and users are deliberately *not* asked to aim the camera.
- **Physics of legibility:** ML Kit needs characters ≥ 16 px (docs 2026-09-28). A 25 mm plaque letter is readable within ≈ 0.8 m at VGA or ≈ 2.3 m at 1080p. This shapes our active prompts.

---

## 4. Radio and magnetic cues from existing infrastructure
- LaMAR's radio priors restrict retrieval to ~2.5% of the map.
- **Soft beats hard:** GCSA (SCIA 2025) improves LaMAR Rec@5 from 76.4 to 82.7 with soft radio side information, while a hard top-10% pre-filter is worse (78.5). Soft Wi-Fi-visual fusion "never zeroes a location" (Ding et al., 2024).
- **Android throttling** (docs updated 2026-10-01): a foreground app gets 4 scans per 2 minutes, plus passive results from platform scans.
- **Magnetic:** MagLoc-AR (TVCG/ISMAR 2023) is robust where vision fails, but single-floor and needs ~10 s of walking.

---

## 5. Floor-plan localization
- F3Loc (CVPR 2024) reaches 94.6% success@1 m sequentially on Gibson. LaLaLoc (ICCV 2021), LASER (CVPR 2022), SPVLoc (ECCV 2024), UnLoc (2025) and PALMS+ (WACV 2026, phone) are other approaches.
- **SlugTrails** (Sep 2026, UCSC) is a reality check: in large campus buildings, stock floor-plan localizers score ≈ 0, and fine-tuned F3Loc reaches 0.66 sequentially.
- Identical floors have identical plans, so **plans are priors, not floor disambiguators**.

---

## 6. Active and human-in-the-loop localization
- **Robots:**
  - active Markov localization (Fox, Burgard & Thrun 1998) and multi-hypothesis active localization (Jensfelt & Kristensen 2001);
  - learned viewpoint localizability: Hanlon et al. ICRA 2024; Learning Where to Look ECCV 2024; **ActLoc** 2025, which reaches 92-97% single-view selection success;
  - Fisher information fields (Zhang & Scaramuzza 2019-20); "When to Localize?" POMDP (2024).
- **Humans:**
  - **Navatar** (CHI 2012): the user confirms landmarks, and a landmark-rich detour raised success from 50% to 83%;
  - **Amoozandeh et al.** (COSIT 2022): entropy-selected dialogue questions, simulation only;
  - **LangLoc** (ECCV 2026): information-gain questions over a pose posterior, with a 10-scene pilot. *In all of these, the human answers questions as a sensor.*
- **Commercial coaching** (ARCore Geospatial, ARKit) is fixed text with accuracy thresholds.

**Gap:** *the human as the actuator of an IG-chosen camera direction* over explicit multi-floor hypotheses (our C2).

---

## 7. AR navigation for people and guidance design
- **Systems:**
  - UNav (Sensors 2022): phone → server, no AR; the **user selects the floor**.
  - NavCog3 (TACCESS 2019) and ASSIST (2020): BLE beacons.
  - **Yang et al. (ISMAR 2025):** BIM + RAG resolves free-form goals with Niantic VPS on an iPhone 15 Pro; N = 20, 89.8% success, SUS 80.5. **Intent-aware AR navigation already exists at ISMAR.**
  - VisiMark (CHI 2025): landmark-centric cues for low vision.
- **Uncertainty-aware guidance:**
  - MacIntyre et al. (VR 2002) and OSGAR (ISMAR 2004): AR content that adapts to registration error;
  - **Mulloni et al. (MobileHCI 2011):** instructions adapt to localization accuracy;
  - Williamson et al. (2006) and Strachan et al. (2007): Monte Carlo uncertainty display;
  - Burigat & Chittaro (2011): pedestrian uncertainty visualization;
  - SiTAR (ISMAR 2023): ARCore error visualization.
- **Shared prefixes** exist only in robot **contingency planning** (Peters et al., RA-L 2024).
- **ARCore behaviour in the wild:**
  - it loses tracking in 80-85% of walk-away scenes (Here To Stay, 2021);
  - it re-anchors its coordinate frame occasionally (VI-SLAM2tag, IPIN 2022);
  - worst-case drift is 14.4 cm/m in a dynamic hall (Feigl, GRAPP 2020).
- **Evaluation norms:** completion time, errors and NASA-TLX dominate, and many studies have N < 10 (Qiu et al. review of 65 studies). CHI/ISMAR exemplars use N = 16-24. AR reduces physical-object recall (Kumaran CHI 2023). AR speeds wayfinding but may weaken spatial learning (2025 hospital study).

---

## 8. Needs, intent and scene graphs
- **Demand/intent-driven navigation** (agents, mostly simulated):
  - DDN (NeurIPS 2023): NSR ~21% seen;
  - MO-DDN (NeurIPS 2024): any-of solution sets;
  - TP-MDDN (NeurIPS 2025); CogDDN (2025);
  - IntentionNav (2026): 500 intents, Isaac Sim;
  - Intent3D (ICLR 2025): intention-based 3D detection;
  - CitySeeker (2025): urban implicit needs; the best VLM reaches 21.1%.
- **Assistive and human-facing:** OpenGuide (robot for blind users, POMDP), ObjectFinder (wearable), WanderGuide (robot guide), NaVIP (phone image dataset, no needs), Words Into World (AR language retrieval with relational scene graphs).
- **Open-vocabulary scene graphs:**
  - ConceptGraphs (ICRA 2024), **HOV-SG** (RSS 2024, multi-floor), Clio (RA-L 2024), Hydra, KeySG (2025), BBQ, OpenIN, Point2Graph (ICRA 2025);
  - **monocular** LEXI-SG (2026);
  - **functional/affordance graphs:** SceneFun3D (CVPR 2024), OpenFunGraph (CVPR 2025), FunGraph, FunFact (2026, calibrated edges), hierarchical functional SGs (2026).
- **LLM reasoning over graphs and memory:** SayPlan (CoRL 2023), Embodied-RAG, ReMEmbR, 3D-Mem (CVPR 2025), SG-Nav, GraphEQA, OpenEQA (CVPR 2024), PSG-Nav (ICML 2026).

**Gap:** need grounding for **people** in **real** multi-floor buildings, at instance level, with time-varying availability and a verification loop.

---

## 9. Uncertainty quantification and conformal prediction
- **For LLM planners:** **KnowNo** (CoRL 2023); its *Appendix A3* gives the "at least one acceptable option" construction. Follow-ups: Introspective Planning (NeurIPS 2024), Explore-until-Confident (RSS 2024), Conformal Language Modeling (ICLR 2024).
- **General tools:** conformal risk control and **Learn-then-Test** (Angelopoulos et al.); API-only CP without logits (2024); CP under ambiguous ground truth (Stutz et al. 2023).
- **In navigation:**
  - **SafePath** (2025): ≥ 1 safe option among LLM paths;
  - CPNAV (IROS): ObjectNav calibration;
  - **Xu, Kamat, Menassa** (2025/26): CP for need-style instructions → room sets for assistive robots; SwPC;
  - **SAFEVPR** (2026): Mondrian-LTT acceptance of VPR matches, outdoors;
  - CP for Wi-Fi positioning (Zhou 2025).
- **Shaping sets beyond size:** **Compact Conformal Subgraphs** (2026); conformal decision theory (ICRA 2024; 2025); Pandora's Regret (2026) scores predictions by sequential-search cost.

**Gap:** conformal sets whose efficiency is **expected walking cost from an uncertain start**, and a certified outcome for a **human closed loop** with an imperfect verifier (our C4).

---

## 10. Search under uncertainty
- **Robots:**
  - Kollar & Roy (ICRA 2009): expected-distance ordering with semantic priors;
  - Learning over Subgoals (Stein et al., CoRL 2018) → **Paudel et al. (IROS 2026)**, the same Bellman recursion with LLM success probabilities;
  - multi-object search POMDPs (Wandzel ICRA 2019; Zheng ICRA 2022);
  - LLM/VLM frontier scoring (ESC, L3MVN, SayNav, VLFM).
- **Theory:** searching a fixed graph is NP-hard (Koutsoupias et al. 1996); minimum-latency metaheuristics (Mikula 2025).
- **Humans in vehicles:** taxi/parking recommenders (Ge et al., KDD 2010); EV charger search (Guillet et al., Transportation Science 2022); parking via real-time DP (IJCAI 2018).

The DP is **standard**; our delta is the setting and the certified loop.

---

## 11. Integrity of visual navigation
- **Vocabulary and methods:** protection levels, alert limits and hazardously misleading information come from GNSS. Zhu, Meurer & Günther (NAVIGATION 2022) survey their transfer to vision. Data-driven protection levels for camera + map localization: Gupta & Gao (2021). Protection levels for vision-based pose: DASC 2026. VPR acceptance: SAFEVPR (2026).
- **Gap:** no integrity evaluation for **phone-AR relocalization in look-alike multi-floor buildings**, with wrong-floor fixes treated as hazardous (our C1).

---

## 12. Privacy and edge offloading
- **Inversion attacks:** images can be recovered from SfM points (Pittaluga CVPR 2019) and from descriptors (Dangwal BMVC 2021).
- **Defences and their limits:** line clouds (Speciale CVPR 2019) are recoverable (Chelani 3DV 2025); adversarial affine embeddings (Dusmanu CVPR 2021); feature-subset upload (PIPE 2025); dual convergent lines (2026).
- **Edge splits:** Jaguar (MM 2018), Edge-SLAM, AdaptSLAM (INFOCOM 2023, uncertainty-driven offloading).
- **Our policy:** process images in memory, discard them by default, and blur faces before release.

---

## 13. Datasets and evaluation methodology
- **Localization datasets:** LaMAR, InLoc, NAVER Labs, ADVIO, ScanNet++, SlugTrails (2026), Maze-with-Text (TextInPlace). None has needs.
- **Need datasets:** DDN, MO-DDN, IntentionNav, CitySeeker, Xu et al. room sets, OpenEQA. All are simulated, outdoor or room-scale, with no phone localization.
- **Ground truth:** survey-grade control networks plus independent GT reconstructions (Brachmann 2021).
- **User studies:** within-subjects, N = 16-24, NASA-TLX, SUS, errors and time.

---

## 14. Synthesis: gaps → BeliefNav contributions
| Gap found in the literature | Contribution |
|---|---|
| No calibrated, barometer-free floor posterior with integrity-gated commitment for phone AR | **C1** |
| Human-in-the-loop localization uses people as *sensors* (questions); no IG camera-direction prompts | **C2** |
| No instructions derived to be valid under all *self-pose* hypotheses | **C3** |
| Conformal sets optimize size, not walking cost; no certified outcome for a human closed loop | **C4** |
| No benchmark couples phone localization (multi-floor, look-alike, survey GT) with real needs | **C5** |

Final claim wording, the feature matrix and the do-not-claim list are in `docs/03`.
