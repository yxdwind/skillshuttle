"""Local web dashboard (read-only MVP, v1.3.0 theme B).

``skillshuttle web`` serves a single-page dark dashboard on 127.0.0.1 at a
random port: overview cards, the full skill x product status matrix, the
conflict list and per-skill audit reports, refreshed by the frontend every
5 seconds.

Design notes:

* **services layer direct calls** - the handlers call get_status() /
  analyze_skill_dir_cached() in-process, so GUI semantics are locked to the
  CLI's by the same tests (P10 et al.); no subprocess, no drift.
* **read-only MVP** - only GET routes exist; the write routes from the plan
  (batch 2) will add the startup-token requirement when they land.
* **loopback only** - the server binds 127.0.0.1 and refuses anything else;
  no CORS headers are sent, so other local pages cannot read the API.
* **single-string frontend** - the HTML/CSS/JS lives in a module constant,
  which makes the dashboard work identically from source, wheel, zipapp
  (zipimport) and PyInstaller without any resource-loading special cases.
"""
from __future__ import annotations

import contextlib
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .audit_cache import analyze_skill_dir_cached

API_PREFIX = "/api/"
_STATUS_TTL_S = 1.0  # cache window so concurrent frontend polls share one scan


class _StatusCache:
    """One-result cache so overlapping frontend polls share a single scan."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._at = 0.0
        self._payload: dict[str, Any] | None = None

    def get(self, build) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            if self._payload is not None and now - self._at < _STATUS_TTL_S:
                return self._payload
        payload = build()
        with self._lock:
            self._at = time.monotonic()
            self._payload = payload
        return payload


def build_status_payload() -> dict[str, Any]:
    """The /api/status payload: matrix + per-skill audit + conflicts.

    Heavy part: get_status() (~77 ms measured) plus one cached audit lookup
    per skill (~165 ms whole-repo when warm, ~2.9 s cold) - the A2 cache
    makes the steady-state cost of GUI polling near zero.
    """
    from ..config.products import CENTRAL_DIR, PRODUCTS
    from .sync import get_status

    rows = get_status()
    products = [p["short"] for p in PRODUCTS]
    by_skill: dict[str, dict[str, Any]] = {}
    conflicts = []
    linked = native = copies = missing = 0
    for r in rows:
        skill = by_skill.setdefault(r["skill_name"], {"products": {}})
        skill["products"][r["product_short"]] = {
            "status": r["status"], "method": r.get("method", ""),
        }
        # get_status's method vocabulary: "link" = junction/symlink,
        # "copy" = equivalent real copy, "native" = central IS the product dir
        if r["status"] == "ok" and r.get("method") == "link":
            linked += 1
        elif r["status"] == "ok" and r.get("method") == "native":
            native += 1
        elif r["status"] == "ok":
            copies += 1
        elif r["status"] == "missing":
            missing += 1
        elif r["status"] == "conflict":
            conflicts.append({
                "skill": r["skill_name"],
                "product": r["product_short"],
                "reason": r.get("reason", ""),
            })
    audit_scores: list[int] = []
    for name in sorted(by_skill):
        skill_dir = CENTRAL_DIR / name
        if not skill_dir.exists():
            continue
        report = analyze_skill_dir_cached(skill_dir)
        by_skill[name]["audit"] = {
            "score": report["score"], "grade": report["grade"],
            "verdict": report["verdict"],
        }
        audit_scores.append(report["score"])
    audit_avg: float | None = None
    if audit_scores:
        audit_avg = round(sum(audit_scores) / len(audit_scores), 1)
    return {
        "products": products,
        "skills": [
            {"name": name, **body} for name, body in sorted(by_skill.items())
        ],
        "conflicts": conflicts,
        "summary": {
            "skills": len(by_skill), "products": len(products),
            "linked": linked, "native": native, "copies": copies,
            "missing": missing, "conflicts": len(conflicts),
            "audit_avg": audit_avg, "audited": len(audit_scores),
        },
    }


def build_overview_payload() -> dict[str, Any]:
    status = build_status_payload()
    return {"summary": status["summary"], "conflicts": status["conflicts"]}


_PAGE = """<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>skillshuttle dashboard</title>
<style>
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body { margin: 0; background: #0b1020; color: #dbe4f3;
       font: 14px/1.5 "Segoe UI", system-ui, sans-serif; }
header { display: flex; align-items: baseline; gap: 16px;
         padding: 14px 22px; border-bottom: 1px solid #1d2a44; }
header h1 { font-size: 18px; margin: 0; color: #7ee0a3; }
header .meta { color: #6c7ba0; font-size: 12px; }
main { padding: 18px 22px; }
.cards { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 18px; }
.card { background: #101a30; border: 1px solid #1d2a44; border-radius: 10px;
        padding: 12px 18px; min-width: 130px; }
.card .num { font-size: 26px; font-weight: 600; }
.card .lbl { color: #6c7ba0; font-size: 12px; }
.card.warn .num { color: #f2b457; }
.card.bad .num { color: #ef6a6a; }
.card.good .num { color: #7ee0a3; }
.toolbar { display: flex; gap: 10px; margin-bottom: 12px; }
input, select { background: #101a30; border: 1px solid #1d2a44; color: #dbe4f3;
                border-radius: 8px; padding: 6px 10px; font: inherit; }
table { border-collapse: collapse; width: 100%; }
th, td { padding: 6px 8px; border-bottom: 1px solid #16223c; text-align: left; }
th { color: #6c7ba0; font-weight: 500; font-size: 12px; position: sticky; top: 0;
     background: #0b1020; }
td.skill { font-weight: 600; white-space: nowrap; }
.chip { display: inline-block; padding: 1px 8px; border-radius: 999px;
        font-size: 11px; white-space: nowrap; }
.chip.ok { background: #12291c; color: #7ee0a3; }
.chip.conflict { background: #3a1c14; color: #f2b457; }
.chip.missing { background: #1a2030; color: #55627d; }
.chip.copy { background: #14243a; color: #7aa7e0; }
.chip.na { background: #1a2030; color: #55627d; }
.score.A, .score.B { color: #7ee0a3; }
.score.C { color: #f2b457; }
.score.D, .score.F { color: #ef6a6a; }
.conflict-box { background: #24150f; border: 1px solid #6b3a1c; color: #f2b457;
                border-radius: 10px; padding: 12px 16px; margin-bottom: 18px; }
#updated { color: #6c7ba0; font-size: 12px; }
.badge { background: #14243a; color: #7aa7e0; border-radius: 999px;
         padding: 2px 10px; font-size: 11px; }
</style>
</head>
<body>
<header>
  <h1>skillshuttle</h1>
  <span class="meta">v<span id="ver">?</span> · 14 products · read-only dashboard</span>
  <span class="badge">MVP</span>
  <span style="margin-left:auto" id="updated"></span>
</header>
<main>
  <div class="cards" id="cards"></div>
  <div class="conflict-box" id="conflictbox" hidden></div>
  <div class="toolbar">
    <input id="q" type="search" placeholder="filter skills…">
    <select id="fstate">
      <option value="">all states</option>
      <option value="ok">ok</option>
      <option value="conflict">conflict</option>
      <option value="missing">missing</option>
    </select>
    <span id="pollstate"></span>
  </div>
  <table id="matrix"><thead><tr><th>skill</th><th>score</th><th id="prodhead"></th></tr></thead>
  <tbody></tbody></table>
</main>
<script>
const TOKEN = "__TOKEN__";
let data = null, timer = null;
const $ = (s) => document.querySelector(s);
const esc = (s) => s.replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

async function refresh() {
  $("#pollstate").textContent = "refreshing…";
  const t0 = performance.now();
  const r = await fetch("/api/status");
  data = await r.json();
  render();
  $("#pollstate").textContent = "";
  $("#updated").textContent = "updated in " + Math.round(performance.now() - t0) + " ms · next in 5s";
}
function render() {
  const s = data.summary;
  const cards = [
    ["skills", s.skills, "good"], ["linked", s.linked, "good"],
    ["native", s.native, ""], ["copies", s.copies, ""],
    ["missing", s.missing, ""],
    ["conflicts", s.conflicts, s.conflicts ? "bad" : "good"],
    ["audit avg", s.audit_avg ?? "—", ""],
  ];
  $("#cards").innerHTML = cards.map(([l, n, c]) =>
    `<div class="card ${c}"><div class="num">${esc(n)}</div><div class="lbl">${l}</div></div>`).join("");
  const box = $("#conflictbox");
  if (data.conflicts.length) {
    box.hidden = false;
    box.innerHTML = "<b>" + data.conflicts.length + " conflict(s)</b> — real directories " +
      "differ from the central repo; sync skips them (fix: sync --skill --force, or adopt):<br>" +
      data.conflicts.map(c => `&nbsp;• ${esc(c.product)}/${esc(c.skill)}`).join("<br>");
  } else { box.hidden = true; }
  $("#prodhead").textContent = "products (" + data.products.length + ")";
  const q = $("#q").value.toLowerCase(), fs = $("#fstate").value;
  const rows = data.skills.filter(k => {
    if (q && !k.name.toLowerCase().includes(q)) return false;
    if (fs && !Object.values(k.products).some(p => p.status === fs)) return false;
    return true;
  });
  const tb = $("#matrix tbody");
  tb.innerHTML = rows.map(k => {
    const a = k.audit;
    const score = a ? `<span class="score ${a.grade}">${a.score}/${a.grade}</span>` : "—";
    const cells = data.products.map(p => {
      const cell = k.products[p] || { status: "—" };
      const cls = cell.status === "ok" ? "ok " + (cell.method || "") :
                  cell.status === "—" ? "na" : cell.status;
      return `<td><span class="chip ${cls}">${esc(cell.status)}</span></td>`;
    }).join("");
    return `<tr><td class="skill">${esc(k.name)}</td><td>${score}</td>${cells}</tr>`;
  }).join("");
}
async function fetchVersion() {
  const r = await fetch("/api/version");
  $("#ver").textContent = (await r.json()).version;
}
$("#q").addEventListener("input", render);
$("#fstate").addEventListener("change", render);
fetchVersion().catch(() => {});
refresh().catch(e => { $("#pollstate").textContent = "error: " + e; });
timer = setInterval(() => refresh().catch(() => {}), 5000);
</script>
</body>
</html>
"""


def make_handler(status_cache: _StatusCache, version: str):
    """Build the request handler class (test-friendly: server addr injected)."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "skillshuttle-web/" + version

        def log_message(self, fmt, *args):  # quiet: the CLI stays readable
            pass

        def _send(self, code: int, body: str, ctype: str) -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, payload: Any, code: int = 200) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False),
                       "application/json; charset=utf-8")

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send(200, _PAGE.replace("__TOKEN__", ""), "text/html; charset=utf-8")
            elif path == "/api/status":
                self._json(status_cache.get(build_status_payload))
            elif path == "/api/overview":
                self._json(build_overview_payload())
            elif path == "/api/version":
                self._json({"version": version})
            elif path.startswith(API_PREFIX + "audit/"):
                from ..config.products import CENTRAL_DIR
                skill = path[len(API_PREFIX) + len("audit/"):]
                skill_dir = Path(CENTRAL_DIR) / skill
                if not skill_dir.exists() or skill_dir.name != skill:
                    self._json({"error": "skill not found"}, 404)
                    return
                self._json(analyze_skill_dir_cached(skill_dir))
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            # read-only MVP: write routes land in batch 2 (with the token)
            self._json({"error": "read-only dashboard: write routes not enabled"}, 403)

        def do_PUT(self) -> None:
            self.do_POST()

        def do_DELETE(self) -> None:
            self.do_POST()

    return Handler


def serve(*, port: int = 0, no_browser: bool = False) -> None:
    """Run the dashboard until Ctrl+C (the `web` command entry point)."""
    from .. import __version__

    status_cache = _StatusCache()
    handler = make_handler(status_cache, __version__)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    bound = server.server_address
    if bound[0] != "127.0.0.1":
        server.server_close()
        raise SystemExit("refusing to bind anything but 127.0.0.1")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"skillshuttle dashboard (read-only MVP): {url}")
    print("Ctrl+C to stop.")
    if not no_browser:
        with contextlib.suppress(Exception):
            webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()
