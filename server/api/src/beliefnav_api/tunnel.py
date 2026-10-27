"""The quick tunnel as the API sees it (D-0226, D-0227).

Phones off the campus Wi-Fi reach the API through a Cloudflare quick tunnel
whose address changes whenever ``bn-quicktunnel`` restarts. ``/healthz``
reports the current address, read from cloudflared's metrics server, so a
phone on the campus path learns it before it leaves. Requests that came
through the tunnel are told apart for Map Studio, which stays campus-only.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from collections.abc import Callable

from starlette.requests import Request

from beliefnav_core.config import TunnelConfig

# One DNS label: what quick tunnels are named (four words joined by hyphens).
_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _fetch(url: str, timeout_s: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout_s) as r:
        return r.read()


class TunnelAddress:
    """The tunnel's public address, or None while cloudflared is not running."""

    def __init__(
        self,
        cfg: TunnelConfig | None = None,
        fetch: Callable[[str, float], bytes] = _fetch,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.cfg = cfg or TunnelConfig()
        self._fetch, self._clock = fetch, clock
        self._url: str | None = None
        self._read_at: float | None = None

    def current(self) -> str | None:
        now = self._clock()
        if self._read_at is None or now - self._read_at >= self.cfg.cache_s:
            self._url, self._read_at = self._read(), now
        return self._url

    def _read(self) -> str | None:
        try:
            body = json.loads(self._fetch(self.cfg.metrics_url, self.cfg.timeout_s))
        except (OSError, ValueError):
            return None
        host = body.get("hostname") if isinstance(body, dict) else None
        return url_of(host, self.cfg)


def url_of(host: object, cfg: TunnelConfig) -> str | None:
    """``https://<host>`` for a quick-tunnel host name, None for anything else."""
    if not isinstance(host, str) or not host.endswith(cfg.host_suffix):
        return None
    label = host[: -len(cfg.host_suffix)]
    return f"https://{host}" if _LABEL.match(label) else None


def via_tunnel(request: Request, cfg: TunnelConfig) -> bool:
    """Whether a request came through the tunnel rather than the campus Wi-Fi."""
    if any(h in request.headers for h in cfg.via_headers):
        return True
    return bool(request.client) and request.client.host in cfg.via_hosts
