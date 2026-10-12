# Step 5 teaching note: the GPU server, the shared model and the API

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain what runs on the college server, how we chose the model, and why two findings changed the plan.*

## 1. What Step 5 built, and why it matters
Step 5 turned the college workstation into BeliefNav's server:
- **a repeatable setup**: Ubuntu inside Windows (WSL2), the Python stack, PyTorch built for the Blackwell GPU, all written as a skill (`setup-server`) that a new session can follow;
- **the vision stack** that mapping (Step 7) and localization (Step 9) use: SfM, local features and matching, PnP, image retrieval and text reading, each checked on the GPU;
- **one shared vision-language model** (Qwen3-VL-8B-Instruct, FP8) that scores needs and answers questions about images, served by vLLM;
- **the API online**: `/healthz`, `/v1/need` and `/v1/verify` over TLS, as background services that restart on their own, with a key per device;
- **a health check** that reads the whole server in 5 seconds.

Why it matters: from Step 6 on, every map is built here and every phone query is answered here. The phone is only as good as this machine's answers and how fast they arrive.

## 2. How it works

**Windows, Ubuntu and the GPU.** The machine runs Windows. Ubuntu runs inside it as WSL2, a light virtual machine. The NVIDIA driver lives on Windows, and Ubuntu reaches the GPU through it. Ubuntu's disk is capped at 300 GB. A Windows task started at sign-in keeps Ubuntu running, and Ubuntu's own service manager (systemd) starts our two services.

**Two Python environments.** The main one holds our code and PyTorch 2.14.1 for CUDA 13 (the `gpu` dependency group; the laptop and CI use the CPU version from the same lock file). vLLM pins its own PyTorch, so it lives in a second environment, `server/vllm-env`.

**The model and how it scores a need.** For each (need, place) pair the server asks: "Could this place satisfy the need? Answer Yes or No." vLLM returns the log-probabilities of the first answer token, and P(Yes) is the share of Yes against No. This is one tiny request per place, so 40 places take 0.17 s.

**Choosing the model fairly.** Before any server model scored a need, we wrote down the need set (240 training and 240 test needs) and the rules: the 4-bit and FP8 versions are compared on AUROC, and a text-only model of the same size must not beat the vision model by more than 0.03. The rules picked the 4-bit version on a near tie; the team chose FP8 openly, for its source (Qwen's own release) and speed (D-0086).

**The API.** `beliefnav_api.serve` fits the need pipeline on the model once (about 11 minutes), caches the fitted state, and serves HTTPS on port 8443 with a self-signed certificate. The app will trust exactly that certificate (pinning). Every route but `/healthz` needs a per-device key; the server keeps only hashes of the keys. Windows blocks all incoming connections until the network decision.

**Key files to open.**
| Topic | File |
|---|---|
| Setup and repair | `.claude/skills/setup-server/SKILL.md` |
| Health check | `tools/server-health.sh`, `.claude/skills/server-health/SKILL.md` |
| The vLLM backend | `server/need/src/beliefnav_need/vllm.py` |
| The API service, keys | `server/api/src/beliefnav_api/serve.py`, `keys.py`, `app.py` |
| Services | `server/deploy/systemd/`, `server/deploy/install-services.sh` |
| The checks | `server/eval/src/beliefnav_eval/gpu_check.py`, `vision_check.py`, `step5_vlm.py`, `step5_calib.py` |
| Reports | `server/eval/reports/step05_*.md` |

## 3. Worked example with real numbers
**Why the calibrator lost ranking quality (E-05-04).** The model's raw P(Yes) separates relevant from irrelevant places with AUROC 0.967 on 9,601 test pairs. After the Step 3 calibrator, AUROC fell to 0.926. A calibrator that only rescales one score monotonically cannot change AUROC, so something else was going on.
- The Step 3 code clips P(Yes) to between 0.000001 and 0.999999 before taking log-odds. The 8B model is so sure of itself that **50.6%** of pairs lie beyond that clip, and all of them become ties. AUROC of the clipped score: **0.928**.
- The same one-feature calibrator with a clip of 1e-15 keeps **0.967** and reaches ECE **0.060**.
- The extra features (retrieval similarity, overlap) cost another 0.002. On the 118 pairs found by a room name, the separate model ranked them backwards in one run (AUROC 0.12), because their only informative feature was clipped flat.
The fix (D-0092, right after the close) takes the log-odds straight from the log-probs and keeps the fused model only where it beats the simple one on held-out needs. On the same kind of test (E-05-08, phrasing split) AUROC went from 0.927 to 0.967, ECE from 0.075 to 0.058, and the name-found pairs from 0.181 (backwards) to 0.865.

**The memory budget.** The FP8 model's weights are 10.2 GiB. At `--gpu-memory-utilization` 0.40 (13 GB) nothing was left for the KV cache; at 0.45 (14.3 GB), with images capped at about 1 megapixel, 3.5 GiB holds 25,700 tokens. The whole GPU shows 15.5 of 32 GB in use, and the vision checks ran beside it.

## 4. Likely examiner questions
- **Why one model for language and vision?** Memory and simplicity (D-0016). We checked the cost: a text-only model of the same size was not better (AUROC difference -0.003, 95% interval -0.016 to +0.009).
- **Why FP8 and not 4-bit?** Both fit and scored within 0.01 AUROC. FP8 is the vendor's own release, ran the need set 26% faster and starts in half the time. The pre-registered tie-break picked 4-bit; the team overruled it openly and both results are kept.
- **How do you know the GPU software really uses Blackwell?** The wheel lists sm_120 kernels, the capability reads 12.0, and a bf16 matmul runs at about 140 TFLOPS.
- **Is the server exposed to the internet?** No. Windows blocks inbound connections, vLLM listens only inside the machine, and the API needs TLS plus a per-device key. The inbound rule is added only after the network decision.
- **What happens after a power cut?** Someone signs in once over remote desktop; the keep-alive task starts Ubuntu and systemd starts both services. The health check confirms it.
- **Do you send data to a cloud AI?** No. The model runs on the college server; there are no provider API keys anywhere (`PRIVACY.md`).

## 5. How to run and demonstrate it
On the server, inside Ubuntu:
```bash
~/beliefnav/tools/server-health.sh
curl --cacert ~/.config/beliefnav/tls/server.crt https://127.0.0.1:8443/healthz
journalctl --user -u beliefnav-api -u beliefnav-vllm -n 20
```
For a review: run the health check (20 PASS lines), show `/healthz` naming the model and its revision, then show `server/eval/reports/step05_vlm.md` (the model comparison) and `step05_calib.md` (the calibrator finding). A need request needs a device key; issue a temporary one with `python -m beliefnav_api.keys issue --device demo` and revoke it afterwards.

## 6. Words to know
- **WSL2**: Windows Subsystem for Linux; a light virtual machine running Ubuntu on Windows.
- **Blackwell, compute capability 12.0**: the GPU generation and its instruction-set version; software must include kernels for it (sm_120).
- **vLLM**: a server that runs language models fast and returns token log-probabilities.
- **FP8, AWQ 4-bit**: two ways to store model weights in fewer bits; FP8 uses 8-bit floats, AWQ 4-bit integers.
- **KV cache**: memory where the model keeps the attention state of the requests it is serving.
- **AUROC**: the chance that a relevant place gets a higher score than an irrelevant one; 0.5 is guessing, 1.0 is perfect.
- **ECE**: expected calibration error, how far stated probabilities are from observed frequencies.
- **Certificate pinning**: the app trusts one specific server key, not any certificate authority.
- **systemd user service, linger**: a background program managed by Ubuntu; linger keeps it running when nobody is signed in.
- **Pre-registration**: writing down the data and the decision rules before seeing the results.
