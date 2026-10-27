# Pinned versions

Every tool, library and model the project depends on is listed here with the exact version, and every model with its sha256. Add a row **before** using a new dependency, and update it in the same commit as an upgrade. Lock files (`uv.lock`, the Gradle version catalog, `package-lock.json`) hold the full dependency trees; this file holds the versions people need to know and the model hashes.

The machine-specific rows record what was installed on each machine when a step ran.

---

## Repository tooling (all machines)

| Tool | Version | Used for | Since |
|---|---|---|---|
| git | 2.56.0 (laptop), 2.43.0 (server, Ubuntu package) | version control | Step 0 |
| GitHub CLI `gh` | 2.97.0 (laptop), 2.45.0 (server, Ubuntu package) | repository creation, CI status | Step 0 |
| Python for repo tools | 3.12 or newer, standard library only | `tools/check_text.py` | Step 0 |
| uv | 0.12.21 | Python environments | Step 0 |
| fonttools | 4.66.1 (run through uv with Python 3.12.14) | `design/brand/build_logo.py` | Step 0 |
| Noto Sans Bold | Fedora package google-noto-sans-fonts 20251201 | wordmark outlines | Step 0 |
| ImageMagick | 7.1.2-32 (librsvg 2.62.3) | logo PNG previews | Step 0 |
| Claude Code | 2.1.296 (laptop and server) | development assistant | Step 0 |
| GitHub Actions in CI | actions/checkout v7, actions/setup-python v7 (Python 3.12), actions/setup-java v6 (Temurin 25), gradle/actions v6 (wrapper validation, setup-gradle); uv 0.12.21 installed with pip | `.github/workflows/ci.yml` | Step 1 |

## Laptop (development)

| Item | Version | Notes |
|---|---|---|
| OS | Fedora Linux 44 | |
| Node.js | 22.23.1 | Map Studio (Step 8) |
| System Python | 3.14.8 | not used by the project; uv installs 3.12 |
| System Java | OpenJDK 27-ea (exported as `JAVA_HOME` by `~/.zshrc`) | not used for builds |
| Android Studio | 2026.2.1 Rabbit 1, build AI-262.9437.185.2621.16467767; tarball sha256 `f8775c67cf899d9133712a2d7ee3ef7231e07fb16dbe0544c47e5f5babd5931b` | installed 2026-10-11 in `~/.local/opt/android-studio` (3.6 GB) |
| JBR (JDK bundled with Android Studio) | OpenJDK 25.0.3 (build 25.0.3+-15898627-b508.16) | the JDK for Gradle and Kotlin builds (D-0033) |
| Server JDK (GPU server) | Eclipse Temurin 25.0.4.1+1 LTS, tarball sha256 `dbb698396d478e7fa2b1e50f4103324b2a99b90569ee27c33f2261f9215cf41e` | installed 2026-10-16 in `~/.local/opt/jdk-25.0.4.1+1` (303 MB, no sudo) to build and run the replay runner on the server (D-0108); Gradle 9.8.0 and the build's libraries in `~/.gradle` (690 MB) |
| Android SDK | platform android-37.0, build-tools 36.0.0, platform-tools 37.0.1 (adb 1.0.41) | installed by the team through the Android Studio first-run wizard in `~/Android/Sdk` (4.2 GB) |
| TeX Live | 2026 (pdfTeX 1.40.29), Fedora packages texlive-scheme-medium svn54074-2.fc44 and latexmk 4.88-1.fc44 | the project report in `report/` (installed 2026-10-16, about 3 GiB); the `background` package is not in the medium scheme, so `report/main.tex` draws the same border with eso-pic |
| IEEEtran class and style | 1.8b, Fedora package texlive-ieeetran svn59672-3.fc44 (installed 2026-10-16, 2 MiB) | the paper in `paper/` |

## GPU server (college workstation, D-0077)

| Item | Version | Notes |
|---|---|---|
| Windows | 11 Pro for Workstations, build 26200.9457 | |
| NVIDIA driver (Windows) | 596.51 (CUDA 13.2); `nvidia-smi` inside WSL 595.76 | never installed inside WSL |
| WSL | 2.7.14.0, kernel 6.18.33.2-2, WSLg 1.0.73.2 | `.wslconfig` of `docs/11 §2.4` |
| Ubuntu (WSL) | 24.04.5 LTS, image `ubuntu-24.04.5-wsl-amd64.wsl`, sha256 `bb415d824822c4b878125729af451a5d18fb13d1cf5cbed9a7393ad64ac6039e` | installed 2026-10-12 on C: with a 300 GB virtual disk |
| uv | 0.12.21 | `~/.local/bin` |
| Python | 3.12.14 (uv-managed) | |
| OpenSSL, curl, systemd (Ubuntu packages) | OpenSSL 3.0.13, curl 8.5.0, systemd 255.4-1ubuntu8.17 | the certificate (D-0088), downloads, the user services and linger |
| Docker Desktop (Windows, installed before the project) | 4.93.0 | not used by the project; it shares the WSL2 virtual machine and its memory cap |
| cloudflared (Windows) | 2026.10.0 | the team's quick-tunnel test only (E-05-06, D-0081) |
| cloudflared (WSL) | 2026.10.0, `cloudflared-linux-amd64` from the GitHub release, sha256 `d33ff2d14475178d2012c2c56beba87389ac5ded27649519f198a7d3134a99db` (as listed in the release) | `~/.local/bin/cloudflared`; the temporary quick tunnel for laptop tests (D-0226) |

## Python (server workspace)

The full tree is in `server/uv.lock`. Step 5 adds the vision stack and vLLM below.

| Package | Version | Index or source | Since |
|---|---|---|---|
| Python | 3.12.14 (uv-managed, `server/.python-version`) | uv python downloads | Step 1 |
| uv_build (build backend of the workspace members) | 0.12.21 (built into uv) | PyPI | Step 1 |
| numpy | 2.5.4 | PyPI | Step 1 |
| scipy | 1.18.1 | PyPI | Step 1 |
| pydantic | 2.14.0 (pydantic-core 2.50.0) | PyPI | Step 1 |
| matplotlib | 3.11.2 | PyPI | Step 1 |
| pillow (direct dependency of `beliefnav-map` from Step 7 and `beliefnav-need` from Step 12; already installed through matplotlib) | 12.3.0 | PyPI | Step 7 |
| pytest (dev) | 9.1.1 | PyPI | Step 1 |
| hypothesis (dev) | 6.168.5 | PyPI | Step 1 |
| jsonschema (dev) | 4.26.0 | PyPI | Step 1 |
| ruff (dev) | 0.17.0 | PyPI | Step 1 |
| fastapi | 0.143.0 (with starlette 1.7.0, anyio 4.15.1, annotated-doc 0.0.5, opentelemetry-api 1.45.1) | PyPI | Step 3 |
| python-multipart | 0.0.32 | PyPI | Step 3 |
| uvicorn | 0.54.0 | PyPI | Step 5 |
| httpx (dev, FastAPI test client) | 0.28.1 | PyPI | Step 3 |
| torch (optional `llm` group, CPU wheels) | 2.14.1+cpu | download.pytorch.org/whl/cpu | Step 3 |
| transformers (optional `llm` group) | 5.19.0 (with tokenizers 0.23.3, safetensors 0.8.0, huggingface-hub 2.2.0) | PyPI | Step 3 |
| torch (optional `gpu` group, server only, D-0082) | 2.14.1+cu130 (kernels sm_75 to sm_120; triton 3.8.0) | download.pytorch.org/whl/cu130 | Step 5 |
| CUDA libraries bundled by the cu130 wheel | runtime 13.0.96, cuBLAS 13.1.1.3, cuDNN 9.24.0.43, NCCL 2.30.7, cuSPARSELt 0.8.1, nvJitLink 13.4.92 | PyPI (nvidia-*) | Step 5 |
| transformers (optional `gpu` group) | 5.19.0, as in `llm` | PyPI | Step 5 |
| torchvision (`gpu` group) | 0.29.1+cu130 | download.pytorch.org/whl/cu130 | Step 5 |
| pycolmap (`gpu` group, CPU build: the pipeline uses learned features, so COLMAP's CUDA SIFT and MVS are not needed yet; also in `dev` so CI runs the localization tests, Step 9) | 4.2.1 | PyPI | Step 5 |
| romav2, fused-local-corr, einops (`gpu` group) | 2.0.1, 0.2.4, 0.8.2 | PyPI | Step 9 |
| PyAV (`gpu` group; reads the recording-path MP4: video frames and the custom pose track) | 19.0.1 | PyPI | Step 6 |
| scikit-image (`beliefnav-map`; walkable mask cleaning and skeleton of the navigation graph, S7.7) | 0.26.0 | PyPI | Step 7 |
| tifffile, imageio, lazy-loader (scikit-image dependencies; tifffile and imageio held by a workspace constraint to releases at least two weeks old) | 2026.9.20, 2.38.0, 0.6 | PyPI | Step 7 |
| PoseLib (`gpu` group) | 2.0.5 | PyPI | Step 5 |
| kornia (`gpu` group) | 0.8.3 (kornia-rs 0.2.0) | PyPI | Step 5 |
| hloc (`gpu` group) | 1.5, git commit `c13273bd0ecc2917a35910fd843712a1c6243193` | github.com/cvg/Hierarchical-Localization | Step 5 |
| LightGlue with ALIKED (`gpu` group) | git commit `eb42fee2d71449efb0aa5c10549752b5d75384d8` | github.com/cvg/LightGlue | Step 5 |
| docTR (`gpu` group, D-0083) | 1.1.1a0, git commit `434145cdd7dc475a6d642e11300d38c9fbc5248b` | github.com/mindee/doctr | Step 5 |
| MegaLoc code (loaded through torch.hub) | git commit `5fe0dd697c4a70ba3e23607f6716ab3c606b16db` | github.com/gmberton/MegaLoc | Step 5 |
| OpenCV, h5py, onnx (through hloc and docTR; h5py also in `dev` for the localization tests, Step 9) | opencv-python 5.0.0.93, h5py 3.16.0, onnx 1.23.2 | PyPI | Step 5 |
| vLLM (own environment `server/vllm-env`, D-0084) | 0.31.0 with torch 2.13.0+cu130, torchvision 0.28.0, triton 3.7.1, transformers 5.17.0, flashinfer-python 0.7.0.post1, huggingface-hub 1.33.0 (full tree in `server/vllm-env/uv.lock`) | PyPI (CUDA 13.0 wheels) | Step 5 |

## Kotlin and Android

The version catalog `apps/android/gradle/libs.versions.toml` holds these versions. AR rendering uses OpenGL ES 3 from the platform, with no rendering library (D-0182).

| Component | Version | Since |
|---|---|---|
| Gradle (wrapper) | 9.8.0, distribution sha256 `bafd5ce9cfaea0fbccfdc8439a1ac42fbd4cd9c89dc9a988228d8a2639a58e6c` | Step 1 |
| JDK for builds | Android Studio JBR 25.0.3 (laptop), Temurin 25 (CI); bytecode and JDK API level 17 | Step 1 |
| Kotlin (Gradle plugin, stdlib, serialization plugin) | 2.4.20 | Step 1 |
| kotlinx-serialization-json | 1.11.0 | Step 1 |
| JUnit (BOM, Jupiter) | 6.1.3 | Step 1 |
| ktlint (CLI, run through Gradle) | 1.8.0 | Step 1 |
| Android Gradle Plugin (built-in Kotlin) | 9.4.1 | Step 4 |
| Android SDK levels | compileSdk 37, targetSdk 37, minSdk 30 (D-0067) | Step 4 |
| Jetpack Compose BOM (Material 3, UI) | 2026.09.00 | Step 4 |
| AndroidX Activity Compose | 1.13.0 | Step 4 |
| AndroidX Core KTX | 1.19.1 | Step 4 |
| AndroidX Navigation Compose | 2.10.2 | Step 4 |
| AndroidX Lifecycle (runtime and view model Compose) | 2.11.0 | Step 4 |
| AndroidX DataStore Preferences | 1.2.1 | Step 4 |
| Compose Material Icons Core | 1.7.8 (from the Compose BOM) | Step 4 |
| kotlinx-coroutines-test (app unit tests) | 1.11.0 | Step 4 |
| OkHttp (`net` module: localize and bundle client), with `okhttp-tls` and `mockwebserver3` for tests | 5.5.0 | Step 10 |
| Compose UI test, JUnit 4 and accessibility checks (device tests) | 1.12.1 (from the Compose BOM) | Step 4 |
| AndroidX Test runner | 1.7.0 | Step 4 |
| AndroidX Test JUnit extension | 1.3.0 | Step 4 |
| Accessibility Test Framework for Android | 4.1.1 | Step 4 |
| ARCore SDK (`com.google.ar:core`) | 1.56.0 | Step 4 |
| kotlinx-coroutines-core (`ar` module) | 1.11.0 | Step 4 |
| ML Kit text recognition (`com.google.mlkit:text-recognition`, Latin model bundled) | 16.0.1 | Step 4 |
| ML Kit barcode scanning (`com.google.mlkit:barcode-scanning`, model bundled) | 17.3.0 | Step 10 (D-0185) |
| Plus Jakarta Sans (variable font, `res/font/plus_jakarta_sans.ttf`) | google/fonts commit `8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5` (2026-03-12), sha256 `89b3fb38aa0d275d7a731d0d817a4f1622b316b4d7fbdedcf02ee9099ff68bc8` | Step 12 (D-0212) |

## Web (Map Studio)

Map Studio (`apps/map-studio`), pinned exactly in `package.json` and `package-lock.json`; each the newest release at least two weeks old on 2026-10-16. `.npmrc` sets `legacy-peer-deps` (npm 10 crashes on optional peer sets; every required peer is listed).

| Package | Version | Since |
|---|---|---|
| Node.js (GPU server, user-local in `~/.local/opt/node-v22.23.3-linux-x64`, tarball sha256 `df450af8...`, D-0131; CI the same) | 22.23.3 LTS | Step 8 |
| react, react-dom | 19.3.0 | Step 8 |
| three | 0.186.1 | Step 8 |
| vite | 8.3.2 | Step 8 |
| @vitejs/plugin-react | 6.1.1 | Step 8 |
| typescript (6.x: typescript-eslint supports up to 6.0) | 6.0.3 | Step 8 |
| eslint, @eslint/js | 10.11.0, 10.0.1 | Step 8 |
| typescript-eslint | 8.71.0 | Step 8 |
| eslint-plugin-react-hooks | 7.1.1 | Step 8 |
| globals | 17.13.0 | Step 8 |
| prettier | 3.9.9 | Step 8 |
| vitest, jsdom | 5.0.3, 30.1.1 | Step 8 |
| @testing-library/react, @testing-library/dom | 16.3.3, 10.4.2 | Step 8 |
| @types/react, @types/react-dom, @types/three, @types/node | 19.3.0, 19.3.0, 0.186.0, 22.20.4 | Step 8 |

## Models

Every model used by the server or the phone, with the exact checkpoint and its sha256. Filled from Step 3 (small CPU models for development) and Step 5 (server models).

| Model | Role | Checkpoint (repository and revision) | sha256 | Licence | Since |
|---|---|---|---|---|---|
| Qwen2.5-0.5B-Instruct | need expansion and yes/no scoring on the laptop CPU (development) | `Qwen/Qwen2.5-0.5B-Instruct` @ `7ae557604adf67be50417f59c2c2f167def9a775` | `model.safetensors` fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe | Apache-2.0 | Step 3 |
| multilingual-e5-small | need retrieval embeddings on the laptop CPU (development) | `intfloat/multilingual-e5-small` @ `614241f622f53c4eeff9890bdc4f31cfecc418b3` | `model.safetensors` 1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477 | MIT | Step 3 |
| ALIKED n16 | local features (mapping and localization) | LightGlue release `v0.1_arxiv`, `aliked-n16.pth` | 5be8704840ed662d9d8c561bf7279c222092674e7eb05fd0feab94899e9d82f2 | BSD-3-Clause | Step 5 |
| LightGlue for ALIKED | feature matching | LightGlue release `v0.1_arxiv`, `aliked_lightglue.pth` | d975e965b105311a6143194852297dff4f02aea5cc2e10cecfed966ca0e22503 | Apache-2.0 | Step 5 |
| MegaLoc | image retrieval | `gberton/MegaLoc` @ `a0f34722c4297ff787e022433799250180860af7` | `model.safetensors` d4f9f2bcb60018f91eb6a8e061ed054fd55654e10c2569cf13841ea986ffb4f8 | MIT | Step 5 |
| RoMa v2 (installed, off, D-0151) | dense matching fallback | `romav2` 2.0.1 from PyPI, weights `romav2.0.1.pt` from release v2.0.1 | 1557dec0d21b62366465f7ff4d5fdf228cc695d0582e196ad2b80e05230828b7 | MIT | Step 9 |
| SALAD (evaluation only, D-0147) | retrieval comparison | `serizba/salad` @ `6aede13a3f6c25750bf7fde10209c06cb73060bb`, `dino_salad.ckpt` | 6b3f1720954293e83da6966c5cfcfc6713200d7fefadcca76fc51aeb80b3cada | GPL-3.0 | Step 9 |
| BoQ DINOv2 12288 (evaluation only) | retrieval comparison | `amaralibey/Bag-of-Queries` @ `1a4965ea7dfd9bd0dd846adf7a0e430f68101d12`, `dinov2_12288.pth` | d72ee0ce899e2790be6cf6d1d57f75dfad0c76475bd2198e6dc0c3f0221b3583 | MIT | Step 9 |
| DINOv2 ViT-B/14 (evaluation only) | backbone of SALAD and BoQ | `facebookresearch/dinov2` @ `7764ea0f912e53c92e82eb78a2a1631e92725fc8`, `dinov2_vitb14_pretrain.pth` | 0b8b82f85de91b424aded121c7e1dcc2b7bc6d0adeea651bf73a13307fad8c73 | Apache-2.0 | Step 9 |
| SuperPoint and its LightGlue (evaluation only) | local feature comparison | LightGlue release `v0.1_arxiv`, `superpoint_v1.pth` | 52b6708629640ca883673b5d5c097c4ddad37d8048b33f09c8ca0d69db12c40e | Magic Leap non-commercial (weights) | Step 9 |
| NetVLAD VGG16 Pitts30K (evaluation only, S13.4) | B-classic retrieval baseline (docs/09 §3.2) | hloc mirror `cvg-data.inf.ethz.ch/hloc/netvlad/Pitts30K_struct.mat` | a67d9d897d3b7942f206478e3a22a4c4c9653172ae2447041d35f6cb278fdc67 (555 MB, `$BELIEFNAV_DATA/models/netvlad`) | the authors' research weights; code adapted from hloc (Apache-2.0) | Step 13 |
| Doppelgangers classifier | look-alike check, S6.4 variant (research only) | doppelgangers.cs.cornell.edu `checkpoint.tar.gz` (sha256 5048d78cc3a86e26e17a50b8e4dddd50bff9c31f0cf002bd76b4e2461490f787), code `RuojinCai/doppelgangers` @ `b372942bd2ba05cbda7d251ecb36ceb2fb28c07c` | `doppelgangers_classifier_loftr.pt` a2c72917d9435e0f1d82a28fa3072138064455561167ae125a6a8ad1ae8bd55d | MIT | Step 6 |
| OWLv2 base patch16 ensemble | open-vocabulary POI proposals for review (S7.11, D-0119) | `google/owlv2-base-patch16-ensemble` @ `cfd3195ba4ea9592eec887ded089f4c08eff231d` | `model.safetensors` e1e130b9e404cf91a75ad45644c1da9d7fa5284085eecc864266a6923efb99e7 | Apache-2.0 | Step 7 |
| LoFTR outdoor | matches for the Doppelgangers classifier (research only) | `zju3dv/LoFTR` README, Google Drive `outdoor_ds.ckpt`, run with kornia 0.8.3 | `outdoor_ds.ckpt` 21f5bec5968178e8bc8b7633441836fe5de4f47d861dd2cd7dc38e271b0479ec | Apache-2.0 | Step 6 |
| docTR FAST base | text detection (door plates) | docTR release weights `fast_base-688a8b34.pt` | 688a8b3489e9f5d0290c476c6272ec3b18de3ee646c8a0dc158203b1a9c62ace | Apache-2.0 | Step 5 |
| docTR CRNN VGG16-BN | text recognition (door plates) | docTR release weights `crnn_vgg16_bn-0417f351.pt` | 0417f3511f5c75369bdcbe06539853b9c2d170aa3baceb2acc454c775ddac087 | Apache-2.0 | Step 5 |
| Qwen3-VL-8B-Instruct AWQ 4-bit (compared in E-05-03; picked by the tie-break, not used, D-0086) | need expansion and scoring, image verification and captions (server) | `cyankiwi/Qwen3-VL-8B-Instruct-AWQ-4bit` @ `87196f7771efdd7022a8d8f094ac6e063bf87f5c` | shards 1 and 2: bd4c8635d2ab6928b37d148da682cdb86c3afd0b9cf332f232f23ebe550bd7a0, d692eef3b7a93d3631b95c4385f6a3778ef787b82073bc64004d4972aa1f61b4 | Apache-2.0 | Step 5 |
| Qwen3-VL-8B-Instruct FP8 (resident, D-0086) | need expansion and scoring, image verification and captions (server) | `Qwen/Qwen3-VL-8B-Instruct-FP8` @ `9cdc6310a8cb770ce18efaf4e9935334512aee45` | shards 1 and 2: e2dea2e85e643ef7045c31a485a426631a1e0a84e463f8b2c7e9c6682a06eafd, 3dc64ec934af27a7007d265014e907aff9e16658d409e5cd4cf79869bf2bd8c1 | Apache-2.0 | Step 5 |
| Qwen3-8B FP8 (D-0016 comparison only) | text-only need scoring | `Qwen/Qwen3-8B-FP8` @ `220b46e3b2180893580a4454f21f22d3ebb187d3` | shards 1 and 2: 83bb444edc7d4a1ed91ab67ad19620e2ed74724cdd62ede330fcaa7748c64404, c59d27856ca358b24770802ea52f1785258830f61ff3ac72a4b3896fad648f9b | Apache-2.0 | Step 5 |

## Prompt templates

| Template | Version | File | Since |
|---|---|---|---|
| need scoring (yes/no) | v1, sha256 7ba03e751442a497cb6862e700625dd3948894476ccaed7f235d60ae5335e8b5 | `server/need/src/beliefnav_need/prompts/score-v1.txt` | Step 3 |
| need expansion | v1, sha256 d0dde7ff3898a3410d06156ee05d8c892b1f62c34f936ee4d13ee999325ab2f4 | `server/need/src/beliefnav_need/prompts/expand-v1.txt` | Step 3 |
| plate reading (vision-language model) | plates-v1, sha256 1556026e8aef1cb8e76d458eb4486fb1a0e5c386bebfd6df5e9a6199c8d97bb1 of `TextAnchorConfig.vlm_prompt` | `server/beliefnav_core/src/beliefnav_core/config/components.py` | Step 8 (D-0138) |
| need drafting, named places | v1, sha256 edbb9b3662c99b507fdfc4dadbde9386f785752ffecac115ce79f02f052011d3 | `server/need/src/beliefnav_need/prompts/draft-named-v1.txt` | Step 12 (D-0203) |
| need drafting, kinds of need | v1, sha256 98580efd6d70fb253b26419d432b410e69c72f20867d903b384d4d108b835be1 | `server/need/src/beliefnav_need/prompts/draft-need-v1.txt` | Step 12 (D-0203) |
| arrival check (vision-language model) | v1, sha256 9affdf1854c2bc7a38b45dcbbfb8256dafc4007ede0bd08c0853c4e268bc0822 | `server/need/src/beliefnav_need/prompts/verify-v1.txt` | Step 12 (D-0209) |
| place proposal captions (vision-language model) | v1, sha256 e473f2f8d1cac17051c206b141ca9ff559ac1e64119ed3239a4ab37e66c4a4d5 | `server/need/src/beliefnav_need/prompts/propose-v1.txt` | Step 12 (D-0201) |
