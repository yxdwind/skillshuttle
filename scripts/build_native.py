"""Build native single-file executables (skillshuttle-<version>-<platform>.exe/bin).

Option B (2026-12-13): for users who cannot install Python at all. The
package is pure stdlib, so PyInstaller bundles it cleanly; the build runs
inside an isolated venv that contains ONLY the wheel + pyinstaller (no
repo-state dependency), like the wheel smoke path in scripts/release.py.

Windows build is verified locally; macOS/Linux builds run in CI
(.github/workflows/binaries.yml, triggered when a GitHub Release is
published) and attach their binaries to that release.

    python scripts/build_native.py [--out DIR] [--version X.Y.Z]
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "release_script", REPO / "scripts" / "release.py")
assert SPEC is not None and SPEC.loader is not None
rel = importlib.util.module_from_spec(SPEC)
sys.modules["release_script"] = rel
SPEC.loader.exec_module(rel)


def _run(cmd: list[str], env_extra: dict | None = None, **kw) -> None:
    print("  $", " ".join(cmd))
    env = None
    if env_extra is not None:
        # strip keys by passing them with a None value: the AutoClaw exec
        # environment injects PIP_USER=1, which makes pip refuse installs
        # inside a venv ("Can not perform a '--user' install")
        env = dict(os.environ)
        for key, value in env_extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
    subprocess.run(cmd, check=True, env=env, **kw)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build a native single-file skillshuttle binary (PyInstaller).")
    parser.add_argument("--out", default=str(REPO / "dist"),
                        help="output directory (default: dist/)")
    parser.add_argument("--version", default=rel.current_version(),
                        help="version tag for the artifact name (default: pyproject version)")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    version = args.version
    wheel_dir = out / "wheel"
    wheel_dir.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="skillshuttle-native-"))
    venv_dir = work / "venv"
    try:
        # 1. wheel (same artifact PyPI serves)
        print("[1/4] building the wheel")
        _run(["uv", "build", "--wheel", "--out-dir", str(wheel_dir)])
        wheel = sorted(wheel_dir.glob("skillshuttle-*.whl"))[-1]

        # 2. isolated build venv: wheel + pyinstaller, nothing else
        print("[2/4] creating the isolated build venv")
        builder = venv.EnvBuilder(with_pip=True)
        builder.create(venv_dir)
        bin_dir = venv_dir / ("Scripts" if os.name == "nt" else "bin")
        pip = str(bin_dir / "pip")
        _run([pip, "install", "--quiet", str(wheel), "pyinstaller"],
             env_extra={"PIP_USER": None, "PYTHONUSERBASE": None})

        # 3. onefile build from a tiny launcher (imports resolve through the
        #    installed wheel; completion subpackage is collected by the wheel
        #    layout automatically)
        print("[3/4] running PyInstaller (onefile)")
        launcher = work / "launcher.py"
        # single source of truth: the committed launcher (used by CI too)
        shutil.copy2(REPO / "scripts" / "launcher_native.py", launcher)
        suffix = ".exe" if os.name == "nt" else ""
        plat = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}[platform.system()]
        name = f"skillshuttle-{version}-{plat}{suffix}"
        _run([
            str(bin_dir / "pyinstaller"), "--onefile", "--clean", "--noconfirm",
            "--name", name,
            "--distpath", str(out),
            "--workpath", str(work / "pyi-work"),
            "--specpath", str(work / "pyi-spec"),
            str(launcher),
        ])
        artifact = out / name
        if not artifact.exists():
            raise SystemExit(f"PyInstaller produced no file: {artifact}")

        # 4. smoke: the exe must run version and status on its own
        print("[4/4] smoke")
        probe = subprocess.run(
            [str(artifact), "version"], capture_output=True, text=True, timeout=120)
        if probe.returncode != 0 or "skillshuttle v" not in probe.stdout:
            raise SystemExit(
                f"exe smoke failed:\n{probe.stdout[-500:]}\n{probe.stderr[-500:]}")
        print(f"    smoke: {probe.stdout.strip()}")
        print(f"built {artifact}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    import shutil
    sys.exit(main())
