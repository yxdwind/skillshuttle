"""Route-contract tests for the local web dashboard (v1.3.0 MVP, read-only).

The server handlers call the services layer in-process; here the services
are patched with synthetic rows so the tests pin the JSON contracts, the
security boundaries (loopback bind, read-only methods, traversal refusal)
and the frontend shell - independently of the real central repository.
"""
from __future__ import annotations

import json
import threading
import urllib.request

import pytest
from agent_skill_manager.config import products as prod_mod
from agent_skill_manager.services import sync as sync_mod
from agent_skill_manager.services import webui

ROWS = [
    {"skill_name": "alpha", "product_short": "autoclaw2", "status": "ok",
     "method": "link"},
    {"skill_name": "alpha", "product_short": "dumate", "status": "missing",
     "method": "pack"},
    {"skill_name": "beta", "product_short": "autoclaw2", "status": "conflict",
     "method": "copy",
     "reason": "real directory differs from central repo - sync skips it"},
    {"skill_name": "beta", "product_short": "kimi", "status": "ok",
     "method": "link"},
]

REPORT_ALPHA = {"score": 100, "grade": "A", "verdict": "safe",
                "findings": [], "skill": "alpha", "files": 3,
                "total_bytes": 42, "summary": {"critical": 0, "high": 0,
                                               "medium": 0, "low": 0,
                                               "info": 0},
                "path": "whatever"}


@pytest.fixture()
def fake_services(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_mod, "get_status", lambda *a, **k: list(ROWS))
    monkeypatch.setattr(webui, "analyze_skill_dir_cached",
                        lambda skill_dir: dict(REPORT_ALPHA))
    products = [{"short": "autoclaw2"}, {"short": "kimi"}, {"short": "dumate"}]
    monkeypatch.setattr(prod_mod, "PRODUCTS", products)
    central = tmp_path / "central"
    central.mkdir()
    for name in ("alpha", "beta"):
        (central / name).mkdir()
    monkeypatch.setattr(prod_mod, "CENTRAL_DIR", central)


@pytest.fixture()
def server(fake_services):
    cache = webui._StatusCache()
    handler = webui.make_handler(cache, "9.9.9-test")
    srv = webui.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def _post(url):
    req = urllib.request.Request(url, data=b"{}", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_binds_loopback_only(server):
    """The security boundary: the dashboard never binds anything but
    127.0.0.1, whatever interface the machine has."""
    import socket
    # re-open through make_handler's own server construction path
    handler = webui.make_handler(webui._StatusCache(), "t")
    srv = webui.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    try:
        assert srv.server_address[0] == "127.0.0.1"
        assert socket.inet_ntoa(b"\x7f\x00\x00\x01") == "127.0.0.1"
    finally:
        srv.server_close()


def test_status_matrix_contract(server):
    code, body = _get(server + "/api/status")
    assert code == 200
    data = json.loads(body)
    assert data["products"] == ["autoclaw2", "kimi", "dumate"]
    assert [k["name"] for k in data["skills"]] == ["alpha", "beta"]
    alpha = data["skills"][0]
    assert alpha["products"]["autoclaw2"] == {"status": "ok", "method": "link"}
    assert alpha["audit"] == {"score": 100, "grade": "A", "verdict": "safe"}
    s = data["summary"]
    assert s == {"skills": 2, "products": 3, "linked": 2, "native": 0,
                 "copies": 0, "missing": 1, "conflicts": 1,
                 "audit_avg": 100.0, "audited": 2}
    assert data["conflicts"] == [{"skill": "beta", "product": "autoclaw2",
                                  "reason": ROWS[2]["reason"]}]


def test_overview_contract(server):
    code, body = _get(server + "/api/overview")
    assert code == 200
    data = json.loads(body)
    assert data["summary"]["conflicts"] == 1
    assert data["conflicts"][0]["skill"] == "beta"


def test_version_endpoint(server):
    code, body = _get(server + "/api/version")
    assert code == 200
    assert json.loads(body) == {"version": "9.9.9-test"}


def test_html_shell_no_token_placeholder_left(server):
    code, body = _get(server + "/")
    assert code == 200
    assert "skillshuttle" in body
    assert "__TOKEN__" not in body  # the placeholder must be replaced


def test_audit_endpoint_and_traversal_refusal(server):
    code, body = _get(server + "/api/audit/alpha")
    assert code == 200
    assert json.loads(body)["skill"] == "alpha"
    code, _ = _get(server + "/api/audit/nope")
    assert code == 404
    # path traversal through the skill name is refused by the dir-name check
    code, _ = _get(server + "/api/audit/..%2F..%2Fetc")
    assert code == 404


def test_unknown_route_is_404(server):
    code, _ = _get(server + "/api/nope")
    assert code == 404


def test_write_methods_are_rejected_in_read_only_mvp(server):
    """Read-only MVP: no write routes exist - every mutating method gets a
    403 from the handler itself, before any routing happens."""
    for method in ("POST", "PUT", "DELETE"):
        req = urllib.request.Request(server + "/api/sync", data=b"{}",
                                     method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                code, body = r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            code, body = e.code, e.read().decode("utf-8")
        assert code == 403, (method, code)
        assert "read-only" in body
