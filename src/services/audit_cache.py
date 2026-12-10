"""Content-addressed cache for the static security audit (A2, 2026-12-09).

A full audit of a 127-skill central repo costs ~2.8 s (reads + 47 regex
passes over every file); validating that nothing changed costs ~0.17 s
(stat only). Audit conclusions only depend on file *content*, and content
only changes when (size, mtime_ns) changes for some audited file - so the
reports are cached per skill against that stat fingerprint and reused on
the next run.

Soundness contract (documented in docs/invariants.md I14 and the README):

* the cache is **report-only**: conflict detection, sync and drift never
  read it - they compare directories themselves;
* invalidation = any audited file added/removed/renamed, or any (size,
  mtime_ns) change, or a change of the audit pattern set / dev-mode /
  schema version (all hashed into the header signature);
* the known blind window is a same-size, same-mtime_ns in-place rewrite
  (NTFS mtime granularity is 100 ns and normal editors always bump it);
  ``--refresh`` (status/audit) and ``ASKILL_AUDIT_CACHE=off`` force a
  fresh scan;
* a missing/corrupt cache file self-heals: it is ignored and rebuilt.

Storage lives **outside** the central repository (%LOCALAPPDATA% / XDG
cache dir) so bundles and manifests never see it. Stdlib only, atomic
replace on write, last-writer-wins across processes; a lost race only
means one skill gets re-analysed next run.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..models.report import SkillReport
from .audit import (
    CODE_PATTERNS,
    PROMPT_PATTERNS,
    analyze_all,
    analyze_skill_dir,
    iter_audit_files,
)

_CACHE_VERSION = 1
_write_lock = threading.Lock()


def _cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return base / "skillshuttle" / "cache"


def _cache_file() -> Path:
    return _cache_dir() / "audit-v1.json"


def _signature() -> str:
    """Everything outside the per-file stat map that can change a report."""
    dev_mode = os.environ.get("ASKILL_AUDIT_DEV_MODE", "downweight").lower()
    parts = [str(_CACHE_VERSION), dev_mode]
    for entry in (*PROMPT_PATTERNS, *CODE_PATTERNS):
        compiled = entry[1]
        parts.append(getattr(compiled, "pattern", str(compiled)))
    return hashlib.sha1("\x1e".join(parts).encode("utf-8")).hexdigest()


def audit_cache_enabled() -> bool:
    return os.environ.get("ASKILL_AUDIT_CACHE", "on").lower() != "off"


def _empty_cache(signature: str) -> dict:
    return {"version": _CACHE_VERSION, "signature": signature, "skills": {}}


def _load() -> dict:
    signature = _signature()
    try:
        data = json.loads(_cache_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty_cache(signature)
    if not isinstance(data, dict) or data.get("signature") != signature:
        # pattern set / dev mode / schema changed: invalidate wholesale
        return _empty_cache(signature)
    data.setdefault("skills", {})
    return data


def _save(cache: dict) -> None:
    try:
        path = _cache_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".audit-cache.",
                                        suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False)
                f.flush()
                with contextlib.suppress(OSError):
                    os.fsync(f.fileno())
            os.replace(tmp_path, path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)
            raise
    except Exception:
        pass  # best effort: the cache is an optimisation, never a requirement


def _stat_fingerprint(skill_dir: Path) -> dict:
    """The cache key: root + {relpath: [size, mtime_ns]} of audited files."""
    files: dict[str, list[int]] = {}
    for p in iter_audit_files(skill_dir):
        st = p.stat()  # one stat per file - the audit's own rule
        files[p.relative_to(skill_dir).as_posix()] = [st.st_size, st.st_mtime_ns]
    return {"root": str(skill_dir), "files": files}


def analyze_skill_dir_cached(skill_dir: Path, *, refresh: bool = False) -> SkillReport:
    """``analyze_skill_dir`` served from the content-addressed cache.

    Falls back to a fresh analysis for missing dirs, when disabled, on
    ``refresh=True``, or whenever the stat fingerprint differs; every
    fresh analysis updates the cache.
    """
    skill_dir = Path(skill_dir)
    if refresh or not audit_cache_enabled() or not skill_dir.exists():
        return analyze_skill_dir(skill_dir)
    fingerprint = _stat_fingerprint(skill_dir)
    with _write_lock:
        cache = _load()
        entry = cache["skills"].get(skill_dir.name)
        if entry is not None and entry.get("files") == fingerprint:
            return entry["report"]
        report = analyze_skill_dir(skill_dir)
        cache["skills"][skill_dir.name] = {"files": fingerprint, "report": report}
        _save(cache)
        return report


def analyze_all_cached(central_dir: Path, max_workers: int = 8,
                       *, refresh: bool = False) -> list[SkillReport]:
    """``analyze_all`` with the cache; preserves the sorted-input order."""
    central_dir = Path(central_dir)
    if not central_dir.exists():
        return []
    if refresh or not audit_cache_enabled():
        return analyze_all(central_dir, max_workers)
    skill_dirs = sorted(
        d for d in central_dir.iterdir()
        if d.is_dir() and not d.is_symlink()
    )
    if not skill_dirs:
        return []
    with _write_lock:
        cache = _load()
    signature = cache["signature"]

    def _work(indexed: tuple[int, Path]) -> tuple[int, SkillReport, str, dict | None]:
        i, d = indexed
        fingerprint = _stat_fingerprint(d)
        entry = cache["skills"].get(d.name)
        if entry is not None and entry.get("files") == fingerprint:
            return i, entry["report"], d.name, None
        report = analyze_skill_dir(d)
        return i, report, d.name, {"files": fingerprint, "report": report}

    results: list[SkillReport | None] = [None] * len(skill_dirs)
    updates: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=min(len(skill_dirs), max_workers)) as pool:
        for i, report, name, update in pool.map(_work, enumerate(skill_dirs)):
            results[i] = report
            if update is not None:
                updates[name] = update
    if updates:
        with _write_lock:
            fresh = _load()  # merge into the latest on-disk state
            fresh["skills"].update(updates)
            names = {d.name for d in skill_dirs}
            for key in [k for k in fresh["skills"] if k not in names]:
                del fresh["skills"][key]
            fresh["signature"] = signature
            fresh["version"] = _CACHE_VERSION
            _save(fresh)
    return [r for r in results if r is not None]
