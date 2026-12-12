"""Path-traversal regressions for skill names (Socket audit, 2026-12-12).

Three code paths used to join an unvalidated name into a path that is later
deleted or copied: ``remove_skill``, ``auto_adopt.adopt_one`` and
``auto_adopt.undo``. A crafted name such as ``../outside`` must never touch
anything outside the central repository.
"""
from __future__ import annotations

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
