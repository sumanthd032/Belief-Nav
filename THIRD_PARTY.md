# Third-party components

Every library, model, dataset, font and piece of adapted code that BeliefNav uses is recorded here **when it is added**, with its source and licence. During development any component may be used (D-0027). Step 15 (S15.2) reviews this list before release and replaces anything that cannot ship with the app, the server or the datasets.

## How to add an entry
- One row per component. For code adapted from elsewhere (even a few lines), add a row with the file path in our repository and a link to the original.
- "Ships in" says where the component ends up: `app`, `server`, `map-studio`, `tooling`, `research-only` (baselines, ground truth, experiments).
- Licence values: use the SPDX identifier when there is one (`MIT`, `Apache-2.0`, `BSD-3-Clause`, `GPL-3.0-only`, `AGPL-3.0-only`, `CC-BY-NC-4.0`, `OFL-1.1`), otherwise a short description ("research use only").

## Components

| Component | Version | Source | Licence | Ships in | Added | Notes |
|---|---|---|---|---|---|---|
| Noto Sans (Bold) | 20251201 (Fedora package) | Google Fonts / Noto project | OFL-1.1 | tooling (glyph outlines in the logo wordmark) | Step 0 | Outlines converted to paths in `design/brand/*.svg` |
| fontTools | 4.66.1 | github.com/fonttools/fonttools | MIT | tooling | Step 0 | `design/brand/build_logo.py` |
| NumPy | 2.5.4 | numpy.org | BSD-3-Clause | server | Step 1 | Arrays and linear algebra in `beliefnav_core` |
| SciPy | 1.18.1 | scipy.org | BSD-3-Clause | server | Step 1 | Statistics, optimisation, isotonic regression |
| Pydantic | 2.14.0 | github.com/pydantic/pydantic | MIT | server | Step 1 | Data models and JSON Schema export |
| Matplotlib | 3.11.2 | matplotlib.org | PSF-based (Matplotlib licence) | server | Step 1 | Reliability diagrams and evaluation plots |
| pytest | 9.1.1 | pytest.org | MIT | tooling | Step 1 | Python tests |
| Hypothesis | 6.168.5 | hypothesis.works | MPL-2.0 | tooling | Step 1 | Property-based tests |
| jsonschema | 4.26.0 | github.com/python-jsonschema/jsonschema | MIT | tooling | Step 1 | Validates example payloads against `schemas/` |
| Ruff | 0.17.0 | github.com/astral-sh/ruff | MIT | tooling | Step 1 | Python lint and format |
| uv | 0.12.21 | github.com/astral-sh/uv | MIT OR Apache-2.0 | tooling | Step 1 | Python environments and build backend |
| Gradle (wrapper and build tool) | 9.8.0 | gradle.org | Apache-2.0 | tooling | Step 1 | `apps/android/gradlew`, `gradle/wrapper/gradle-wrapper.jar` |
| Kotlin (compiler, stdlib) | 2.4.20 | kotlinlang.org | Apache-2.0 | app | Step 1 | All Kotlin modules |
| kotlinx.serialization | 1.11.0 | github.com/Kotlin/kotlinx.serialization | Apache-2.0 | app | Step 1 | JSON models and fixture parsing |
| JUnit | 6.1.3 | junit.org | EPL-2.0 | tooling | Step 1 | Kotlin tests |
| ktlint | 1.8.0 | github.com/pinterest/ktlint | MIT | tooling | Step 1 | Kotlin lint and format |
| GitHub Actions: checkout, setup-python, setup-java | v7, v7, v6 | github.com/actions | MIT | tooling | Step 1 | CI only |
| gradle/actions | v6 | github.com/gradle/actions | MIT | tooling | Step 1 | CI: wrapper validation and Gradle caching |
| Eclipse Temurin JDK | 25 | adoptium.net | GPL-2.0-with-classpath-exception | tooling | Step 1 | CI build JDK |
| FastAPI | 0.143.0 | github.com/fastapi/fastapi | MIT | server | Step 3 | `server/api`: HTTP endpoints and the OpenAPI document |
| Starlette | 1.7.0 | github.com/encode/starlette | BSD-3-Clause | server | Step 3 | FastAPI's web layer |
| AnyIO | 4.15.1 | github.com/agronholm/anyio | MIT | server | Step 3 | FastAPI dependency |
| annotated-doc | 0.0.5 | PyPI | MIT | server | Step 3 | FastAPI dependency |
| OpenTelemetry API | 1.45.1 | github.com/open-telemetry/opentelemetry-python | Apache-2.0 | server | Step 3 | FastAPI dependency (no exporter configured) |
| python-multipart | 0.0.32 | github.com/Kludex/python-multipart | Apache-2.0 | server | Step 3 | Multipart uploads of `/v1/verify` |
| HTTPX | 0.28.1 | github.com/encode/httpx | BSD-3-Clause | tooling | Step 3 | FastAPI test client in API contract tests |
| Android Gradle Plugin | 9.4.1 | developer.android.com | Apache-2.0 | tooling | Step 4 | Builds the Android app |
| Jetpack Compose (UI, Material 3, tooling) | BOM 2026.09.00 | developer.android.com/jetpack/compose | Apache-2.0 | app | Step 4 | The app's user interface |
| AndroidX Activity, Core | 1.13.0, 1.19.1 | developer.android.com/jetpack/androidx | Apache-2.0 | app | Step 4 | Activity host and platform helpers |
| AndroidX Navigation, Lifecycle, DataStore | 2.10.2, 2.11.0, 1.2.1 | developer.android.com/jetpack/androidx | Apache-2.0 | app | Step 4 | Screens, state and settings storage |
| Compose Material Icons Core | 1.7.8 | developer.android.com/jetpack/compose | Apache-2.0 | app | Step 4 | Standard icons (back, and later the rest) |
| Material icon "mic" (vector path) | Material Design Icons | fonts.google.com/icons | Apache-2.0 | app (`res/drawable/ic_mic.xml`) | Step 4 | Voice input button |
| Compose UI test, AndroidX Test (runner, JUnit extension) | 1.12.1, 1.7.0, 1.3.0 | developer.android.com/training/testing | Apache-2.0 | app device tests only | Step 4 | Instrumented screen tests |
| Accessibility Test Framework for Android | 4.1.1 | github.com/google/Accessibility-Test-Framework-for-Android | Apache-2.0 | app device tests only | Step 4 | Touch target, contrast and label checks (S4.4) |
| ARCore SDK | 1.56.0 | developers.google.com/ar | ARCore Additional Terms of Service (proprietary, free to use); the app must disclose ARCore use, done on the About screen | `ar` module, app | Step 4 | AR session, tracking, camera configs |
| kotlinx.coroutines (core) | 1.11.0 | github.com/Kotlin/kotlinx.coroutines | Apache-2.0 | `ar` module | Step 4 | Pose display state flow |
| ML Kit text recognition (bundled Latin model) | 16.0.1 | developers.google.com/ml-kit | ML Kit Terms of Service (proprietary, free to use) | `ar` module | Step 4 | On-device OCR for tests T1 and T3, later the text evidence of docs/06 6.1 |
| ML Kit barcode scanning (bundled model) | 17.3.0 | developers.google.com/ml-kit | ML Kit Terms of Service (proprietary, free to use) | `ar` module | Step 10 | Reads the QR code of a building's poster on the start screen (D-0185); runs on the phone, images are not sent |
| OkHttp, okhttp-tls and mockwebserver3 | 5.5.0 | github.com/square/okhttp | Apache-2.0 | app (OkHttp); tests (okhttp-tls, mockwebserver3) | Step 10 | `net` module: the localize and bundle client with the pinned server key |
| kotlinx.coroutines (test) | 1.11.0 | github.com/Kotlin/kotlinx.coroutines | Apache-2.0 | tooling | Step 4 | App unit tests |
| PyTorch (CPU) | 2.14.1 | pytorch.org | BSD-3-Clause (wheel bundles Apache-2.0, BSD-2-Clause, BSL-1.0, MIT parts) | tooling (optional `llm` group) | Step 3 | Runs the development models on the laptop CPU |
| PyTorch (CUDA 13.0) with the NVIDIA CUDA libraries it bundles | 2.14.1+cu130 | pytorch.org, PyPI (nvidia-*) | BSD-3-Clause; NVIDIA libraries under the NVIDIA CUDA Toolkit EULA (redistributable runtime) | tooling and server runtime (optional `gpu` group) | Step 5 | Runs models on the server GPU (D-0082) |
| Triton | 3.8.0 | github.com/triton-lang/triton | MIT | server runtime (dependency of the CUDA torch wheel) | Step 5 | GPU kernel compiler used by PyTorch |
| torchvision | 0.29.1+cu130 | pytorch.org | BSD-3-Clause | server runtime (`gpu` group) | Step 5 | Image transforms for the vision models |
| pycolmap (COLMAP 4.2) | 4.2.1 | github.com/colmap/colmap | BSD-3-Clause | server runtime (`gpu` group) | Step 5 | Incremental and global SfM, bundle adjustment |
| PyAV | 19.0.1 | github.com/PyAV-Org/PyAV | BSD-3-Clause; the wheel bundles FFmpeg (LGPL-3.0-or-later) and codec libraries including x264 and x265 (GPL-2.0-or-later) | server runtime (`gpu` group), not distributed | Step 6 | Decodes the recording-path MP4 and reads its custom pose track |
| scikit-image | 0.26.0 | github.com/scikit-image/scikit-image | BSD-3-Clause | server runtime (mapping), not distributed | Step 7 | Morphology and skeleton of the walkable mask for the navigation graph (S7.7) |
| Node.js | 22.23.3 | nodejs.org | MIT (with bundled components under their own permissive licences) | server tooling, not distributed | Step 8 | Builds and tests Map Studio (D-0131) |
| React, React DOM | 19.3.0 | github.com/facebook/react | MIT | Map Studio (web app) | Step 8 | UI |
| Three.js | 0.186.1 | github.com/mrdoob/three.js | MIT | Map Studio (web app) | Step 8 | 3D point cloud view |
| Vite, @vitejs/plugin-react | 8.3.2, 6.1.1 | github.com/vitejs | MIT | Map Studio build tooling, not distributed | Step 8 | Dev server and build |
| TypeScript, typescript-eslint | 6.0.3, 8.71.0 | github.com/microsoft/TypeScript, github.com/typescript-eslint | Apache-2.0, MIT | tooling | Step 8 | Types and lint |
| ESLint, eslint-plugin-react-hooks, globals, Prettier | 10.11.0, 7.1.1, 17.13.0, 3.9.9 | eslint.org, react.dev, github.com/sindresorhus/globals, prettier.io | MIT | tooling | Step 8 | Lint and format |
| Vitest, jsdom, Testing Library | 5.0.3, 30.1.1, 16.3.3 and 10.4.2 | vitest.dev, github.com/jsdom, testing-library.com | MIT | tooling | Step 8 | Web tests |
| tifffile, imageio, lazy-loader | 2026.9.20, 2.38.0, 0.6 | PyPI | BSD-3-Clause, BSD-2-Clause, BSD-3-Clause | server runtime (mapping), not distributed | Step 7 | Dependencies of scikit-image |
| PoseLib | 2.0.5 | github.com/PoseLib/PoseLib | BSD-3-Clause | server runtime (`gpu` group) | Step 5 | RANSAC PnP and two-view geometry |
| kornia | 0.8.3 | github.com/kornia/kornia | Apache-2.0 | server runtime (`gpu` group) | Step 5 | Image operations used by hloc |
| hloc (Hierarchical-Localization) | commit c13273b | github.com/cvg/Hierarchical-Localization | Apache-2.0 | server runtime (`gpu` group) | Step 5 | Feature extraction, matching and reconstruction pipeline |
| LightGlue and ALIKED (code and weights) | commit eb42fee | github.com/cvg/LightGlue | Apache-2.0 (LightGlue), BSD-3-Clause (ALIKED) | server runtime (`gpu` group) | Step 5 | Local features and matching |
| MegaLoc (code and weights) | commit 5fe0dd6, weights `gberton/MegaLoc` on Hugging Face | github.com/gmberton/MegaLoc | MIT | server runtime | Step 5 | Image retrieval |
| docTR (code and weights) | commit 434145c | github.com/mindee/doctr | Apache-2.0 | server runtime (`gpu` group) | Step 5 | Door-plate OCR |
| OpenCV | 5.0.0.93 | opencv.org | Apache-2.0 | server runtime (through hloc and docTR) | Step 5 | Image input and geometry |
| vLLM | 0.31.0 | github.com/vllm-project/vllm | Apache-2.0 | server runtime (own environment) | Step 5 | Serves the vision-language model |
| Uvicorn | 0.54.0 | github.com/encode/uvicorn | BSD-3-Clause | server runtime | Step 5 | Serves the API over TLS |
| Pillow | 12.3.0 | python-pillow.org | MIT-CMU (HPND) | server runtime (`beliefnav-map`) | Step 7 | Reads and scales images for the session validator |
| LaMAR dataset, CAB iPhone sessions (data) | sessions `ios_2022-06-20_18.24.49`, `18.27.53`, `18.31.40` | cvg-data.inf.ethz.ch/lamar (Sarlin et al., ECCV 2022) | CC BY-SA 4.0 (attribution; derived data shared under the same licence) | evaluation only, not shipped | Step 7 | Public phone sessions with ARKit poses for the mapping pipeline tests (D-0094) |
| Microsoft 7-Scenes (data), with hloc's SIFT reference models and DenseVLAD pairs (courtesy of T. Sattler) | 7 scenes, RGB-D | microsoft.com/en-us/research/project/rgb-d-dataset-7-scenes; Google Drive ids in hloc's 7-Scenes README | Microsoft Research licence agreement, non-commercial use only (project page, checked 2026-10-16); publications cite one of the listed papers | evaluation only, not shipped | Step 6 | Check of the server localization stack against published hloc numbers (D-0105) |
| Doppelgangers code and classifier checkpoint | git commit `b372942bd2ba05cbda7d251ecb36ceb2fb28c07c`, `doppelgangers_classifier_loftr.pt` | github.com/RuojinCai/doppelgangers (Cai et al., ICCV 2023); checkpoint from doppelgangers.cs.cornell.edu | MIT | research-only | Step 6 | Look-alike check in the S6.4 doppelganger variant (E-06-07); cloned to `$BELIEFNAV_DATA/third_party/doppelgangers`, not in the repository; its classifier and input builder are imported unchanged |
| LoFTR outdoor weights (`outdoor_ds.ckpt`) | original release | github.com/zju3dv/LoFTR (Google Drive link in its README); run through kornia's `LoFTR` port | Apache-2.0 | research-only | Step 6 | Matches for the Doppelgangers classifier (E-06-07) |
| FlashInfer | 0.7.0.post1 | github.com/flashinfer-ai/flashinfer | Apache-2.0 | server runtime (through vLLM) | Step 5 | Attention kernels |
| Qwen3-VL-8B-Instruct (weights; AWQ 4-bit quantization by cyankiwi, FP8 by Qwen) | revisions in `versions.md` | huggingface.co/Qwen, huggingface.co/cyankiwi | Apache-2.0 | server runtime | Step 5 | The resident vision-language model (D-0085) |
| Qwen3-8B FP8 (weights) | revision in `versions.md` | huggingface.co/Qwen | Apache-2.0 | evaluation only | Step 5 | The D-0016 text-model comparison |
| Transformers | 5.19.0 | github.com/huggingface/transformers | Apache-2.0 | tooling (optional `llm` group); server mapping (`gpu` group) | Step 3 | `beliefnav_need.hf`, `HfEmbedder`; OWLv2 in `beliefnav_map.pois` (Step 7) |
| OWLv2 base patch16 ensemble (weights) | revision `cfd3195b` | huggingface.co/google/owlv2-base-patch16-ensemble | Apache-2.0 | server mapping, not distributed | Step 7 | POI proposals for review (D-0119); 620 MB in `$HF_HOME` |
| NetVLAD VGG16 Pitts30K (weights) and hloc's NetVLAD layer (adapted code) | weights `Pitts30K_struct.mat`; hloc code | github.com/cvg/Hierarchical-Localization, cvg-data.inf.ethz.ch/hloc/netvlad | Apache-2.0 (hloc code); the NetVLAD authors' research weights | server evaluation only, not distributed | Step 13 | `beliefnav_eval.netvlad`, B-classic baseline (S13.4); 555 MB in `$BELIEFNAV_DATA/models/netvlad` |
| RoMa v2 (code and weights) | `romav2` 2.0.1 (PyPI), weights `romav2.0.1.pt` (release v2.0.1); `fused-local-corr` 0.2.4, `einops` 0.8.2 | github.com/Parskatt/RoMaV2 | MIT | server, installed but off | Step 9 | Dense fallback evaluated in S9.7 and kept off (D-0151); needs float32 matmul precision "highest" during its call |
| SALAD (code and weights) | commit 6aede13, release `v1.0.0` `dino_salad.ckpt` | github.com/serizba/salad | GPL-3.0 (code) | evaluation only, not distributed | Step 9 | Retrieval comparison P3.4 (D-0144, D-0147); loaded through torch hub with inference stand-ins for its training imports |
| BoQ, DINOv2 backbone (code and weights) | commit 1a4965e, release `v1.0` `dinov2_12288.pth` | github.com/amaralibey/Bag-of-Queries | MIT | evaluation only, not distributed | Step 9 | Retrieval comparison P3.4 (D-0147) |
| DINOv2 ViT-B/14 (code and weights) | commit 7764ea0, `dinov2_vitb14_pretrain.pth` | github.com/facebookresearch/dinov2 | Apache-2.0 | evaluation only, not distributed | Step 9 | Backbone of SALAD and BoQ, pinned in the torch hub cache |
| SuperPoint (weights) and LightGlue for SuperPoint | LightGlue release `v0.1_arxiv` `superpoint_v1.pth` | github.com/cvg/LightGlue | SuperPoint weights: Magic Leap non-commercial licence; LightGlue Apache-2.0 | evaluation only, not distributed | Step 9 | Local feature comparison P3.4 (D-0144: the project is non-commercial) |
| tokenizers, safetensors, huggingface-hub | 0.23.3, 0.8.0, 2.2.0 | github.com/huggingface | Apache-2.0 | tooling (optional `llm` group) | Step 3 | Transformers dependencies; model download into `$HF_HOME` |
| Qwen2.5-0.5B-Instruct (weights) | revision 7ae5576 | huggingface.co/Qwen | Apache-2.0 | tooling (development model, not shipped) | Step 3 | Need expansion and yes/no scoring on CPU |
| Plus Jakarta Sans | google/fonts commit 8b0a1d0f (2026-03-12) | github.com/google/fonts (`ofl/plusjakartasans`), upstream github.com/tokotype/PlusJakartaSans | OFL-1.1 | app (`res/font/plus_jakarta_sans.ttf`; licence text in `assets/licenses/PlusJakartaSans-OFL.txt`) | Step 12 | The app's typeface, Midnight Glass look (D-0212) |
| multilingual-e5-small (weights) | revision 614241f | huggingface.co/intfloat | MIT | tooling (development model, not shipped) | Step 3 | Retrieval embeddings on CPU |
| BMSCE report LaTeX format (preamble adapted) | 2026-2027 | Department of ISE, BMSCE (`Capstone-Project/report/report format samples/Latex report template.pdf`) | department format, for the project report | report | 2026-10-16 | `report/main.tex`: page border, title and header styles; front matter worded as in the department samples |
| IEEEtran LaTeX class and bibliography style | 1.8b | CTAN (macros/latex/contrib/IEEEtran) | LPPL-1.3 | paper | 2026-10-16 | Used to build `paper/main.tex`; installed as a TeX package, not copied into the repository |
| BMSCE logo | 500x495, supplied by the team (`BMSCE-Logo.webp`) | B.M.S. College of Engineering | college mark, for the project report only | report | 2026-10-16 | `report/figures/bmsce-logo.png`, converted from WebP to PNG |
| cloudflared | 2026.10.0 | github.com/cloudflare/cloudflared | Apache-2.0 | tooling | Step 14 | Temporary quick tunnel for laptop tests in WSL (D-0226); the Windows copy of E-05-06 too |

## Known licence notes from the design phase
These are recorded so the Step 15 review is quick (from `D-0013` and the research archive's findings):
- Permissive: ALIKED (BSD-3-Clause), LightGlue (Apache-2.0), MegaLoc (MIT), RoMa v2 (MIT), COLMAP and GLOMAP (BSD), docTR (Apache-2.0), OWLv2 (Apache-2.0), Florence-2 (MIT).
- Restricted: SuperPoint and SuperGlue pretrained weights, MASt3R, Reloc3r, Doppelgangers++ and ACE (non-commercial); SALAD code (GPL-3.0); Ultralytics YOLOE and YOLO-World (AGPL-3.0).
