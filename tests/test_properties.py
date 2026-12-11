"""Property-based tests for the core filesystem / sync invariants.

Zero-dependency property testing (the repo has no runtime deps by design):
every property runs over a batch of randomly generated cases drawn from a
fixed seed, so runs are reproducible across machines and CI. On failure the
assertion message carries the case index and seed; replay a single case by
re-running with the same seed and slicing to that index.

Each property is the executable form of an invariant in
``docs/invariants.md`` and guards the historical bug listed in its
docstring - the "every fixed bug becomes a property" pass of 2026-12-08:

  P1  v0.13.0  conflict protection (real dirs never modified without --force)
  P2  2026-12-07  --force backup byte-fidelity
  P3  BUGFIX 2026-08-14  status sees extra dirs (ok / conflict / missing)
  P4  2.1  extra-dir conflict reports the extra-dir path, never the primary
  P5  P3-8  shared-dir failure propagates to the secondary product
  P6  v0.25.0  gc removes only dead links, never real dirs or live links
  P7  2026-12-07  summary counts are exhaustive and disjoint
  P8  4.2  atomic JSON write round-trips and leaves no temp files
  P9  documented counterexample  _dirs_equivalent is structural, not content
"""

import contextlib
import json
import random
from contextlib import contextmanager
from itertools import count
from pathlib import Path
from unittest.mock import patch

from agent_skill_manager.services.sync import (
    _write_json_atomic,
    gc_dead_links,
    get_status,
    sync_skill,
)
from agent_skill_manager.services.sync.engine import _classify_counts
from agent_skill_manager.utils.filesystem import (
    _dirs_equivalent,
    backup_path_from_message,
    create_link,
    is_symlink_or_junction,
    remove_path,
)

SEED = 20261208


def _rand_tree(rng: random.Random, root: Path, *, differ: bool = False) -> None:
    """Random small skill-like tree; ``differ`` skews content away from a
    sibling tree generated with the same rng sequence (same names/sizes,
    different bytes - the exact input class P9 needs)."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "SKILL.md").write_text(
        f"---\nname: {root.name}\ndescription: d\n---\nbody\n", encoding="utf-8"
    )
    for i in range(rng.randint(0, 4)):
        payload = "".join(
            rng.choice(["alpha ", "beta\n", "gamma\t", "delta.", "keep this\n"])
            for _ in range(rng.randint(1, 12))
        )
        (root / f"note{i}.md").write_text(payload, encoding="utf-8")
    if rng.random() < 0.4:
        sub = root / "sub"
        sub.mkdir(exist_ok=True)
        (sub / "helper.py").write_text("print('hi')\n", encoding="utf-8")


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root).as_posix()): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _rand_rows(rng: random.Random, n: int) -> list[tuple[str, bool, str]]:
    methods = [
        "junction", "symlink", "copy", "native", "pack", "n/a",
        "conflict", "error: boom", "shared->primary",
    ]
    return [
        (f"p{i}", rng.random() < 0.8, rng.choice(methods))
        for i in range(n)
    ]


# ---------------------------------------------------------------- properties


class TestConflictProtection:
    """P1/P2 - v0.13.0 conflict protection and the 2026-12-07 backup."""

    def test_p1_without_force_a_differing_real_dir_is_never_touched(self, tmp_path):
        rng = random.Random(SEED + 1)
        for case in range(50):
            src = tmp_path / f"c{case}" / "src"
            dst = tmp_path / f"c{case}" / "dst"
            _rand_tree(rng, src)
            _rand_tree(rng, dst)
            before = _snapshot(dst)
            ok, method, msg = create_link(src, dst)
            if method == "conflict":
                assert not ok, f"case {case}: conflict must not report success"
                assert _snapshot(dst) == before, (
                    f"case {case} (seed {SEED + 1}): conflict protection "
                    f"modified a user-maintained directory"
                )
                assert "Real directory differs" in msg
            else:
                # identical (or empty-vs-empty) content may be replaced by a
                # link - that is the documented v0.13.0 rule
                assert ok and method in ("junction", "symlink"), (case, method)
                assert is_symlink_or_junction(dst)

    def test_p2_force_backup_is_byte_identical_to_the_overwritten_copy(self, tmp_path):
        rng = random.Random(SEED + 2)
        for case in range(50):
            src = tmp_path / f"c{case}" / "src"
            dst = tmp_path / f"c{case}" / "dst"
            bk = tmp_path / f"c{case}" / "bk"
            _rand_tree(rng, src)
            _rand_tree(rng, dst)
            before = _snapshot(dst)
            ok, method, msg = create_link(src, dst, force=True, backup_dir=bk)
            if _dirs_equivalent(src, dst):
                # structural equivalence (same paths + sizes) replaces
                # silently even when bytes differ - documented as finding
                # I7a in docs/invariants.md, same root cause as I6
                continue
            assert ok, f"case {case}: force must succeed"
            assert is_symlink_or_junction(dst)
            saved = bk / dst.name
            assert saved.exists(), f"case {case}: no backup written"
            assert _snapshot(saved) == before, (
                f"case {case} (seed {SEED + 2}): backup differs from the "
                f"overwritten copy - data would be lost"
            )
            path = backup_path_from_message(msg)
            assert path is not None and Path(path) == saved


class TestStatusProperties:
    """P3/P4 - extra-dir visibility (BUGFIX 2026-08-14, issue 2.1)."""

    def _patches(self, central, product, primary):
        @contextmanager
        def _ctx():
            with patch("agent_skill_manager.services.sync.CENTRAL_DIR", central), \
                 patch("agent_skill_manager.services.sync.PRODUCTS", [product]), \
                 patch("agent_skill_manager.services.sync.get_product_path",
                       return_value=primary):
                yield
        return _ctx()

    def _product(self, extra_dir):
        return {
            "name": "TestProduct", "short": "testprod",
            "macos_path": Path("unused"), "windows_path": Path("unused"),
            "linux_path": Path("unused"), "sync_method": "symlink",
            "extra_dirs_macos": [extra_dir],
            "extra_dirs_windows": [extra_dir],
            "extra_dirs_linux": [extra_dir],
        }

    def test_p3_status_matches_primary_and_extra_dir_state(self, tmp_path):
        rng = random.Random(SEED + 3)
        for case in range(40):
            base = tmp_path / f"c{case}"
            central = base / "central"
            skill = central / "my-skill"
            _rand_tree(rng, skill)
            primary = base / "primary"
            primary.mkdir()
            extra = base / "extra-skills"
            mode = rng.choice(["link", "copy-equal", "copy-diff", "absent"])
            if mode == "link":
                ok, m, _ = create_link(skill, extra / "my-skill")
                assert ok
            elif mode == "copy-equal":
                (extra / "my-skill").mkdir(parents=True)
                for rel, data in _snapshot(skill).items():
                    dst_file = extra / "my-skill" / rel
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    dst_file.write_bytes(data)
            elif mode == "copy-diff":
                (extra / "my-skill").mkdir(parents=True)
                (extra / "my-skill" / "SKILL.md").write_text(
                    "different", encoding="utf-8")
            with self._patches(central, self._product(extra), primary):
                results = get_status("my-skill")
            assert len(results) == 1, case
            status = results[0]["status"]
            if mode == "link" or mode == "copy-equal":
                assert status == "ok", (case, mode, status)
            elif mode == "copy-diff":
                assert status == "conflict", (case, mode, status)
            else:
                assert status == "missing", (case, mode, status)

    def test_p4_extra_dir_conflict_names_the_extra_dir(self, tmp_path, capsys):
        rng = random.Random(SEED + 4)
        for case in range(20):
            base = tmp_path / f"c{case}"
            central = base / "central"
            skill = central / "my-skill"
            _rand_tree(rng, skill)
            primary = base / "primary"
            primary.mkdir()
            extra = base / "extra-skills"
            (extra / "my-skill").mkdir(parents=True)
            (extra / "my-skill" / "rogue.md").write_text("user work", encoding="utf-8")
            with self._patches(central, self._product(extra), primary):
                sync_skill("my-skill", verbose=True)
            out = capsys.readouterr().out
            assert "extra SKIP conflict" in out, case
            # the conflict cause must reference the extra dir, never the primary
            conflict_line = out.split("extra SKIP")[1].split("\n")[0]
            assert "extra-skills" in conflict_line, (case, conflict_line)
            assert "primary" not in conflict_line, (case, conflict_line)


class TestSyncInvariants:
    """P5/P6/P7 - failure propagation, gc safety, summary conservation."""

    def test_p5_shared_dir_failure_propagates_to_secondary(self, tmp_path):
        rng = random.Random(SEED + 5)
        for case in range(20):
            base = tmp_path / f"c{case}"
            central = base / "central"
            skill = central / "my-skill"
            _rand_tree(rng, skill)
            shared = base / "shared"
            user = shared / "my-skill"
            user.mkdir(parents=True)
            (user / "user.md").write_text("user work", encoding="utf-8")
            products = [
                {"name": "Primary", "short": "primary-prod",
                 "macos_path": shared, "windows_path": shared,
                 "linux_path": shared, "sync_method": "symlink"},
                {"name": "Shadow", "short": "shadow-prod",
                 "macos_path": shared, "windows_path": shared,
                 "linux_path": shared, "sync_method": "symlink"},
            ]
            with patch("agent_skill_manager.services.sync.CENTRAL_DIR", central), \
                 patch("agent_skill_manager.services.sync.PRODUCTS", products), \
                 patch("agent_skill_manager.services.sync.get_product_path",
                       return_value=shared):
                results = sync_skill("my-skill", verbose=False)
            by_short = {s: (ok, m) for s, ok, m in results["my-skill"]}
            assert by_short["primary-prod"][1] == "conflict", case
            assert by_short["shadow-prod"][0] is False, (
                f"case {case}: secondary claimed success on a failed primary"
            )

    def test_p6_gc_never_removes_real_dirs_or_live_links(self, tmp_path):
        rng = random.Random(SEED + 6)
        for case in range(20):
            base = tmp_path / f"c{case}"
            central = base / "central"
            central.mkdir(parents=True)
            live_skill = central / "keepme"
            _rand_tree(rng, live_skill)
            pdir = base / "product"
            pdir.mkdir()
            # live link whose skill still exists in central
            ok, m, _ = create_link(live_skill, pdir / "keepme")
            assert ok
            # dead link whose skill is gone from central
            gone = base / "gone-skill"
            gone.mkdir()
            (gone / "SKILL.md").write_text("x", encoding="utf-8")
            ok, m, _ = create_link(gone, pdir / "stale")
            assert ok
            remove_path(gone)  # the target dies, the link stays behind
            # a user real dir that shares a central skill's name
            (pdir / "handmade").mkdir()
            (pdir / "handmade" / "notes.md").write_text("mine", encoding="utf-8")
            handmade_before = _snapshot(pdir / "handmade")
            with patch("agent_skill_manager.services.sync.CENTRAL_DIR", central), \
                 patch("agent_skill_manager.services.sync.PRODUCTS", [{
                     "name": "P", "short": "p",
                     "macos_path": pdir, "windows_path": pdir,
                     "linux_path": pdir, "sync_method": "symlink",
                 }]), \
                 patch("agent_skill_manager.services.sync.get_product_path",
                       return_value=pdir):
                removed = gc_dead_links(verbose=False)
            assert removed == {"p": ["stale"]}, (case, removed)
            assert is_symlink_or_junction(pdir / "keepme")
            assert (pdir / "keepme" / "SKILL.md").exists()
            assert _snapshot(pdir / "handmade") == handmade_before

    def test_p7_summary_counts_partition_every_row(self):
        rng = random.Random(SEED + 7)
        for case in range(200):
            rows = _rand_rows(rng, rng.randint(0, 40))
            counts = _classify_counts(rows)
            assert sum(counts.values()) == len(rows), (
                f"case {case}: buckets are not exhaustive"
            )
            # independently recomputed expectations for the tricky buckets
            conflicts = sum(1 for _s, _o, m in rows if m == "conflict")
            native = sum(1 for _s, o, m in rows if o and m == "native")
            shared = sum(
                1 for _s, o, m in rows
                if o and isinstance(m, str) and m.startswith("shared->")
            )
            assert counts["conflicts"] == conflicts, case
            assert counts["native"] == native, case
            assert counts["linked"] >= shared, case


class TestAtomicWrite:
    """P8 - regression 4.2: temp files must be cleaned up, data round-trips."""

    def test_p8_atomic_write_round_trips_and_cleans_up(self, tmp_path):
        rng = random.Random(SEED + 8)
        for case in range(60):
            target = tmp_path / f"c{case}" / "settings.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            if rng.random() < 0.3 and target.exists():
                target.write_text('{"old": true}', encoding="utf-8")
            payload = {
                f"key{rng.randint(0, 9)}": rng.choice(
                    [True, False, "x" * rng.randint(0, 20), rng.randint(0, 99)]
                )
                for _ in range(rng.randint(0, 8))
            }
            _write_json_atomic(target, payload)
            assert json.loads(target.read_text(encoding="utf-8")) == payload, case
            leftovers = [p for p in target.parent.iterdir() if p != target]
            assert leftovers == [], (case, leftovers)


class TestSyncIdempotence:
    """P11 - the second consecutive sync must be a no-op on disk writes.

    Links: create_link is called per (skill, product) every run by design
    (verify-then-skip inside), so the observable contract is Summary
    conservation, not a call count. Settings: before A1 the same two
    settings.json files were rewritten once per skill (254 atomic writes
    per full sync, measured 2026-12-09); after A1 the second run must
    perform **zero** atomic writes.
    """

    def _products(self, link_dir, sw_dir):
        return [
            {"name": "LinkProd", "short": "linkprod",
             "macos_path": link_dir, "windows_path": link_dir,
             "linux_path": link_dir, "sync_method": "symlink"},
            {"name": "SwitchProd", "short": "switchprod",
             "macos_path": sw_dir, "windows_path": sw_dir,
             "linux_path": sw_dir, "sync_method": "symlink",
             "settings_file": sw_dir / "settings.json",
             "settings_mode": "skills-switch"},
        ]

    def test_p11_second_consecutive_sync_performs_zero_settings_writes(
            self, tmp_path, monkeypatch):
        import agent_skill_manager.services.sync.settings_io as sio
        from agent_skill_manager.services.sync import sync_skill

        base = tmp_path
        central = base / "central"
        skill = central / "my-skill"
        _rand_tree(random.Random(SEED + 11), skill)
        link_dir = base / "linkprod-dir"
        sw_dir = base / "switchprod-dir"
        link_dir.mkdir(parents=True)
        sw_dir.mkdir(parents=True)
        products = self._products(link_dir, sw_dir)

        writes = {"n": 0}
        real_write = sio._write_json_atomic

        def counting_write(path, data):
            writes["n"] += 1
            real_write(path, data)

        monkeypatch.setattr(sio, "_write_json_atomic", counting_write)
        patches = [
            patch("agent_skill_manager.services.sync.CENTRAL_DIR", central),
            patch("agent_skill_manager.services.sync.PRODUCTS", products),
            patch("agent_skill_manager.services.sync.get_product_path",
                  side_effect=lambda p: sw_dir if p["short"] == "switchprod" else link_dir),
        ]
        with contextlib.ExitStack() as stack:
            for ctx in patches:
                stack.enter_context(ctx)
            first = sync_skill("my-skill", verbose=False)
            after_first = writes["n"]
            second = sync_skill("my-skill", verbose=False)

        # first run wrote the settings file once (the product is new)
        assert after_first == 1, after_first
        # P11 proper: the second run rewrites nothing
        assert writes["n"] == after_first, (
            f"second sync performed {writes['n'] - after_first} redundant "
            f"atomic settings writes"
        )
        # and the observable state is unchanged between the two runs
        assert second == first
        settings = json.loads((sw_dir / "settings.json").read_text(encoding="utf-8"))
        assert settings["skills"]["my-skill"] is True

    def test_p11_summary_counts_are_conserved_across_runs(self, tmp_path, monkeypatch):
        from agent_skill_manager.services.sync import sync_skill

        base = tmp_path
        central = base / "central"
        skill = central / "my-skill"
        _rand_tree(random.Random(SEED + 12), skill)
        link_dir = base / "linkprod-dir"
        sw_dir = base / "switchprod-dir"
        link_dir.mkdir(parents=True)
        sw_dir.mkdir(parents=True)
        products = self._products(link_dir, sw_dir)
        with patch("agent_skill_manager.services.sync.CENTRAL_DIR", central), \
             patch("agent_skill_manager.services.sync.PRODUCTS", products), \
             patch("agent_skill_manager.services.sync.get_product_path",
                   side_effect=lambda p: sw_dir if p["short"] == "switchprod" else link_dir):
            first = sync_skill("my-skill", verbose=False)
            second = sync_skill("my-skill", verbose=False)
        assert first == second


class TestSyncOracle:
    """P10 - differential oracle (A6, 2026-12-10): after random destructive
    events (deleted links, wiped product dirs, user real dirs, central
    edits, added/deleted skills), sync converges to the independently
    computed expected state: every listed skill is linked in every
    non-conflict product slot and points at the central repo, differing
    real dirs are preserved untouched (v0.13.0 conflict protection), the
    central repo is never modified without --force, and a second sync
    changes nothing. This is the guard for any sync-path rewrite (the A6
    skip-if-correct change included).
    """

    def _products(self, prod_dirs):
        return [
            {"name": name, "short": short,
             "macos_path": d, "windows_path": d, "linux_path": d,
             "sync_method": "symlink"}
            for short, name, d in
            (("pa", "ProdA", prod_dirs["pa"]), ("pb", "ProdB", prod_dirs["pb"]))
        ]

    def _product_state(self, pdir):
        """Entry name -> (kind, identity) for state-level idempotence checks."""
        out = {}
        for entry in sorted(pdir.iterdir()):
            if is_symlink_or_junction(entry):
                try:
                    target = str(entry.resolve())
                except OSError:
                    target = None
                out[entry.name] = ("link", target)
            elif entry.is_dir():
                files = tuple(sorted(
                    str(f.relative_to(entry))
                    for f in entry.rglob("*") if f.is_file()
                ))
                out[entry.name] = ("dir", files)
            else:
                out[entry.name] = ("file",)
        return out

    def test_p10_sync_converges_after_random_events(self, tmp_path):
        import shutil as _shutil

        rng = random.Random(SEED + 20)
        for case in range(12):
            base = tmp_path / f"c{case}"
            central = base / "central"
            names = [f"skill-{i}" for i in range(4)]
            for name in names:
                _rand_tree(rng, central / name)
            prod_dirs = {"pa": base / "pa", "pb": base / "pb"}
            for d in prod_dirs.values():
                d.mkdir(parents=True)
            products = self._products(prod_dirs)
            linked = {"pa": set(names), "pb": set(names)}
            conflicted = {"pa": set(), "pb": set()}
            extra_names = iter(count())

            with patch("agent_skill_manager.services.sync.CENTRAL_DIR", central), \
                 patch("agent_skill_manager.services.sync.PRODUCTS", products), \
                 patch("agent_skill_manager.services.sync.get_product_path",
                       side_effect=lambda p, _dirs=prod_dirs: _dirs[p["short"]]):
                sync_skill(None, verbose=False)

                for _event in range(rng.randint(1, 5)):
                    event = rng.choice([
                        "del-link", "del-product-dir", "real-dir-conflict",
                        "touch-central", "add-skill", "del-skill",
                    ])
                    prod = rng.choice(["pa", "pb"])
                    pdir = prod_dirs[prod]
                    if event == "del-link":
                        pool = sorted(linked[prod])
                        if pool:
                            name = rng.choice(pool)
                            remove_path(pdir / name)
                            linked[prod].discard(name)
                    elif event == "del-product-dir":
                        _shutil.rmtree(pdir)
                        pdir.mkdir()
                        linked[prod] = set()
                        conflicted[prod] = set()
                    elif event == "real-dir-conflict":
                        pool = sorted(set(names) - conflicted[prod])
                        if pool:
                            name = rng.choice(pool)
                            remove_path(pdir / name)
                            (pdir / name).mkdir(parents=True)
                            (pdir / name / "user-notes.md").write_text(
                                f"user work {case}", encoding="utf-8")
                            linked[prod].discard(name)
                            conflicted[prod].add(name)
                    elif event == "touch-central":
                        if names:
                            name = rng.choice(names)
                            md = central / name / "SKILL.md"
                            md.write_text(
                                md.read_text(encoding="utf-8") + "x",
                                encoding="utf-8")
                    elif event == "add-skill":
                        name = f"added-{next(extra_names)}"
                        _rand_tree(rng, central / name)
                        names.append(name)
                    elif event == "del-skill" and len(names) > 1:
                        name = rng.choice(names)
                        _shutil.rmtree(central / name)
                        names.remove(name)
                        for p in ("pa", "pb"):
                            linked[p].discard(name)
                            conflicted[p].discard(name)

                central_before = _snapshot(central)
                sync_skill(None, verbose=False)
                assert _snapshot(central) == central_before, (
                    f"case {case}: sync modified the central repo"
                )

                # oracle: per product, the expected final state
                for prod, pdir in prod_dirs.items():
                    for name in names:
                        entry = pdir / name
                        if name in conflicted[prod]:
                            assert entry.is_dir() and not is_symlink_or_junction(entry), (
                                f"case {case}/{prod}/{name}: a preserved conflict "
                                f"real dir was clobbered"
                            )
                        else:
                            assert is_symlink_or_junction(entry), (
                                f"case {case}/{prod}/{name}: expected a link, "
                                f"found {entry.exists()=}"
                            )
                            expected = (central / name).resolve()
                            assert entry.resolve() == expected, (
                                f"case {case}/{prod}/{name}: link points at "
                                f"{entry.resolve()} not {expected}"
                            )
                            assert (entry / "SKILL.md").exists()

                # state-level idempotence: a second sync changes nothing
                before = {p: self._product_state(prod_dirs[p]) for p in prod_dirs}
                sync_skill(None, verbose=False)
                after = {p: self._product_state(prod_dirs[p]) for p in prod_dirs}
                assert after == before, (
                    f"case {case}: the second sync moved product-side state"
                )


class TestEquivalenceRelation:
    """P9 - the documented counterexample in docs/invariants.md (I6).

    ``_dirs_equivalent`` compares relative paths + sizes only. Reflexivity
    holds for every tree; but two trees with identical structure and sizes
    can carry *different bytes* and still count as equivalent - the genuine
    counterexample to content equality, kept as a documented approximation
    (hashing every file would slow the audit-driven status path further).
    """

    def test_p9a_equivalence_is_reflexive_for_random_trees(self, tmp_path):
        rng = random.Random(SEED + 9)
        for case in range(40):
            a = tmp_path / f"c{case}" / "a"
            _rand_tree(rng, a)
            assert _dirs_equivalent(a, a), case

    def test_p9b_counterexample_same_sizes_different_bytes(self, tmp_path):
        rng = random.Random(SEED + 10)
        reproduced = 0
        for case in range(40):
            base = tmp_path / f"c{case}"
            a, b = base / "a", base / "b"
            _rand_tree(rng, a)
            # same relative paths and sizes, different content
            b.mkdir(parents=True)
            for rel, data in _snapshot(a).items():
                flipped = bytes((byte ^ 0x20) for byte in data)
                out = b / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(flipped)
            if _snapshot(a) == _snapshot(b):
                continue  # degenerate: flipping produced identical bytes
            reproduced += 1
            assert _dirs_equivalent(a, b) is True, (
                f"case {case}: the approximation changed - if this fails, "
                f"_dirs_equivalent became content-aware and the docs must "
                f"be updated"
            )
        assert reproduced >= 1, "the counterexample class never reproduced"
