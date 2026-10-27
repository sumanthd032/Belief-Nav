import json

from fastapi.testclient import TestClient
from starlette.requests import Request

from beliefnav_api.app import create_app
from beliefnav_api.tunnel import TunnelAddress, url_of, via_tunnel
from beliefnav_core.config import TunnelConfig

HOST = "jamie-tremendous-having-tract.trycloudflare.com"


def metrics(host=HOST):
    calls = []

    def fetch(url, timeout_s):
        calls.append(url)
        return json.dumps({"hostname": host}).encode()

    return fetch, calls


def test_only_quick_tunnel_hosts_become_addresses():
    cfg = TunnelConfig()
    assert url_of(HOST, cfg) == f"https://{HOST}"
    for bad in (
        "example.com",
        "trycloudflare.com",
        ".trycloudflare.com",
        "a.b.trycloudflare.com",
        "-x.trycloudflare.com",
        "x.trycloudflare.com.example.com",
        None,
        42,
    ):
        assert url_of(bad, cfg) is None


def test_address_is_cached_and_read_again():
    fetch, calls = metrics()
    t = [0.0]
    address = TunnelAddress(TunnelConfig(cache_s=30.0), fetch, lambda: t[0])
    assert address.current() == f"https://{HOST}"
    t[0] = 29.0
    assert address.current() == f"https://{HOST}"
    assert len(calls) == 1
    t[0] = 30.0
    address.current()
    assert len(calls) == 2


def test_no_tunnel_without_cloudflared():
    def down(url, timeout_s):
        raise OSError("connection refused")

    assert TunnelAddress(fetch=down).current() is None
    assert TunnelAddress(fetch=lambda u, t: b"not json").current() is None
    assert TunnelAddress(fetch=lambda u, t: b'["x"]').current() is None


def test_health_reports_the_tunnel_address():
    app = create_app()
    # Left out while no tunnel runs, as every empty field of an answer.
    assert "tunnel_url" not in TestClient(app).get("/healthz").json()
    app.state.tunnel = TunnelAddress(fetch=metrics()[0])
    assert TestClient(app).get("/healthz").json()["tunnel_url"] == f"https://{HOST}"


def test_studio_is_refused_through_the_tunnel():
    client = TestClient(create_app())
    for path in ("/v1/studio/me", "/studio/"):
        r = client.get(path, headers={"cf-ray": "8d1e2f3a4b5c6d7e-BOM"})
        assert r.status_code == 403
        assert "tunnel" in r.json()["detail"]
        assert client.get(path).status_code != 403
    # The phone API stays open through the tunnel.
    assert client.get("/healthz", headers={"cf-ray": "x"}).status_code == 200


def test_tunnel_requests_are_told_by_header_or_origin_address():
    cfg = TunnelConfig()

    def request(headers=(), host="10.100.4.7"):
        return Request(
            {
                "type": "http",
                "headers": [(k.encode(), v.encode()) for k, v in headers],
                "client": (host, 50000),
            }
        )

    assert not via_tunnel(request(), cfg)
    assert via_tunnel(request([("cf-connecting-ip", "106.192.234.91")]), cfg)
    assert via_tunnel(request(host="10.127.10.230"), cfg)
    assert not via_tunnel(request(host="127.0.0.1"), cfg)
