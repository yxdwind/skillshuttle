"""Global test fixtures.

The audit content cache (A2, 2026-12-09) writes to the per-user cache
directory by design. Tests must never touch the real user cache - both
for hygiene and because a warm cache from a previous manual run would
change how many analyses a test observes. Every test therefore gets a
fresh, throwaway cache directory unless it opts out explicitly
(tests/test_audit_cache.py installs its own via the ``cache_dir``
fixture).
"""

from __future__ import annotations

import agent_skill_manager.services.audit_cache as audit_cache
import pytest


@pytest.fixture(autouse=True)
def _isolated_audit_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(audit_cache, "_cache_dir",
                        lambda: tmp_path / "audit-cache")
