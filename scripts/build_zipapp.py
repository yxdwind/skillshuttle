"""Build the single-file ``skillshuttle-<version>.pyz`` standalone.

Thin wrapper over ``build_zipapp`` in scripts/release.py so the artifact
can be built without running a full release:

    python scripts/build_zipapp.py [--out DIR]
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "release_script", REPO / "scripts" / "release.py")
assert SPEC is not None and SPEC.loader is not None
rel = importlib.util.module_from_spec(SPEC)
sys.modules["release_script"] = rel
SPEC.loader.exec_module(rel)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the single-file skillshuttle .pyz (pure stdlib zipapp).")
    parser.add_argument("--out", default=str(REPO / "dist"),
                        help="output directory (default: dist/)")
    args = parser.parse_args()

    version = rel.current_version()
    pyz = rel.build_zipapp(Path(args.out), version)
    rel.smoke_zipapp(pyz)
    print(f"built {pyz}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
