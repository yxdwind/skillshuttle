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
import re
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..utils.filesystem import read_skill_metadata
from .audit_cache import _cache_dir, analyze_skill_dir_cached

API_PREFIX = "/api/"
_STATUS_TTL_S = 1.0  # cache window so concurrent frontend polls share one scan
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}

_LICENSE_COPYRIGHT = re.compile(
    r"Copyright\s*(?:\(c\)|©)?\s*[\d\-,\u2013\s]{2,12}(.+)", re.IGNORECASE)


def _license_author(skill_dir: Path) -> str:
    """Best-effort author from a LICENSE copyright line (empty when none)."""
    try:
        for lic in sorted(skill_dir.glob("LICENSE*")):
            m = _LICENSE_COPYRIGHT.search(lic.read_text(
                encoding="utf-8", errors="ignore")[:500])
            if m:
                who = m.group(1).strip().strip("*-")
                if who and len(who) < 60 and "http" not in who.lower():
                    return who
    except OSError:
        pass
    return ""



_LATEST = {"v": "", "checked": 0.0}
_UPDATE_POLL_S = 6 * 3600


def _update_poller(version: str) -> None:
    """Poll PyPI for a newer release every few hours (daemon; never blocks
    the dashboard - the first successful check populates the badge)."""
    from .upgrade import fetch_latest_version, is_newer

    while True:
        try:
            info = fetch_latest_version(timeout=10.0)
            if info and is_newer(info, version):
                _LATEST["v"] = info
        except Exception:
            pass  # offline / rate-limited - the badge just stays quiet
        time.sleep(_UPDATE_POLL_S)


class _SSEBroadcaster:
    """One watcher thread for every open dashboard tab (P3: N tabs used to
    mean N scan loops against the central repo)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: set[threading.Event] = set()
        self._thread: threading.Thread | None = None

    def register(self) -> threading.Event:
        evt = threading.Event()
        with self._lock:
            self._clients.add(evt)
        return evt

    def unregister(self, evt: threading.Event) -> None:
        with self._lock:
            self._clients.discard(evt)

    def broadcast(self) -> None:
        with self._lock:
            clients = list(self._clients)
        for evt in clients:
            evt.set()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True,
                                        name="sse-watcher")
        self._thread.start()

    def _loop(self) -> None:
        from .watch import diff_snapshots, snapshot_central

        prev = snapshot_central()
        while True:
            time.sleep(2)
            try:
                curr = snapshot_central()
            except OSError:
                continue
            changed, deleted = diff_snapshots(prev, curr)
            prev = curr
            if changed or deleted:
                self.broadcast()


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
    from .sources import load_sources

    sources_info = load_sources()
    for name in sorted(by_skill):
        skill_dir = CENTRAL_DIR / name
        if not skill_dir.exists():
            continue
        report = analyze_skill_dir_cached(skill_dir)
        by_skill[name]["audit"] = {
            "score": report["score"], "grade": report["grade"],
            "verdict": report["verdict"],
        }
        # what the skill is for (SKILL.md frontmatter description) and where
        # it came from (the update ledger) - the matrix only shows names, and
        # a name alone does not answer "when do I use this?"
        by_skill[name]["description"] = read_skill_metadata(skill_dir).get(
            "description", "")
        src_rec = sources_info.get(name, {})
        by_skill[name]["source"] = src_rec.get("repo_url")
        # who published it and when it landed on this machine: the update
        # ledger has the exact pair for GitHub installs; everything else
        # falls back to the filesystem (SKILL.md birth time) and the
        # LICENSE copyright line - empty stays empty, nothing is invented
        author = ""
        repo_url = src_rec.get("repo_url") or ""
        if "github.com/" in repo_url:
            tail = repo_url.split("github.com/", 1)[1].strip("/").split("/")
            if tail and tail[0]:
                author = tail[0]
        if not author:
            author = _license_author(skill_dir)
        installed = src_rec.get("installed_at") or ""
        if not installed:
            try:
                st = (skill_dir / "SKILL.md").stat()
            except OSError:
                try:
                    st = skill_dir.stat()
                except OSError:
                    st = None
            if st is not None:
                born = getattr(st, "st_birthtime", None) or st.st_ctime
                installed = time.strftime("%Y-%m-%d %H:%M",
                                          time.localtime(born))
        by_skill[name]["author"] = author
        by_skill[name]["installed"] = installed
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


def build_settings_payload() -> dict[str, Any]:
    """Per-product skills-switch states (batch 3, read-only).

    Only products declaring ``settings_mode == "skills-switch"``
    (WorkBuddy, CodeBuddy) appear; each carries the top-level
    ``"skills": {name: bool}`` map of its settings.json. A file that is
    missing or held by a running IDE surfaces as ``error`` - the payload
    never raises, one locked product must not blank the whole view.
    """
    from ..config.products import PRODUCTS

    out: list[dict[str, Any]] = []
    for product in PRODUCTS:
        if product.get("settings_mode") != "skills-switch":
            continue
        entry: dict[str, Any] = {"short": product["short"],
                                 "skills": {}, "error": None}
        path = product.get("settings_file")
        try:
            if path is None or not path.exists():
                entry["error"] = "missing"
            else:
                data = json.loads(path.read_text(encoding="utf-8"))
                entry["skills"] = {name: bool(value) for name, value
                                   in (data.get("skills") or {}).items()}
        except (OSError, ValueError):
            entry["error"] = "locked"
        out.append(entry)
    return {"products": out}


def _write_log(action: str, detail: str) -> None:
    """Append one line per GUI write action to the tool-state dir.

    Lives in %LOCALAPPDATA% (NOT the central repo): a growing log under the
    central tree would pollute ``watch``'s central snapshot and fire a fake
    "changed" event on every write. Deviation from the plan doc noted in the
    commit message.
    """
    try:
        log_dir = _cache_dir().parent
        log_dir.mkdir(parents=True, exist_ok=True)
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{action}\t{detail}\n"
        with open(log_dir / "gui-actions.log", "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass  # the log is best-effort; never block the action itself


def _summary_counts(results: dict[str, list[tuple[str, bool, str]]]) -> dict[str, int]:
    """Same buckets as the CLI's end-of-run Summary (skipped = pack/no-build,
    NOT an error) - one counting rule for both surfaces."""
    from .sync.engine import _classify_counts

    flat = [row for rows in results.values() for row in rows]
    return _classify_counts(flat)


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
.conflict-box button { margin-left: 8px; }
button { background: #14243a; color: #dbe4f3; border: 1px solid #1d2a44;
         border-radius: 8px; padding: 6px 14px; font: inherit; cursor: pointer; }
button:hover { background: #1d2a44; }
button.danger { background: #3a1c14; border-color: #6b3a1c; color: #f2b457; }
button:disabled { opacity: 0.45; cursor: wait; }
.rowbtn { padding: 1px 8px; font-size: 11px; margin-right: 4px; }
#msg { font-size: 12px; color: #f2b457; }
#updated, #pollstate { color: #6c7ba0; font-size: 12px; }
.badge { background: #14243a; color: #7aa7e0; border-radius: 999px;
         padding: 2px 10px; font-size: 11px; }
.badge.ro { background: #1a2030; color: #55627d; }
.score { cursor: pointer; text-decoration: underline dotted #2a3a5c; }
th.pcol { cursor: pointer; }
th.pcol:hover { color: #7aa7e0; }
.sortico { color: #4a5c85; padding: 0 4px; cursor: pointer; }
.sortico:hover { color: #7aa7e0; }
.chipg { cursor: pointer; border: 1px solid #2a3a5c; border-radius: 10px;
  padding: 1px 8px; margin-right: 4px; font-size: 12px; color: #9fb0cf; }
.chipg.on { background: #2a3a5c; color: #e8eef7; }
@media (max-width: 900px) {
  #matrix td, #matrix th { padding: 2px 4px; font-size: 11px; }
  #matrix td.skill, #matrix th:nth-child(1) { position: sticky; left: 0;
    background: #0d1526; }
}
.badge.upd { color: #7ee0a3; }
.cin { width: 260px; background: #10182b; color: #e8eef7; border: 1px solid #2a3a5c;
  border-radius: 6px; padding: 6px 8px; margin-bottom: 10px; display: block; }
#switchrow { margin: 0 0 12px; font-size: 12px; color: #6c7ba0; }
#switchrow .sw { margin-right: 8px; }
.modal { position: fixed; inset: 0; background: rgba(4,8,18,0.72);
         display: flex; align-items: flex-start; justify-content: center;
         padding: 48px 16px; z-index: 10; }
.modal[hidden] { display: none; }
.sheet { background: #101a30; border: 1px solid #1d2a44; border-radius: 12px;
         max-width: 760px; width: 100%; max-height: 78vh; overflow: auto;
         padding: 16px 20px; }
.sheet h2 { margin: 0 0 10px; font-size: 16px; color: #7ee0a3; }
.sheet .close { float: right; }
.finding { border-bottom: 1px solid #16223c; padding: 6px 0; }
.sev { display: inline-block; padding: 0 8px; border-radius: 999px;
       font-size: 11px; margin-right: 8px; }
.sev.critical, .sev.high { background: #3a1c14; color: #ef6a6a; }
.sev.medium { background: #24150f; color: #f2b457; }
.sev.low, .sev.info { background: #1a2030; color: #55627d; }
.path { color: #6c7ba0; font-size: 12px; }
.skname { cursor: pointer; text-decoration: underline dotted #2a3a5c; }
.skname:hover { color: #7ee0a3; }
.skdesc { color: #9fb0cf; margin: 4px 0 10px; font-size: 13px; }
.skmeta { color: #6c7ba0; font-size: 12px; margin-bottom: 6px; }
</style>
</head>
<body>
<header>
  <h1>skillshuttle</h1>
  <span class="meta">v<span id="ver">?</span> · <span id="pcount">?</span> products · dashboard</span>
  <span class="badge" id="modebadge">…</span>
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
    <span id="gradebox"></span>
    <select id="ffocus"><option value="">all products</option></select>
    <button id="syncall" hidden>Sync all</button>
    <span id="msg"></span>
    <span id="pollstate"></span>
  </div>
  <div id="switchrow"></div>
  <table id="matrix"><thead><tr id="headrow"><th>skill</th><th>score</th></tr></thead>
  <tbody></tbody></table>
  <div id="modal" class="modal" hidden><div class="sheet" id="sheet"></div></div>
</main>
<script>
const TOKEN = new URLSearchParams(location.search).get("token") || "";
let WRITES = false;
let data = null;
let sortKey = null;       // null | "name" | "score" | <product short>
let sortDir = 1;          // 1 asc-ish, -1 reversed
let focusedProduct = "";  // "" = show every product column
let gradeFilter = new Set();  // audit grades to show; empty = all
let switches = [];
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

async function api(path, body) {
  const r = await fetch(path, {method: "POST", headers: {
    "Content-Type": "application/json", "X-Skillshuttle-Token": TOKEN},
    body: JSON.stringify(body)});
  return {code: r.status, data: await r.json().catch(() => ({}))};
}
function msg(text) { $("#msg").textContent = text; }
function busy(on) {
  document.querySelectorAll("button").forEach(b => b.disabled = on);
}

async function syncAll(force) {
  const what = force ? "Sync ALL skills, OVERWRITING conflicting copies (each old copy is backed up first)?" :
    "Sync ALL skills to every product?";
  confirmSheet(esc(what), { onOk: () => doSyncAll(force) });
}
async function doSyncAll(force) {
  busy(true); msg("syncing…");
  try {
    const r = await api("/api/sync", {skill: null, confirm: "all", force: !!force});
    msg(r.code === 200 ? "sync done: " + JSON.stringify(r.data.summary) :
        "failed: " + (r.data.error || r.code));
  } finally { busy(false); refresh().catch(() => {}); }
}
async function syncSkill(name, force) {
  const what = force ? `OVERWRITE conflicting copies of ${name} with the central version (old copies backed up first)?` :
    `Sync ${name} to all products?`;
  confirmSheet(esc(what), { onOk: () => doSyncSkill(name, force) });
}
async function doSyncSkill(name, force) {
  busy(true); msg("syncing " + name + "…");
  try {
    const r = await api("/api/sync", {skill: name, confirm: name, force: !!force});
    msg(r.code === 200 ? name + ": " + JSON.stringify(r.data.summary) :
        "failed: " + (r.data.error || r.code));
  } finally { busy(false); refresh().catch(() => {}); }
}
async function adoptOne(product, skill) {
  confirmSheet(esc(`Adopt the product-side copy of ${skill} (${product}) into the central repo, then sync everywhere?`),
    { onOk: () => doAdoptOne(product, skill) });
}
async function doAdoptOne(product, skill) {
  busy(true); msg("adopting…");
  try {
    const r = await api("/api/adopt", {product: product, skill: skill});
    msg(r.code === 200 ? "adopted " + skill : "failed: " + (r.data.error || r.code));
  } finally { busy(false); refresh().catch(() => {}); }
}
async function removeSkill(name) {
  confirmSheet(esc(`REMOVE ${name} from the central repo and ALL products? Links are deleted and the central copy is gone - this cannot be undone.`),
    { title: "remove skill", danger: true, okText: "remove",
      requireText: name, onOk: () => doRemoveSkill(name) });
}
async function doRemoveSkill(name) {
  busy(true); msg("removing " + name + "…");
  try {
    const r = await api("/api/remove", {skill: name, confirm: name});
    msg(r.code === 200 ? "removed from: " + (r.data.removed || []).join(", ") :
        "failed: " + (r.data.error || r.code));
  } finally { busy(false); refresh().catch(() => {}); }
}

function openSheet(html) {
  $("#sheet").innerHTML =
    '<button class="rowbtn close" onclick="closeSheet()">close</button>' + html;
  $("#modal").hidden = false;
}
function closeSheet() { $("#modal").hidden = true; }
async function auditModal(name) {
  const r = await fetch("/api/audit/" + encodeURIComponent(name));
  const d = await r.json();
  const rows = (d.findings || []).map(f =>
    `<div class="finding"><span class="sev ${esc(f.severity)}">${esc(f.severity)}</span>` +
    `<b>${esc(f.category || "")}</b> ${esc(f.message || "")}` +
    (f.file ? `<div class="path">${esc(f.file)}${f.line ? ":" + f.line : ""}</div>` : "") +
    `</div>`).join("");
  openSheet(`<h2>audit: ${esc(name)}</h2>` +
    `<p><span class="score ${esc(d.grade)}">${esc(d.score)}/${esc(d.grade)}</span> ` +
    `${esc(d.verdict || "")} · files: ${d.files ?? "?"} · bytes: ${d.total_bytes ?? "?"}</p>` +
    (rows || "<p>no findings</p>"));
}
function productModal(short) {
  const sw = (switches.find(s => s.short === short) || {}).skills || {};
  const rows = data.skills.map(k => (
    {name: k.name, cell: k.products[short] || {status: "—"}, state: sw[k.name]}));
  const rank = {conflict: 0, missing: 1};
  rows.sort((a, b) => ((rank[a.cell.status] ?? 2) - (rank[b.cell.status] ?? 2)) ||
                      a.name.localeCompare(b.name));
  const body = rows.map(r => {
    const cls = r.cell.status === "ok" ? "ok " + (r.cell.method || "") :
                r.cell.status === "—" ? "na" : r.cell.status;
    const tag = r.state === undefined ? "" :
      r.state ? ' <span class="chip ok">on</span>' : ' <span class="chip na">off</span>';
    return `<tr><td class="skill">${esc(r.name)}</td>` +
      `<td><span class="chip ${cls}">${esc(r.cell.status)}</span>${tag}</td>` +
      `<td class="path">${esc(r.cell.reason || "")}</td></tr>`;
  }).join("");
  openSheet(`<h2>product: ${esc(short)}</h2><table><tbody>${body}</tbody></table>`);
}
async function skillModal(name) {
  const k = data.skills.find(s => s.name === name) || {products: {}};
  let rep = {};
  try { rep = await (await fetch("/api/audit/" + encodeURIComponent(name))).json(); } catch (e) {}
  const linked = Object.values(k.products || {}).filter(p => p.status === "ok").length;
  const desc = k.description || "(SKILL.md frontmatter has no description)";
  const actions = WRITES ?
    `<button class="rowbtn" onclick='closeSheet(); syncSkill(${JSON.stringify(name)}, false)'>sync</button>` +
    `<button class="rowbtn danger" onclick='closeSheet(); removeSkill(${JSON.stringify(name)})'>remove</button>` : "";
  openSheet(`<h2>skill: ${esc(name)}</h2>` +
    `<div class="skdesc">${esc(desc)}</div>` +
    `<div class="skmeta">audit: <span class="score ${esc((k.audit || {}).grade || "")}">${(k.audit || {}).score ?? "?"}/${(k.audit || {}).grade || "?"}</span>` +
    ` · files: ${rep.files ?? "?"} · bytes: ${rep.total_bytes ?? "?"}` +
    ` · linked: ${linked}/${data.products.length}` +
    (k.source ? ` · source: <a href="${esc(k.source)}" style="color:#7aa7e0">${esc(k.source)}</a>` : ` · source: local`) +
    (k.author ? (k.author.includes(" ") ? ` · author: ${esc(k.author)}` : ` · author: <a href="https://github.com/${esc(k.author)}" style="color:#7aa7e0">${esc(k.author)}</a>`) : ``) +
    (k.installed ? ` · installed: ${esc(k.installed)}` : ``) + `</div>` +
    `<div>${actions}</div>`);
}
function confirmSheet(msgHtml, opts) {
  openSheet(`<h2>${opts.title || "confirm"}</h2>` +
    `<div class="skdesc">${msgHtml}</div>` +
    (opts.requireText ?
      `<input id="cinput" class="cin" placeholder="type ${esc(opts.requireText)} to confirm" autocomplete="off" spellcheck="false">` : "") +
    `<button class="rowbtn" onclick="closeSheet()">cancel</button>` +
    `<button id="cbtn" class="rowbtn ${opts.danger ? "danger" : ""}" disabled>${opts.okText || "confirm"}</button>`);
  if (opts.requireText) {
    $("#cinput").addEventListener("input", e =>
      { $("#cbtn").disabled = e.target.value !== opts.requireText; });
  } else { $("#cbtn").disabled = false; }
  $("#cbtn").onclick = () => { closeSheet(); opts.onOk(); };
}
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") closeSheet(); });

async function fetchSettings() {
  const r = await fetch("/api/settings");
  switches = (await r.json()).products || [];
  $("#switchrow").innerHTML = switches.length ?
    "switches: " + switches.map(s => {
      const states = Object.values(s.skills);
      const on = states.filter(Boolean).length;
      const label = s.error ? `${esc(s.short)}: ${s.error}` :
        `${esc(s.short)}: ${on} on · ${states.length - on} off`;
      return `<button class="rowbtn sw" onclick='productModal(${JSON.stringify(s.short)})'>${label}</button>`;
    }).join("") : "";
}
function wireToolbar() {
  const gb = $("#gradebox");
  if (!gb.dataset.wired) {
    gb.innerHTML = ["A", "B", "C", "D", "F"].map(g =>
      `<span class="chipg" data-g="${g}" onclick='toggleGrade(${JSON.stringify(g)})'>${g}</span>`).join("");
    gb.dataset.wired = "1";
  }
  const ff = $("#ffocus");
  const want = ["", ...data.products];
  const cur = [...ff.options].map(o => o.value).join(",");
  if (cur !== want.join(",")) {
    ff.innerHTML = want.map(v =>
      `<option value="${esc(v)}">${v ? esc(v) : "all products"}</option>`).join("");
    ff.value = focusedProduct;
  }
}
function setSort(k) { if (sortKey === k) { sortDir = -sortDir; } else { sortKey = k; sortDir = 1; } render(); }
function toggleGrade(g) {
  if (gradeFilter.has(g)) { gradeFilter.delete(g); } else { gradeFilter.add(g); }
  document.querySelectorAll("#gradebox .chipg").forEach(el =>
    el.classList.toggle("on", gradeFilter.has(el.dataset.g)));
  render();
}
$("#ffocus").addEventListener("change", e =>
  { focusedProduct = e.target.value; render(); });
async function refresh() {
  $("#pollstate").textContent = "refreshing…";
  const t0 = performance.now();
  const r = await fetch("/api/status");
  data = await r.json();
  wireToolbar();
  render();
  await fetchSettings().catch(() => {});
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
      "differ from the central repo; sync skips them:<br>" +
      data.conflicts.map(c => {
        const actions = WRITES ?
          `<button class="rowbtn" onclick='syncSkill(${JSON.stringify(c.skill)}, true)'>overwrite (backup first)</button>` +
          `<button class="rowbtn" onclick='adoptOne(${JSON.stringify(c.product)}, ${JSON.stringify(c.skill)})'>adopt</button>` : "";
        return `&nbsp;• ${esc(c.product)}/${esc(c.skill)} ${actions}`;
      }).join("<br>");
  } else { box.hidden = true; }
  const shown = focusedProduct ? [focusedProduct] : data.products;
  const arrow = k => sortKey === k ? (sortDir === 1 ? " ▲" : " ▼") : "";
  $("#headrow").innerHTML =
    `<th class="pcol" onclick='setSort("name")'>skill${arrow("name")}</th>` +
    `<th class="pcol" onclick='setSort("score")'>score${arrow("score")}</th>` +
    shown.map(p =>
      `<th class="pcol" onclick='productModal(${JSON.stringify(p)})' ` +
      `title="drill down"><span class="sortico" ` +
      `onclick='event.stopPropagation(); setSort(${JSON.stringify(p)})'>⇅</span>` +
      `${esc(p)}${arrow(p)}</th>`).join("") + "<th></th>";
  const q = $("#q").value.toLowerCase(), fs = $("#fstate").value;
  const rows = data.skills.filter(k => {
    if (q && !k.name.toLowerCase().includes(q)
        && !(k.description || "").toLowerCase().includes(q)) return false;
    if (fs && !Object.values(k.products).some(p => p.status === fs)) return false;
    if (gradeFilter.size && (!k.audit || !gradeFilter.has(k.audit.grade))) return false;
    return true;
  });
  const rank = st => st === "conflict" ? 0 : st === "missing" ? 1 :
                     st === "ok" ? 2 : 3;
  rows.sort((a, b) => {
    if (!sortKey) return a.name < b.name ? -1 : 1;
    let va, vb;
    if (sortKey === "name") { va = a.name; vb = b.name; }
    else if (sortKey === "score") {
      va = (a.audit || {}).score ?? -1; vb = (b.audit || {}).score ?? -1;
    } else {
      va = rank((a.products[sortKey] || {}).status);
      vb = rank((b.products[sortKey] || {}).status);
    }
    return (va < vb ? -1 : va > vb ? 1 : 0) * sortDir;
  });
  const tb = $("#matrix tbody");
  tb.innerHTML = rows.map(k => {
    const a = k.audit;
    const score = a ? `<span class="score ${a.grade}" onclick='auditModal(${JSON.stringify(k.name)})' title="audit detail">${a.score}/${a.grade}</span>` : "—";
    const actions = WRITES ?
      `<button class="rowbtn" onclick='syncSkill(${JSON.stringify(k.name)}, false)'>sync</button>` +
      `<button class="rowbtn danger" onclick='removeSkill(${JSON.stringify(k.name)})'>remove</button>` : "";
    const cells = shown.map(p => {
      const cell = k.products[p] || { status: "—" };
      const cls = cell.status === "ok" ? "ok " + (cell.method || "") :
                  cell.status === "—" ? "na" : cell.status;
      return `<td><span class="chip ${cls}">${esc(cell.status)}</span></td>`;
    }).join("");
    return `<tr><td class="skill"><span class="skname" onclick='skillModal(${JSON.stringify(k.name)})' title="${esc(k.description || "")}">${esc(k.name)}</span></td><td>${score}</td>${cells}<td>${actions}</td></tr>`;
  }).join("");
}
async function fetchVersion() {
  const r = await fetch("/api/version");
  const v = await r.json();
  $("#ver").textContent = v.version;
  WRITES = !!v.writes;
  $("#modebadge").textContent = WRITES ? "writes: token URL" : "read-only";
  $("#modebadge").className = "badge" + (WRITES ? "" : " ro") +
    (v.latest && v.latest !== v.version ? " upd" : "");
  if (v.latest && v.latest !== v.version) {
    $("#modebadge").title = "a newer skillshuttle is on PyPI";
    $("#modebadge").textContent += " · new: " + v.latest;
  }
  $("#syncall").hidden = !WRITES;
  if (!WRITES && !TOKEN) {
    $("#msg").textContent = "view-only: open the token URL printed at startup to enable write actions";
  }
}
const es = new EventSource("/api/stream");
es.addEventListener("refresh", () => refresh().catch(() => {}));
es.onerror = () => { $("#pollstate").textContent = "stream reconnecting…"; };
$("#q").addEventListener("input", render);
$("#fstate").addEventListener("change", render);
fetchVersion().catch(() => {});
refresh().catch(e => { $("#pollstate").textContent = "error: " + e; });
setInterval(() => refresh().catch(() => {}), 5000);
</script>
</body>
</html>
"""


WRITE_ROUTES = {"/api/sync", "/api/remove", "/api/adopt"}


def make_handler(status_cache: _StatusCache, version: str, *,
                 write_token: str | None = None, read_only: bool = False):
    """Build the request handler class (test-friendly: server addr injected).

    ``write_token`` is the per-launch secret every write request must carry
    in the ``X-Skillshuttle-Token`` header (None = writes disabled);
    ``read_only`` turns every write route into 403 regardless of the token.
    """
    writes_enabled = bool(write_token) and not read_only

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

        def _stream(self) -> None:
            """SSE: push ``refresh`` whenever the central repo changes.

            Reuses watch's snapshot diff (the same level-triggered logic the
            CLI watch uses), so a save in the central repo reaches the
            dashboard in ~2 s instead of the 5 s poll interval.
            """
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            bcast = getattr(self.server, "_sse_bcast", None)
            if bcast is None:
                bcast = _SSEBroadcaster()
                self.server._sse_bcast = bcast  # type: ignore[attr-defined]
                bcast.start()
            evt = bcast.register()
            try:
                self.wfile.write(b"event: connected\ndata: {}\n\n")
                self.wfile.flush()
                while True:
                    evt.wait(timeout=25)  # also acts as the keepalive gap
                    evt.clear()
                    self.wfile.write(b": ping\n\nevent: refresh\ndata: {}\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionAbortedError, OSError):
                return  # client went away; ThreadingHTTPServer moves on
            finally:
                bcast.unregister(evt)

        def _host_ok(self) -> bool:
            """Loopback Host/Origin guard - DNS rebinding targets the reads.

            A remote page that rebinds its DNS to 127.0.0.1 reaches this
            server with an attacker-chosen ``Host``; a real browser session
            always sends ``127.0.0.1:<port>`` (or ``localhost``). Writes are
            already token-gated (cross-origin requests cannot attach the
            custom header), so without this check the reads - the status
            matrix, audit scores - would be the exfiltration target.
            """
            host = urlsplit("//" + (self.headers.get("Host") or ""))
            addr = self.server.server_address
            port = int(addr[1]) if isinstance(addr, tuple) else 0
            if host.hostname not in _LOOPBACK or host.port not in (None, port):
                self._json({"error": "forbidden host"}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).hostname not in _LOOPBACK:
                self._json({"error": "forbidden origin"}, 403)
                return False
            return True

        def do_GET(self) -> None:
            if not self._host_ok():
                return
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send(200, _PAGE, "text/html; charset=utf-8")
            elif path == "/api/status":
                self._json(status_cache.get(build_status_payload))
            elif path == "/api/overview":
                self._json(build_overview_payload())
            elif path == "/api/version":
                self._json({"version": version, "writes": writes_enabled,
                            "latest": _LATEST["v"]})
            elif path == "/api/stream":
                self._stream()
            elif path == "/api/settings":
                self._json(build_settings_payload())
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

        def _write_gate(self) -> bool:
            """True when the write may proceed (token + not read-only)."""
            if read_only:
                self._json({"error": "read-only mode: write routes disabled"}, 403)
                return False
            supplied = self.headers.get("X-Skillshuttle-Token", "")
            # constant-time, over encoded bytes (never raises on odd input)
            if not write_token or not secrets.compare_digest(
                    supplied.encode("utf-8"), write_token.encode("utf-8")):
                self._json({"error": "invalid or missing write token - "
                            "use the token URL printed at startup"}, 403)
                return False
            return True

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", 0) or 0)
            try:
                return json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return {}

        def do_POST(self) -> None:
            # Drain the request body BEFORE any response. Answering a POST
            # whose body was never read closes the socket with unread inbound
            # data, which Windows delivers as a connection RST - the client
            # sees WinError 10053 instead of the 403/404 JSON (flaky, ~1 in
            # 10 rejected writes, any Windows client).
            body = self._body()
            if not self._host_ok():
                return
            path = self.path.split("?", 1)[0]
            if path not in WRITE_ROUTES:
                self._json({"error": "not found"}, 404)
                return
            if not self._write_gate():
                return
            if path == "/api/sync":
                skill = body.get("skill") or None
                expected_confirm = skill or "all"
                if body.get("confirm") != expected_confirm:
                    self._json({"error": "confirm must repeat the skill name "
                                "(or 'all')"}, 400)
                    return
                from .sync import sync_skill

                force = bool(body.get("force"))
                only = body.get("only") or None
                results = sync_skill(skill, verbose=False, force=force, only=only)
                counts = _summary_counts(results)
                _write_log("sync", f"skill={skill or 'all'} force={force} "
                           f"only={only} -> {counts}")
                self._json({"ok": True, "summary": counts, "results": results})
            elif path == "/api/remove":
                skill = body.get("skill") or ""
                if not skill or body.get("confirm") != skill:
                    self._json({"error": "confirm must repeat the skill name"},
                               400)
                    return
                from .sync import remove_skill

                removed = remove_skill(skill, verbose=False)
                _write_log("remove", f"{skill} -> {removed}")
                self._json({"ok": True, "removed": removed})
            elif path == "/api/adopt":
                product = body.get("product") or ""
                skill = body.get("skill") or None
                if not product:
                    self._json({"error": "product (short name) required"}, 400)
                    return
                from .sync import adopt_from_platform

                report = adopt_from_platform(product, skill, verbose=False)
                _write_log("adopt", f"product={product} skill={skill}")
                self._json({"ok": True, "report": json.loads(json.dumps(
                    report, ensure_ascii=False, default=str))})

        def do_PUT(self) -> None:
            self.do_POST()

        def do_DELETE(self) -> None:
            self.do_POST()

    return Handler


def serve(*, port: int = 0, no_browser: bool = False,
          read_only: bool = False) -> None:
    """Run the dashboard until Ctrl+C (the `web` command entry point)."""
    from .. import __version__

    status_cache = _StatusCache()
    write_token = "" if read_only else secrets.token_urlsafe(16)
    handler = make_handler(status_cache, __version__, write_token=write_token,
                           read_only=read_only)
    # warm the cache so the first page load does not pay the cold-scan cost,
    # and let a daemon thread watch PyPI for a newer release (the badge)
    threading.Thread(target=lambda: status_cache.get(build_status_payload),
                     daemon=True, name="status-warmup").start()
    threading.Thread(target=_update_poller, args=(__version__,), daemon=True,
                     name="update-poller").start()
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    bound = server.server_address
    if bound[0] != "127.0.0.1":
        server.server_close()
        raise SystemExit("refusing to bind anything but 127.0.0.1")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    if write_token:
        url += f"?token={write_token}"
    print(f"skillshuttle dashboard: {url}")
    if write_token:
        print("write actions (sync / adopt / remove) work only from this "
              "token URL - share it like a password.")
    else:
        print("read-only mode: write routes disabled.")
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
