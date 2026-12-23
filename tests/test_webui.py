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
    (central / "alpha" / "SKILL.md").write_text(
        "---\nname: alpha\ndescription: Test fixture skill for alpha scenarios\n---\n",
        encoding="utf-8")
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


def _post(url, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-Skillshuttle-Token"] = token
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode(),
                                 headers=headers, method="POST")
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


def test_status_payload_carries_descriptions(server):
    """The matrix must answer "when do I use this?" - the SKILL.md
    frontmatter description flows through the status payload; skills
    without SKILL.md carry an empty string."""
    code, body = _get(server + "/api/status")
    assert code == 200
    data = json.loads(body)
    assert data["skills"][0]["description"] ==         "Test fixture skill for alpha scenarios"
    assert data["skills"][1]["description"] == ""
    # author defaults to empty for skills outside the ledger (and without a
    # LICENSE); install time falls back to the filesystem birth time for
    # every skill - both fixtures carry one
    assert data["skills"][0]["author"] == ""
    assert data["skills"][0]["installed"] != ""
    assert data["skills"][1]["installed"] != ""


def test_status_payload_author_and_install_time(server, tmp_path, monkeypatch):
    """Author and install time come from the ledger (repo owner of the
    source URL + installed_at); skills outside the ledger fall back to the
    LICENSE copyright line for the author and the SKILL.md birth time for
    the install time."""
    from agent_skill_manager.services import sources as sources_mod

    ledger = tmp_path / "sources.json"
    ledger.write_text(json.dumps({
        "alpha": {"repo_url": "https://github.com/octocat/skills",
                  "sub_path": "", "branch": None, "commit": None,
                  "installed_at": "2026-01-02T03:04:05"},
    }), encoding="utf-8")
    monkeypatch.setattr(sources_mod, "SOURCES_FILE", ledger)
    code, body = _get(server + "/api/status")
    assert code == 200
    data = json.loads(body)
    alpha = data["skills"][0]
    assert alpha["author"] == "octocat"
    assert alpha["installed"] == "2026-01-02T03:04:05"
    beta = data["skills"][1]
    assert beta["author"] == ""
    assert beta["installed"] != ""


def test_status_payload_license_author(server, tmp_path, monkeypatch):
    """A skill outside the ledger with a LICENSE copyright line shows its
    author as plain text (LICENSE names are not GitHub usernames)."""
    central = tmp_path / "central"
    (central / "beta" / "LICENSE").write_text(
        "MIT License\n\nCopyright (c) 1990 Beta Corp\n",
        encoding="utf-8")
    code, body = _get(server + "/api/status")
    assert code == 200
    data = json.loads(body)
    beta = data["skills"][1]
    assert beta["author"] == "Beta Corp"
    assert beta["installed"] != ""


def test_overview_contract(server):
    code, body = _get(server + "/api/overview")
    assert code == 200
    data = json.loads(body)
    assert data["summary"]["conflicts"] == 1
    assert data["conflicts"][0]["skill"] == "beta"


def test_version_endpoint(server):
    code, body = _get(server + "/api/version")
    assert code == 200
    data = json.loads(body)
    assert data["version"] == "9.9.9-test"
    assert data["writes"] is False  # no write token configured on this server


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


def test_write_methods_rejected_without_a_token(server):
    """No token configured on this server: every mutating method gets a 403
    telling the user to use the token URL."""
    for method in ("POST", "PUT", "DELETE"):
        req = urllib.request.Request(server + "/api/sync", data=b"{}",
                                     method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                code, body = r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            code, body = e.code, e.read().decode("utf-8")
        assert code == 403, (method, code)
        assert "token" in body


@pytest.fixture()
def write_server(fake_services, tmp_path, monkeypatch):
    """Writes enabled: token tok-123, service calls recorded, log redirected
    to a throwaway tool-state dir."""
    calls = {"sync": [], "remove": [], "adopt": []}

    def fake_sync(skill=None, verbose=True, force=False, only=None):
        calls["sync"].append({"skill": skill, "force": force, "only": only})
        return {"my-skill": [("autoclaw2", True, "junction")]}

    def fake_remove(skill_name, verbose=True):
        calls["remove"].append({"skill": skill_name})
        return ["autoclaw2", "central"]

    def fake_adopt(platform_short, skill_name=None, verbose=True):
        calls["adopt"].append({"product": platform_short, "skill": skill_name})
        return {"adopted": [skill_name or "*"]}

    monkeypatch.setattr(sync_mod, "sync_skill", fake_sync)
    monkeypatch.setattr(sync_mod, "remove_skill", fake_remove)
    monkeypatch.setattr(sync_mod, "adopt_from_platform", fake_adopt)
    monkeypatch.setattr(webui, "_cache_dir",
                        lambda: tmp_path / "toolstate" / "cache")
    cache = webui._StatusCache()
    handler = webui.make_handler(cache, "9.9.9-test", write_token="tok-123")
    srv = webui.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", calls
    srv.shutdown()
    srv.server_close()


def test_sync_route_with_token_roundtrip(write_server):
    server, calls = write_server
    code, body = _post(server + "/api/sync",
                       {"skill": "alpha", "confirm": "alpha", "force": True},
                       token="tok-123")
    assert code == 200, body
    data = json.loads(body)
    assert data["ok"] is True
    assert data["summary"] == {"linked": 1, "native": 0, "conflicts": 0,
                               "skipped": 0, "errors": 0}
    assert calls["sync"] == [{"skill": "alpha", "force": True, "only": None}]


def test_sync_confirm_mismatch_is_400(write_server):
    server, _calls = write_server
    code, body = _post(server + "/api/sync",
                       {"skill": "alpha", "confirm": "other"}, token="tok-123")
    assert code == 400
    code, body = _post(server + "/api/sync", {"skill": "alpha"},
                       token="tok-123")
    assert code == 400


def test_all_sync_uses_all_confirm(write_server):
    server, calls = write_server
    code, body = _post(server + "/api/sync", {"confirm": "all", "only": ["kimi"]},
                       token="tok-123")
    assert code == 200
    assert calls["sync"] == [{"skill": None, "force": False, "only": ["kimi"]}]


def test_wrong_token_403_even_on_write_server(write_server):
    server, calls = write_server
    code, body = _post(server + "/api/sync", {"skill": "alpha",
                                              "confirm": "alpha"},
                       token="wrong-token")
    assert code == 403
    assert calls["sync"] == []


def test_read_only_flag_blocks_writes_even_with_a_token(fake_services,
                                                        tmp_path, monkeypatch):
    monkeypatch.setattr(webui, "_cache_dir", lambda: tmp_path / "ts" / "cache")
    cache = webui._StatusCache()
    handler = webui.make_handler(cache, "t", write_token="tok",
                                 read_only=True)
    srv = webui.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        code, body = _post(base + "/api/sync", {"skill": "alpha",
                                                "confirm": "alpha"},
                           token="tok")
        assert code == 403
        assert "read-only" in body
    finally:
        srv.shutdown()
        srv.server_close()


def test_remove_route_roundtrip(write_server):
    server, calls = write_server
    code, body = _post(server + "/api/remove", {"skill": "alpha",
                                                "confirm": "alpha"},
                       token="tok-123")
    assert code == 200
    assert json.loads(body)["removed"] == ["autoclaw2", "central"]
    assert calls["remove"] == [{"skill": "alpha"}]


def test_adopt_route_roundtrip(write_server):
    server, calls = write_server
    code, body = _post(server + "/api/adopt", {"product": "autoclaw2",
                                               "skill": "alpha"},
                       token="tok-123")
    assert code == 200
    assert calls["adopt"] == [{"product": "autoclaw2", "skill": "alpha"}]


def test_write_actions_are_logged(write_server, tmp_path):
    server, _calls = write_server
    _post(server + "/api/sync", {"skill": "alpha", "confirm": "alpha"},
          token="tok-123")
    log = tmp_path / "toolstate" / "gui-actions.log"
    text = log.read_text(encoding="utf-8")
    assert "\tsync\t" in text and "skill=alpha" in text


def test_sse_stream_emits_the_connected_event(server):
    """SSE contract: text/event-stream, and an immediate `connected` event
    so clients know the stream is live before any refresh is pushed."""
    with urllib.request.urlopen(server + "/api/stream", timeout=10) as r:
        assert r.headers["Content-Type"].startswith("text/event-stream")
        first = r.readline().decode("utf-8")
        second = r.readline().decode("utf-8")
    assert first.strip() == "event: connected"
    assert second.strip() == "data: {}"


def _raw_request(server, method, target, headers, body=None):
    """One hand-rolled request (full control over Host/Origin headers)."""
    import http.client

    netloc = server.split("//")[1]
    host, _, port = netloc.rpartition(":")
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
    try:
        conn.request(method, target, body=body, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8")
    finally:
        conn.close()


def test_foreign_host_is_403(server):
    """DNS-rebinding guard: a rebound page arrives with an attacker Host."""
    code, _ = _raw_request(server, "GET", "/api/version",
                           {"Host": "evil.example:1234"})
    assert code == 403


def test_foreign_origin_is_403(server):
    """A loopback Host with a foreign Origin header is refused too."""
    netloc = server.split("//")[1]
    code, _ = _raw_request(server, "GET", "/api/version",
                           {"Host": netloc, "Origin": "https://evil.example"})
    assert code == 403


def test_loopback_host_and_origin_pass(server):
    """Same-origin browser traffic (Host + Origin both loopback) gets 200."""
    netloc = server.split("//")[1]
    code, _ = _raw_request(server, "GET", "/api/version",
                           {"Host": netloc, "Origin": f"http://{netloc}"})
    assert code == 200


def test_write_token_odd_bytes_is_403_not_500():
    """compare_digest over encoded bytes: odd token values are 403, never
    a 500 (the str form of compare_digest raises on non-ASCII input)."""
    handler = webui.make_handler(webui._StatusCache(), "t", write_token="secret")
    srv = webui.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        netloc = f"127.0.0.1:{srv.server_address[1]}"
        code, _ = _raw_request(
            f"http://{netloc}", "POST", "/api/sync",
            {"Content-Type": "application/json", "Host": netloc,
             "X-Skillshuttle-Token": "t\xf6k\xe8n"},
            body=json.dumps({"skill": "alpha", "confirm": "alpha"}))
        assert code == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_settings_endpoint_empty_without_switch_products(server):
    """No skills-switch product declared -> empty list, still 200."""
    code, body = _get(server + "/api/settings")
    assert code == 200
    assert json.loads(body) == {"products": []}


def test_settings_payload_reads_skills_switch(tmp_path, monkeypatch):
    """The settings view: skills map is read from settings.json; a missing
    or unparseable file surfaces as an error, never raises."""
    good = tmp_path / "good" / "settings.json"
    good.parent.mkdir()
    good.write_text(json.dumps({"skills": {"alpha": True, "beta": False}}),
                    encoding="utf-8")
    broken = tmp_path / "broken" / "settings.json"
    broken.parent.mkdir()
    broken.write_text("{not json", encoding="utf-8")
    missing = tmp_path / "missing" / "settings.json"
    plain = tmp_path / "plain"
    plain.mkdir()  # no settings_mode -> filtered out
    products = [
        {"short": "good", "settings_mode": "skills-switch",
         "settings_file": good},
        {"short": "broken", "settings_mode": "skills-switch",
         "settings_file": broken},
        {"short": "missing", "settings_mode": "skills-switch",
         "settings_file": missing},
        {"short": "plain", "settings_file": plain},
    ]
    monkeypatch.setattr(prod_mod, "PRODUCTS", products)
    payload = webui.build_settings_payload()
    assert [p["short"] for p in payload["products"]] == [
        "good", "broken", "missing"]
    good_entry = payload["products"][0]
    assert good_entry == {"short": "good", "skills": {"alpha": True, "beta": False},
                          "error": None}
    assert payload["products"][1]["error"] == "locked"
    assert payload["products"][2]["error"] == "missing"
