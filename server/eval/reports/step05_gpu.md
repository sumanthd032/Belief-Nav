## E-05-01 Server platform check (P0.1)

NVIDIA RTX PRO 4500 Blackwell, torch 2.14.1+cu130 (CUDA 13.0), Python 3.12.14, WSL kernel 6.18.33.2-microsoft-standard-WSL2.

| measure | value |
|---|---|
| compute capability | 12.0 |
| VRAM | 32622 MiB |
| kernel architectures in the wheel | sm_75, sm_80, sm_86, sm_90, sm_100, sm_120 |
| bf16 matmul 4096 x 4096, median | 149.7 TFLOPS |
| bf16 matmul 8192 x 8192, median | 139.7 TFLOPS |
| bf16 matmul 16384 x 16384, median | 134.6 TFLOPS |
| free on Windows C: | 690 GB |
| WSL disk cap | 300 GB |
| pass | True |

