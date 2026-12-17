"""Utility functions for cross-platform file system operations."""

import os
import platform
import shutil
import subprocess
from pathlib import Path

# Windows-only private stdlib API used to create junctions with a single
# syscall instead of spawning ``cmd /c mklink`` (~0.1 ms vs ~60 ms per link;
# on a 1646-link full sync that is the difference between ~90 s and ~5 s
# of link creation). Falls back to the mklink subprocess when unavailable
# (non-CPython interpreters) or on any error, so behaviour is unchanged.
try:
    import _winapi
    # getattr on purpose: typeshed exposes CreateJunction only in the win32
    # stub branch, so a linux mypy run (CI) cannot see a direct attribute
    # call, while Windows mypy would flag a conditional ignore as unused,
    # and ruff 0.16.x forbids constant 2-arg getattr (B009). Resolving the
    # function once at import time with a default satisfies all three; a
    # missing attribute (non-CPython) simply disables the fast path.
    _CreateJunction = getattr(_winapi, "CreateJunction", None)
except ImportError:  # non-Windows / non-CPython: module stays None
    _CreateJunction = None

IS_WINDOWS = platform.system() == "Windows"

# Windows FILE_ATTRIBUTE_REPARSE_POINT. Python exposes the raw attribute mask
# as ``os.stat_result.st_file_attributes`` on Windows, so a reparse point
# (junction or symlink) can be recognised without spawning ``fsutil``.
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def is_symlink_or_junction(path: Path) -> bool:
    """Check if path is a symlink (macOS/Linux) or junction (Windows).

    Detects *dead* links too - a junction whose target directory was deleted.
    ``Path.exists()`` follows the link, so it reports ``False`` for those, and
    ``Path.is_symlink()`` is ``False`` for a Windows junction regardless. The
    reparse-point attribute is therefore read from ``os.lstat()``, which opens
    the path itself rather than its target.

    This matters for cleanup: ``skillshuttle watch`` and ``skillshuttle remove`` detect a
    deleted skill and must still recognise (and drop) the junctions left in
    every product, otherwise each product keeps a dead junction that surfaces
    as a broken skill entry in the IDE.

    Args:
        path: Path to check.

    Returns:
        True if the path is a symlink or junction point.
    """
    if IS_WINDOWS:
        try:
            attrs = getattr(os.lstat(path), "st_file_attributes", 0)
        except OSError:
            return False
        return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)
    return path.is_symlink()


def _link_targets(dst: Path, src: Path) -> bool:
    """True when *dst* is an existing link whose resolved target == *src*.

    The resolve comparison is exact (Windows ``PurePath`` equality is
    case-insensitive and both sides go through the same final-path
    canonicalisation). A dead link raises on ``resolve()`` and counts as
    "not correct", so the recreate path below repairs it as before.
    """
    if not is_symlink_or_junction(dst):
        return False
    try:
        return dst.resolve() == src
    except OSError:
        return False


def create_link(
    src: Path,
    dst: Path,
    force: bool = False,
    backup_dir: Path | None = None,
) -> tuple:
    """Create symlink (macOS) or junction (Windows) from src to dst.

    Automatically falls back to copy if link creation fails.

    Conflict protection (v0.13.0): if ``dst`` already exists as a *real*
    directory (not a link) whose content differs from ``src``, it is left
    untouched and ``(False, "conflict", ...)`` is returned - a plain
    ``rm + link`` here would silently destroy a user-maintained skill.
    Identical content is safe to replace with a link and proceeds.  Pass
    ``force=True`` to overwrite a differing directory anyway.

    Safety net (2026-12-07): with ``force=True`` and ``backup_dir`` set, the
    differing directory is copied to ``backup_dir/<dst.name>`` before it
    is removed, and the returned message records the backup path so the
    sync engine can surface it (``backup_path_from_message``).

    Args:
        src: Source directory (must exist).
        dst: Destination path for the link.
        force: Overwrite an existing real directory even when it differs.
        backup_dir: Directory to save a copy of a differing real directory
            into before ``force`` removes it (``backup_dir/<dst.name>``).
            Ignored without ``force``. A ``None`` (default) keeps the
            pre-2026-12-07 behaviour of overwriting without a backup.

    Returns:
        Tuple of (success, method, message) where method is one of:
        'symlink', 'junction', 'copy', 'conflict', 'error'.
    """
    src = Path(src).resolve()
    dst = Path(dst)

    if not src.exists():
        return False, "error", f"Source does not exist: {src}"

    # A6 (2026-12-10): a link that already points exactly at src is left
    # untouched. The steady-state sync used to rmdir + recreate every valid
    # junction on every run - measured 2026-12-10: _winapi.CreateJunction
    # 1.41 s + nt.rmdir 0.40 s per full sync, the single largest cost.
    # Skipping is semantically identical (a junction is a pointer; the
    # content it exposes always lives in the central repo) and guarded by
    # the P10 differential-oracle property test.
    if _link_targets(dst, src):
        verb = "Junction" if IS_WINDOWS else "Symlink"
        method = "junction" if IS_WINDOWS else "symlink"
        return (True, method, f"{verb} already correct: {dst} -> {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)

    # Remove existing link/dir if present
    backup_path: Path | None = None
    if dst.exists() or dst.is_symlink():
        if is_symlink_or_junction(dst):
            dst.rmdir()
        elif dst.is_dir():
            differs = not _dirs_equivalent(src, dst)
            if not force and differs:
                return (
                    False,
                    "conflict",
                    (f"Real directory differs from central repo: {dst} "
                     "(use --force to overwrite - the old copy is backed up, "
                     "or 'skillshuttle adopt' to keep a copy)"),
                )
            if force and differs and backup_dir is not None:
                # 2026-12-07: never destroy a differing real dir without a copy
                # when the caller offered a backup location.
                backup_path = Path(backup_dir) / dst.name
                backup_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(dst, backup_path)
            shutil.rmtree(dst)
        else:
            dst.unlink()

    result = _create_junction(src, dst) if IS_WINDOWS else _create_symlink(src, dst)
    if backup_path is not None:
        success, method, message = result
        result = (success, method, message + f" (old copy backed up: {backup_path})")
    return result


def backup_path_from_message(message: str) -> str | None:
    """Extract the backup path ``create_link`` embedded in its message.

    ``create_link`` appends ``(old copy backed up: <path>)`` when ``force``
    saved a differing real directory; this parses it back out so callers
    (the sync engine summary) can report the exact location.

    Returns:
        The backup path string, or None when the message carries no backup.
    """
    marker = "(old copy backed up: "
    if marker not in message:
        return None
    return message.split(marker, 1)[1].rsplit(")", 1)[0]


def _dirs_equivalent(a: Path, b: Path) -> bool:
    """Cheap recursive comparison: same relative file paths and sizes.

    Content hashes would be exact but slow for big skills; path+size catches
    the realistic "user edited something" case while keeping sync fast.
    """
    def listing(root: Path) -> dict[str, int] | None:
        out: dict[str, int] = {}
        try:
            for p in root.rglob("*"):
                if p.is_symlink():
                    return None  # any link inside -> treat as different
                if p.is_file():
                    out[str(p.relative_to(root).as_posix())] = p.stat().st_size
                elif p.is_dir():
                    out[str(p.relative_to(root).as_posix()) + "/"] = -1
        except OSError:
            return None
        return out

    la, lb = listing(Path(a)), listing(Path(b))
    if la is None or lb is None:
        return False
    return la == lb


def _create_junction(src: Path, dst: Path) -> tuple:
    """Create a Windows junction point. Falls back to copy on failure.

    Prefers ``_winapi.CreateJunction`` (one syscall, no process spawn);
    any error retries once via ``cmd /c mklink`` and finally copies, so the
    returned ``(success, method, message)`` contract is unchanged.
    """
    if _CreateJunction is not None:
        try:
            _CreateJunction(str(src), str(dst))
            return True, "junction", f"Junction created: {dst} -> {src}"
        except Exception:
            pass  # fall through to the mklink subprocess, then to copy
    try:
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if result.returncode == 0:
            return True, "junction", f"Junction created: {dst} -> {src}"
        else:
            shutil.copytree(src, dst)
            return True, "copy", f"Junction failed, copied: {dst}"
    except Exception as e:
        shutil.copytree(src, dst)
        return True, "copy", f"Junction error ({e}), copied: {dst}"


def _create_symlink(src: Path, dst: Path) -> tuple:
    """Create a Unix/macOS symlink. Falls back to copy on failure."""
    try:
        os.symlink(str(src), str(dst))
        return True, "symlink", f"Symlink created: {dst} -> {src}"
    except OSError as e:
        shutil.copytree(src, dst)
        return True, "copy", f"Symlink failed ({e}), copied: {dst}"


def copy_skill(src: Path, dst: Path) -> None:
    """Copy a skill directory from src to dst, replacing if exists.

    Args:
        src: Source directory.
        dst: Destination directory.
    """
    src = Path(src).resolve()
    dst = Path(dst)

    if dst.exists() or dst.is_symlink():
        if is_symlink_or_junction(dst):
            dst.rmdir()
        elif dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst)


def is_safe_name(name: str) -> bool:
    """True when *name* is exactly one safe path component.

    The component check of :func:`safe_child_path`, exposed separately for
    callers that must distinguish "bad name" from "resolves outside the
    base" (e.g. a central entry that is itself a link resolving elsewhere).
    """
    if not name or name in (".", ".."):
        return False
    candidate = Path(name)
    if candidate.is_absolute() or candidate.name != name or candidate.drive or candidate.root:
        return False
    # four independent rejection rules - collapsing the last pair into one
    # negated expression (SIM103) would hide which rule fired
    if os.sep in name or (os.altsep and os.altsep in name):  # noqa: SIM103
        return False
    return True


def safe_child_path(base: Path, name: str) -> Path | None:
    """Join *name* under *base*, or return None if it could escape *base*.

    Skill names arrive from CLI arguments, candidate dicts and the adoption
    ledger. They must never be joined blindly into a path that is later
    deleted or copied to: ``../x``, ``a/b``, an absolute path or a Windows
    drive/UNC name would all escape the central repository. This check is
    deliberately strict - a skill name is one path component, nothing more.

    The returned path is resolved (``strict=False`` so a not-yet-created
    destination still works) and verified to be a direct child of the
    resolved *base*. Symlinks in *base* are followed on both sides, so a base
    that is itself a junction is handled consistently.
    """
    base = Path(base)
    if not is_safe_name(name):
        return None
    try:
        resolved = (base / name).resolve()
        root = base.resolve()
    except (OSError, RuntimeError):
        return None
    if resolved.parent != root:
        return None
    return resolved


def remove_path(path: Path) -> None:
    """Remove a path whether it's a symlink, junction, directory, or file.

    Also removes *dead* links (a junction whose target is gone): those fail
    both ``exists()`` and ``is_symlink()`` on Windows, so the link test runs
    first and is ``lstat``-based. A link is always removed as a link - never
    through its target - so deleting a dead junction can never touch (what is
    left of) the central repository.

    Args:
        path: Path to remove.
    """
    path = Path(path)
    if is_symlink_or_junction(path):
        try:
            path.rmdir()  # Windows junction (a directory reparse point)
        except OSError:
            path.unlink()  # POSIX symlink, including a dangling one
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.is_file():
        path.unlink()


def read_skill_metadata(skill_dir: Path) -> dict:
    """Read metadata from a skill's SKILL.md frontmatter.

    Args:
        skill_dir: Directory containing SKILL.md.

    Returns:
        Dict with 'name' and 'description' keys (may be empty).
    """
    meta = {"name": "", "description": ""}
    skill_md = Path(skill_dir) / "SKILL.md"
    if not skill_md.exists():
        return meta
    try:
        content = skill_md.read_text(encoding="utf-8")
        for line in content.split("\n"):
            if line.startswith("name:"):
                meta["name"] = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                meta["description"] = line.split(":", 1)[1].strip()
                break
    except Exception:
        pass
    return meta
