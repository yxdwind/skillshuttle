"""PyInstaller launcher for the native single-file build.

Scripts/build_native.py (local) and .github/workflows/binaries.yml (CI)
both compile this file; keep it the single source of truth for the
native entry point.

The UTF-8 reconfigure comes first because PyInstaller ignores
PYTHONUTF8/PYTHONIOENCODING: on a Windows console with a legacy code
page (GBK) every non-ASCII print - status warnings, the sync summary -
dies with UnicodeEncodeError (measured 2026-12-13).
"""
import sys

try:
    # reconfigure lives on io.TextIOWrapper, not on the TextIO protocol
    # mypy checks against - hence the targeted ignores (guarded anyway)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
except Exception:
    pass

from agent_skill_manager.controllers.cli import main

sys.exit(main())
