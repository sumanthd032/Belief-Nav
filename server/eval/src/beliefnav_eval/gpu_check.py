"""Server platform check P0.1 (docs/10): the GPU, a bf16 matmul benchmark and
the disk budget seen from Windows.

Run from ``server/`` on the GPU server, in the gpu environment:
    uv run --group gpu python -m beliefnav_eval.gpu_check

The benchmark times square bf16 matmuls with CUDA events after a warm-up and
reports the median rate. A matmul of two n by n matrices costs 2 n^3 floating
point operations. Free space on C: comes from Windows, because ``df`` inside
WSL sees only the virtual disk and its cap (docs/11 section 2.4).
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import statistics
import subprocess
from pathlib import Path

from beliefnav_core.config.base import Config
from beliefnav_core.paths import repo_root
from beliefnav_eval.reporting import Report, record


class GpuCheckConfig(Config):
    expected_capability: tuple[int, int] = (12, 0)
    sizes: tuple[int, ...] = (4096, 8192, 16384)
    warmup: int = 5
    repeats: int = 20
    # The WSL disk cap (docs/11 section 2.4); C: must have more free than this.
    wsl_cap_gb: float = 300.0


def matmul_tflops(n: int, seconds: float) -> float:
    return 2.0 * n**3 / seconds / 1e12


def windows_free_gb(drive: str = "C") -> float | None:
    """Free space on a Windows drive, or None outside WSL."""
    exe = shutil.which("powershell.exe")
    if exe is None:
        return None
    out = subprocess.run(
        [exe, "-NoProfile", "-Command", f"(Get-PSDrive {drive}).Free"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return int(out.stdout.strip()) / 1e9


def bench(n: int, cfg: GpuCheckConfig) -> float:
    import torch

    a = torch.randn(n, n, device="cuda", dtype=torch.bfloat16)
    b = torch.randn(n, n, device="cuda", dtype=torch.bfloat16)
    for _ in range(cfg.warmup):
        a @ b
    torch.cuda.synchronize()
    times = []
    for _ in range(cfg.repeats):
        start = torch.cuda.Event(enable_timing=True)
        end = torch.cuda.Event(enable_timing=True)
        start.record()
        a @ b
        end.record()
        end.synchronize()
        times.append(start.elapsed_time(end) / 1e3)
    return matmul_tflops(n, statistics.median(times))


def run(cfg: GpuCheckConfig, report_dir: Path) -> dict:
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available: is the gpu group installed?")
    cap = torch.cuda.get_device_capability()
    props = torch.cuda.get_device_properties(0)
    rates = {n: bench(n, cfg) for n in cfg.sizes}
    free_gb = windows_free_gb()
    res = {
        "gpu": props.name,
        "vram_mib": props.total_memory // 2**20,
        "capability": list(cap),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version(),
        "arch_list": torch.cuda.get_arch_list(),
        "python": platform.python_version(),
        "kernel": platform.release(),
        "bf16_tflops": {str(n): round(r, 1) for n, r in rates.items()},
        "windows_c_free_gb": None if free_gb is None else round(free_gb, 1),
        "wsl_cap_gb": cfg.wsl_cap_gb,
    }
    res["pass"] = bool(
        tuple(cap) == tuple(cfg.expected_capability)
        and all(r > 0 for r in rates.values())
        and free_gb is not None
        and free_gb > cfg.wsl_cap_gb
    )
    record(
        "E-05-01",
        {"gpu_check": cfg},
        res,
        {"data": "none (synthetic matrices)", "machine": props.name},
    )
    rep = Report()
    rep.add(
        "## E-05-01 Server platform check (P0.1)",
        "",
        f"{props.name}, torch {torch.__version__} (CUDA {torch.version.cuda}), "
        f"Python {platform.python_version()}, WSL kernel {platform.release()}.",
        "",
    )
    rep.table(
        ["measure", "value"],
        [
            ["compute capability", f"{cap[0]}.{cap[1]}"],
            ["VRAM", f"{res['vram_mib']} MiB"],
            ["kernel architectures in the wheel", ", ".join(res["arch_list"])],
            *[
                [f"bf16 matmul {n} x {n}, median", f"{r:.1f} TFLOPS"]
                for n, r in rates.items()
            ],
            [
                "free on Windows C:",
                "not in WSL" if free_gb is None else f"{free_gb:.0f} GB",
            ],
            ["WSL disk cap", f"{cfg.wsl_cap_gb:.0f} GB"],
            ["pass", res["pass"]],
        ],
    )
    text = "\n".join(rep.lines)
    (report_dir / "step05_gpu.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-dir", type=Path, default=repo_root() / "server/eval/reports"
    )
    args = parser.parse_args()
    res = run(GpuCheckConfig(), args.report_dir)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
