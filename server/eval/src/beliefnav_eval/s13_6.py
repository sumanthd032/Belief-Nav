"""S13.6, system costs (docs/09 §7): latency breakdown, bandwidth, battery,
and GPU load with 1, 4 and 8 simulated clients.

- Latency per query from the phone's live reports (campus day): JPEG encode
  on the phone, the server's retrieval, matching and PnP, and the network as
  the round trip less the server's total.
- Bandwidth: query bytes up and answer bytes down per minute of live
  localization, at the rate the phone sent.
- Battery and heat: the T1 run of E-10-13 (laptop data), quoted.
- GPU load: held-out query frames (E-09-01) sent to the live ``/v1/localize``
  by ``clients`` threads at once, each as fast as answers come back, with a
  temporary device key revoked afterwards: answers per second, latency, and
  the GPU memory in use. Run it when nobody uses the app.

Run from ``server/``:
    ~/.local/bin/uv run --env-file ~/.config/beliefnav/server.env \\
        python -m beliefnav_eval.s13_6 --out DIR [--load]
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import numpy as np

from beliefnav_core.config import Config


class S136Config(Config):
    reports: str = "device/SM-A566E"
    # Live reports with answers (E-10-01 to E-10-05).
    report_names: tuple[str, ...] = (
        "live-SM-A566E-20261024-073903.json",
        "live-SM-A566E-20261024-074804.json",
    )
    # E-10-13 (T1 at home, 31.9 min of guidance, battery 80 to 72%).
    t1_minutes: float = 31.9
    t1_battery_drop_pct: float = 8.0
    t1_thermal_status_max: int = 0
    clients: tuple[int, ...] = (1, 4, 8)
    queries_per_client: int = 30
    gt_dir: str = "experiments/s9_gt_ref"
    url: str = "https://127.0.0.1:8443/v1/localize"
    cert: str = "~/.config/beliefnav/tls/server.crt"
    width_px: int = 640
    jpeg_quality: int = 90


def data_root() -> Path:
    return Path(os.environ.get("BELIEFNAV_DATA", "~/bn-data")).expanduser()


def latency_and_bandwidth(cfg: S136Config) -> dict:
    enc, net, srv, ret, mat, pnp, up, down, spans = [], [], [], [], [], [], [], [], []
    for name in cfg.report_names:
        rep = json.loads((data_root() / cfg.reports / name).read_text())
        sent = []
        for r in rep["records"]:
            sent.append(r["sent_unix_ms"])
            up.append(r["jpeg_bytes"])
            resp = r.get("response")
            if not resp or r.get("status") != 200:
                continue
            lat = resp["latency_ms"]
            enc.append(r["encode_ms"])
            srv.append(lat["total"])
            ret.append(lat["retrieval"])
            mat.append(lat["matching"])
            pnp.append(lat["pnp"])
            net.append(max(r["rtt_ms"] - lat["total"], 0.0))
            down.append(len(json.dumps(resp)))
        spans.append((max(sent) - min(sent)) / 60000.0)

    def stats(x):
        return {
            "p50": float(np.median(x)),
            "p95": float(np.percentile(x, 95)),
            "n": len(x),
        }

    minutes = sum(spans)
    return {
        "latency_ms": {
            "phone encode": stats(enc),
            "network": stats(net),
            "server retrieval": stats(ret),
            "server matching": stats(mat),
            "server PnP": stats(pnp),
            "server total": stats(srv),
        },
        "bandwidth": {
            "minutes": minutes,
            "queries_per_min": len(up) / minutes,
            "up_kb_per_min": sum(up) / 1000.0 / minutes,
            "down_kb_per_min": sum(down) / 1000.0 / minutes,
            "query_kb_p50": float(np.median(up)) / 1000.0,
        },
    }


def gpu_memory_mb() -> float:
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip().splitlines()[0])


def load_test(cfg: S136Config, key: str, map_version: str) -> dict:
    from beliefnav_eval.localize_eval import query, spaced

    rows = [
        json.loads(x)
        for x in (data_root() / cfg.gt_dir / "gt.jsonl").read_text().splitlines()
        if x.strip()
    ]
    frames = [query(r, cfg.width_px, cfg.jpeg_quality) for r in spaced(rows, 2.0)]
    ctx = ssl.create_default_context(cafile=os.path.expanduser(cfg.cert))
    boundary = "beliefnavload"

    def post(jpeg: bytes, meta, device: str = "load-0") -> float:
        # One device per client: the API keeps one request in flight per
        # device and answers an older one with 410 (replaced).
        m = meta.model_copy(
            update={
                "map_version": map_version,
                "request_id": uuid.uuid4(),
                "device_id": device,
            }
        )
        body = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="meta"\r\n\r\n'
                f"{m.model_dump_json()}\r\n--{boundary}\r\n"
                'Content-Disposition: form-data; name="image"; filename="q.jpg"\r\n'
                "Content-Type: image/jpeg\r\n\r\n"
            ).encode()
            + jpeg
            + f"\r\n--{boundary}--\r\n".encode()
        )
        rq = urllib.request.Request(
            cfg.url,
            data=body,
            method="POST",
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "X-API-Key": key,
            },
        )
        t = time.perf_counter()
        with urllib.request.urlopen(rq, context=ctx, timeout=60) as resp:
            resp.read()
        return (time.perf_counter() - t) * 1000.0

    post(*frames[0])  # warm
    out = {}
    for n in cfg.clients:
        lat: list[float] = []
        mem = [gpu_memory_mb()]
        lock = threading.Lock()

        errors: list[str] = []

        def worker(
            c: int, lat: list[float], errors: list[str], lock: threading.Lock
        ) -> None:
            for i in range(cfg.queries_per_client):
                try:
                    ms = post(*frames[(c * 17 + i) % len(frames)], device=f"load-{c}")
                except urllib.error.HTTPError as e:
                    with lock:
                        errors.append(str(e.code))
                    continue
                with lock:
                    lat.append(ms)

        threads = [
            threading.Thread(target=worker, args=(c, lat, errors, lock))
            for c in range(n)
        ]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        while any(t.is_alive() for t in threads):
            mem.append(gpu_memory_mb())
            time.sleep(0.5)
        wall = time.perf_counter() - t0
        out[str(n)] = {
            "answers_per_s": len(lat) / wall,
            "latency_p50_ms": float(np.median(lat)),
            "latency_p95_ms": float(np.percentile(lat, 95)),
            "gpu_memory_max_mb": max(mem),
            "requests": len(lat),
            "errors": errors,
        }
        print(n, out[str(n)])
    return out


def run(out: Path, cfg: S136Config, load: bool, exp_id=None) -> dict:
    doc = {
        "config": cfg.model_dump(),
        **latency_and_bandwidth(cfg),
        "battery": {
            "minutes": cfg.t1_minutes,
            "drop_pct": cfg.t1_battery_drop_pct,
            "drop_pct_per_30_min": cfg.t1_battery_drop_pct / cfg.t1_minutes * 30.0,
            "thermal_status_max": cfg.t1_thermal_status_max,
            "source": "E-10-13",
        },
    }
    if load:
        doc["gpu_load"] = with_temporary_key(cfg)
    out.mkdir(parents=True, exist_ok=True)
    (out / "s13_6.json").write_text(json.dumps(doc, indent=1) + "\n")
    if exp_id:
        from beliefnav_core.experiment import run_manifest, write_run_json

        write_run_json(run_manifest(exp_id, {"s13_6": cfg}), out)
    return doc


def with_temporary_key(cfg: S136Config) -> dict:
    from beliefnav_api.keys import DEFAULT_PATH, KeyStore
    from beliefnav_core.mapstore import MapStore

    store = KeyStore(DEFAULT_PATH)
    entry, key = store.issue("s13-6-load-test")
    try:
        version = MapStore(data_root() / "maps").current("bmsce_pj")
        return load_test(cfg, key, version)
    finally:
        store.revoke(entry.key_id)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--load", action="store_true", help="also the GPU load test")
    ap.add_argument("--exp-id", default=None)
    a = ap.parse_args(argv)
    doc = run(a.out, S136Config(), a.load, a.exp_id)
    print(json.dumps({k: v for k, v in doc.items() if k != "config"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
