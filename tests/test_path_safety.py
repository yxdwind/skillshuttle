"""Path-traversal regressions for skill names (Socket audit, 2026-12-12).

Three code paths used to join an unvalidated name into a path that is later
deleted or copied: ``remove_skill``, ``auto_adopt.adopt_one`` and
``auto_adopt.undo``. A crafted name such as ``../outside`` must never touch
anything outside the central repository.
"""
from __future__ import annotations

import os
import subprocess
import sys

import agent_skill_manager.services.auto_adopt as aamod
import agent_skill_manager.services.sync.engine as engine
import pytest
from agent_skill_manager.utils.filesystem import safe_child_path


@pytest.mark.parametrize("name", [
    "../outside",
    "a/b",
    "..",
    ".",
    "",
    "/tmp/outside",
])
def test_safe_child_path_rejects_escaping_names(tmp_path, name):
    assert safe_child_path(tmp_path, name) is None


def test_safe_child_path_rejects_windows_separator_on_windows(tmp_path):
    """Backslash is a separator on Windows, a legal filename char on POSIX."""
    if sys.platform != "nt":
        pytest.skip("backslash is not a path separator on POSIX")
    assert safe_child_path(tmp_path, "a\\b") is None


@pytest.mark.parametrize("name", ["alpha", "my-skill-2", "x" * 40])
def test_safe_child_path_accepts_plain_names(tmp_path, name):
    assert safe_child_path(tmp_path, name) == (tmp_path / name).resolve()


def test_safe_child_path_rejects_a_link_that_escapes(tmp_path):
    """A name resolving through a symlink to a sibling of base is rejected."""
    base = tmp_path / "base"
    base.mkdir()
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    link = base / "escape"
    try:
        link.symlink_to(sibling, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable on this platform")
    assert safe_child_path(base, "escape") is None


def test_remove_skill_rejects_traversal_without_deleting(tmp_path, monkeypatch, capsys):
    """remove_skill('../outside') must not delete the sibling directory."""
    central = tmp_path / "central"
    central.mkdir()
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(engine._pkg, "CENTRAL_DIR", central)
    monkeypatch.setattr(engine._pkg, "PRODUCTS", [])

    assert engine.remove_skill("../victim") == []
    assert (victim / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert "Invalid skill name" in capsys.readouterr().out


def _make_link(link, target):
    """Junction on Windows (no admin rights needed), symlink elsewhere."""
    if sys.platform == "win32":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", check=False)
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        os.symlink(target, link)


def test_remove_skill_central_link_removed_as_link(tmp_path, monkeypatch, capsys):
    """A central entry that is itself a link must be removed as a link -
    never through rmtree (Python 3.12+ refuses reparse points with
    'Cannot call rmtree on a symbolic link') and never through its target
    (field report: `remove statechart` crashed this way on 2026-12-16)."""
    central = tmp_path / "central"
    central.mkdir()
    real = tmp_path / "real-statechart"
    real.mkdir()
    (real / "SKILL.md").write_text("x", encoding="utf-8")
    link = central / "statechart"
    _make_link(link, real)
    monkeypatch.setattr(engine._pkg, "CENTRAL_DIR", central)
    monkeypatch.setattr(engine._pkg, "PRODUCTS", [])

    assert engine.remove_skill("statechart") == ["central"]
    assert not link.exists()
    assert (real / "SKILL.md").read_text(encoding="utf-8") == "x"
    assert "warning" in capsys.readouterr().out


def test_remove_skill_central_real_dir_uses_rmtree(tmp_path, monkeypatch):
    """Real central directories keep the plain rmtree semantics (no
    warning, directory fully removed)."""
    central = tmp_path / "central"
    (central / "statechart").mkdir(parents=True)
    (central / "statechart" / "SKILL.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr(engine._pkg, "CENTRAL_DIR", central)
    monkeypatch.setattr(engine._pkg, "PRODUCTS", [])

    assert engine.remove_skill("statechart") == ["central"]
    assert not (central / "statechart").exists()


def test_sources_traversal_rejected_without_touching_victim(tmp_path, monkeypatch):
    """rollback/update/snapshot must not join traversal names into
    destructive operations - rollback's join reaches shutil.move and
    rmtree outside the central repo (field audit 2026-12-17, the same
    class the Socket audit fixed for remove/adopt/undo)."""
    import agent_skill_manager.services.sources as sources_mod

    central = tmp_path / "central"
    central.mkdir()
    victim = tmp_path / "victim"
    (victim / "last").mkdir(parents=True)
    (victim / "keep.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(sources_mod, "CENTRAL_DIR", central)

    assert sources_mod.snapshot_skill("../../victim") is None
    assert sources_mod.rollback_skill("../../victim") is False
    assert sources_mod.update_skill("../../victim") is False
    assert sources_mod.check_update("../../victim")["status"] == "untracked"
    assert (victim / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert (victim / "last").exists()
    assert not (central / "victim").exists()


def test_adopt_one_rejects_traversal(tmp_path):
    """A crafted candidate name must not copy outside the central repo."""
    central = tmp_path / "central"
    central.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "SKILL.md").write_text("secret", encoding="utf-8")
    candidate = {"name": "../outside", "product_short": "proda",
                 "source_path": str(outside), "content_hash": "x"}
    result = aamod.adopt_one(candidate, central=central, verbose=False)
    assert result["status"] == "failed"
    assert result["reason"] == "unsafe skill name"
    assert not (central / "outside").exists()
    assert (outside / "SKILL.md").exists()


def test_adopt_one_rejects_nested_links(tmp_path):
    """copytree must not follow a nested link into files outside the source."""
    central = tmp_path / "central"
    central.mkdir()
    source = tmp_path / "source"
    source.mkdir()
    (source / "SKILL.md").write_text("---\nname: alpha\n---\nbody", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    try:
        (source / "leak").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable on this platform")
    candidate = {"name": "alpha", "product_short": "proda",
                 "source_path": str(source), "content_hash": "x"}
    result = aamod.adopt_one(candidate, central=central, verbose=False)
    assert result["status"] == "failed"
    assert "nested link" in result["reason"]
    assert not (central / "alpha").exists()


def test_undo_plan_ignores_a_poisoned_ledger_name(tmp_path):
    """An edited ledger with '../victim' must not produce an escape plan."""
    central = tmp_path / "central"
    central.mkdir()
    ledger = {"entries": {"../victim": {"source_path": str(tmp_path),
                                       "product_short": "proda"}}}
    (central / aamod.AUDIT_FILE).write_text(
        __import__("json").dumps(ledger), encoding="utf-8")
    assert aamod.undo_plan("../victim", central=central, products=[]) is None

def test_remove_dry_run_deletes_nothing(tmp_path, monkeypatch, capsys):
    """--dry-run prints the plan (central + would-be product links) and
    leaves every byte on disk."""
    central = tmp_path / "central"
    (central / "statechart").mkdir(parents=True)
    (central / "statechart" / "SKILL.md").write_text("x", encoding="utf-8")
    pdir = tmp_path / "product"
    (pdir / "statechart").mkdir(parents=True)
    (pdir / "statechart" / "SKILL.md").write_text("x", encoding="utf-8")
    fake = {"short": "fakeprod", "sync_method": "symlink"}
    monkeypatch.setattr(engine._pkg, "CENTRAL_DIR", central)
    monkeypatch.setattr(engine._pkg, "PRODUCTS", [fake])
    monkeypatch.setattr(engine._pkg, "get_product_path",
                        lambda p: pdir, raising=False)

    assert engine.remove_skill("statechart", dry_run=True) == [
        "fakeprod", "central"]
    assert (central / "statechart" / "SKILL.md").exists()
    assert (pdir / "statechart" / "SKILL.md").exists()
    out = capsys.readouterr().out
    assert "would remove link" in out or "would rmtree" in out
    assert "Dry-run plan" in out and "nothing deleted" in out


def test_remove_dry_run_central_link_left_in_place(tmp_path, monkeypatch, capsys):
    """The link-shaped central entry survives a dry run too (the plan
    names it as a link removal)."""
    central = tmp_path / "central"
    central.mkdir()
    real = tmp_path / "real-statechart"
    real.mkdir()
    (real / "SKILL.md").write_text("x", encoding="utf-8")
    link = central / "statechart"
    _make_link(link, real)
    monkeypatch.setattr(engine._pkg, "CENTRAL_DIR", central)
    monkeypatch.setattr(engine._pkg, "PRODUCTS", [])

    assert engine.remove_skill("statechart", dry_run=True) == ["central"]
    assert link.exists()
    assert (real / "SKILL.md").exists()
    assert "would remove link" in capsys.readouterr().out

