"""A5 (2026-12-09): the CLI module must import lazily.

Measured warm-import marginals that motivated the cut (2026-12-09):
services.audit_cache ~63 ms, services.doctor ~21 ms, services.get ~19 ms,
services.sync pulls the audit chain transitively. A module-level import of
any of them makes **every** command - including ``version`` and ``--help``
- pay for what it never runs.

``config.products`` is deliberately allowed through the parser path: the
top-level help text needs the product count, and after the single
``platform.system()`` fix its body costs ~16 ms - caching or hardcoding
the count would trade a real number for a stale one.
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

_HEAVY = [
    "agent_skill_manager.services.audit",
    "agent_skill_manager.services.doctor",
    "agent_skill_manager.services.get",
]


def test_importing_cli_pulls_no_heavy_service_module():
    code = (
        "import sys\n"
        "import agent_skill_manager.controllers.cli\n"
        "loaded = [m for m in " + repr(_HEAVY) + " if m in sys.modules]\n"
        "assert not loaded, f'lazy-import violated: {loaded}'\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=str(REPO),
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_importing_sync_pulls_no_audit_chain():
    """The sync -> audit import edge stays cut (A5): install.py imports
    audit_report, which must resolve its analyzers lazily."""
    code = (
        "import sys\n"
        "import agent_skill_manager.services.sync\n"
        "loaded = [m for m in ['agent_skill_manager.services.audit',\n"
        " 'agent_skill_manager.services.audit_cache'] if m in sys.modules]\n"
        "assert not loaded, f'sync pulled the audit chain: {loaded}'\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=str(REPO),
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_light_commands_still_work_from_a_lazy_import():
    """``version`` and ``--help`` must run end-to-end without the heavy
    modules - they are the shortest commands and the biggest relative win."""
    code = (
        "import sys\n"
        "import agent_skill_manager.controllers.cli as cli\n"
        "cli.main(['version'])\n"
        "heavy = [m for m in " + repr(_HEAVY) + " if m in sys.modules]\n"
        "assert not heavy, f'version pulled heavy modules: {heavy}'\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=str(REPO),
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
