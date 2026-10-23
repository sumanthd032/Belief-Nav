#!/usr/bin/env python3
"""Campus Wi-Fi round trips to the BeliefNav server (P3.6, S9.6, D-0165).

Run on a laptop joined to BMS_Students, once per spot (lift lobby, corridor
ends, near the stairs) on every mapped floor:

    python3 tools/latency_walk.py --floor 5 --spot "lift lobby"

Each run sends ``--n`` requests to ``/healthz`` over one kept-alive TLS
connection, times them, and appends one row per request to
``$BELIEFNAV_DATA/experiments/p36/rtt.csv`` (default ``~/bn-data``). The
server certificate is checked against its pinned SHA-256 fingerprint, so no
certificate file is needed. ``--summary`` prints p50 and p95 per floor and
spot from the file. Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.client
import os
import ssl
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

HOST = "10.127.10.230"
PORT = 8443
# SHA-256 of the server certificate (DER); the app pins its public key.
CERT_SHA256 = "12c450bf0712e23cd091344546c3fadb19aa5b0feaff24be0449a0ee954e9cc7"
FIELDS = ["utc", "floor", "spot", "i", "connect_ms", "rtt_ms", "status", "error"]


def out_path() -> Path:
    root = Path(os.environ.get("BELIEFNAV_DATA", Path.home() / "bn-data"))
    return root / "experiments" / "p36" / "rtt.csv"


def connect(
    host: str, port: int, timeout: float
) -> tuple[http.client.HTTPSConnection, float]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # checked below against the pin instead
    conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    t0 = time.perf_counter()
    conn.connect()
    connect_ms = (time.perf_counter() - t0) * 1000.0
    der = conn.sock.getpeercert(binary_form=True)
    if hashlib.sha256(der).hexdigest() != CERT_SHA256:
        conn.close()
        raise SystemExit("the server certificate does not match the pin: stop")
    return conn, connect_ms


def walk(a: argparse.Namespace) -> int:
    path = out_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    rows, rtts = [], []
    conn, connect_ms = None, None
    for i in range(a.n):
        row = {
            "utc": datetime.now(UTC).isoformat(),
            "floor": a.floor,
            "spot": a.spot,
            "i": i,
        }
        try:
            if conn is None:
                conn, connect_ms = connect(a.host, a.port, a.timeout)
                row["connect_ms"] = round(connect_ms, 2)
            t0 = time.perf_counter()
            conn.request("GET", "/healthz")
            resp = conn.getresponse()
            resp.read()
            rtt = (time.perf_counter() - t0) * 1000.0
            row.update(rtt_ms=round(rtt, 2), status=resp.status)
            rtts.append(rtt)
        except (TimeoutError, OSError, http.client.HTTPException) as e:
            row["error"] = type(e).__name__
            if conn is not None:
                conn.close()
            conn = None
        rows.append(row)
        time.sleep(a.gap_s)
    if conn is not None:
        conn.close()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)
    failed = sum(1 for r in rows if r.get("error"))
    if rtts:
        q = statistics.quantiles(rtts, n=20) if len(rtts) > 1 else [rtts[0]] * 19
        print(
            f"floor {a.floor}, {a.spot}: {len(rtts)} ok, {failed} failed;"
            f" p50 {statistics.median(rtts):.1f} ms, p95 {q[18]:.1f} ms"
        )
    else:
        print(f"floor {a.floor}, {a.spot}: no answer in {a.n} tries")
    print(f"rows appended to {path}")
    return 0


def summary() -> int:
    path = out_path()
    groups: dict[tuple[str, str], list[float]] = {}
    failed: dict[tuple[str, str], int] = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            k = (r["floor"], r["spot"])
            if r["rtt_ms"]:
                groups.setdefault(k, []).append(float(r["rtt_ms"]))
            else:
                failed[k] = failed.get(k, 0) + 1
    for k in sorted(set(groups) | set(failed)):
        v = sorted(groups.get(k, []))
        p95 = statistics.quantiles(v, n=20)[18] if len(v) > 1 else (v[0] if v else 0)
        p50 = statistics.median(v) if v else 0
        print(
            f"floor {k[0]:>2} {k[1]:24} n={len(v):4} failed={failed.get(k, 0):3}"
            f" p50={p50:7.1f} ms p95={p95:7.1f} ms"
        )
    every = [x for v in groups.values() for x in v]
    if every:
        print(
            f"all: n={len(every)} p50={statistics.median(every):.1f} ms"
            f" p95={statistics.quantiles(every, n=20)[18]:.1f} ms"
        )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--floor", help="floor number, for example 5")
    ap.add_argument("--spot", help="where you stand, for example 'lift lobby'")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--gap-s", type=float, default=0.2)
    ap.add_argument("--timeout", type=float, default=3.0)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--summary", action="store_true", help="p50 and p95 per spot")
    a = ap.parse_args()
    if a.summary:
        return summary()
    if not a.floor or not a.spot:
        ap.error("--floor and --spot are needed for a walk")
    return walk(a)


if __name__ == "__main__":
    raise SystemExit(main())
