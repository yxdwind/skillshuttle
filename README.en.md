<div align="center">

<img src="docs/logo.png" alt="Skillshuttle logo" width="140"/>

# Skillshuttle

[English](README.en.md) | [简体中文](README.md)

> ⚠️ **Do not `pip install askill`** — the `askill` package on PyPI is an unrelated project. Install with `pip install skillshuttle`; the command is `skillshuttle` (the `askill` alias is installed alongside it).
> 📦 **Upgrading from 0.x** (the package used to be `cn-skill-sync`): uninstall the old distribution and install the new one once — skills and config are untouched. See [docs/upgrade-to-1.0.md](docs/upgrade-to-1.0.md).

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-0078D4?logo=linux&logoColor=white)](https://github.com/yxdwind/skillshuttle)
[![License](https://img.shields.io/badge/License-MIT-22c55e?logo=opensourceinitiative&logoColor=white)](LICENSE)
[![CI](https://github.com/yxdwind/skillshuttle/actions/workflows/ci.yml/badge.svg)](https://github.com/yxdwind/skillshuttle/actions/workflows/ci.yml) [![Tests](https://img.shields.io/badge/Tests-621-22c55e)](tests/)
[![skills.sh](https://skills.sh/b/yxdwind/skillshuttle)](https://skills.sh/yxdwind/skillshuttle)
[![Products](https://img.shields.io/badge/Products-14%20supported-8b5cf6)](#supported-products-14)

**Develop once, sync to 14 products** — one cross-platform manager for Skill installation and sync across Chinese AI agent products

[Quick start](#quick-start) · [How it works](#how-it-works) · [Supported products](#supported-products-14) · [Install](#install) · [Command reference](#command-reference) · [Extend it](#extend-it)

</div>

---

## Quick start

```bash
pip install skillshuttle

skillshuttle status                                   # which products exist here and what is installed where
skillshuttle sync                                     # distribute the central repo to every product
skillshuttle install --sync yxdwind/skills@skill-doctor   # install a skill from GitHub and sync it
skillshuttle watch                                    # optional: keep running and auto-sync every change
```

Three concepts are all you need:

- **Central repository** `~/.agents/skills/` — the single home of all your skills. Edit here.
- **Link distribution** — `sync` puts a link in each product's skills directory that points at the central repo (junction on Windows, symlink on macOS / Linux), so only one copy lives on disk.
- **Live sync** — `watch` monitors the central repo and syncs every save to every product.

## The Problem

Every Chinese AI agent product keeps its own skills directory, so one skill has to be copied into each of them by hand:

```
~/.openclaw-autoclaw/skills/my-skill/   ← AutoClaw2
~/.config/agents/skills/my-skill/      ← Kimi
~/.workbuddy/skills/my-skill/          ← WorkBuddy
~/.trae-cn/skills/my-skill/            ← Trae CN
~/.codebuddy/skills/my-skill/          ← CodeBuddy
~/.comate/skills/my-skill/             ← Comate
~/.qoder-cn/skills/my-skill/           ← Qoder CN
... and again after every edit
```

**skillshuttle** solves it with one central repo and one-command distribution: change it once, synced everywhere.

## How It Works

![Architecture](docs/architecture.svg)

**Core design**: the central repo `~/.agents/skills/` is the single source of truth, distributed to every product through symlinks (macOS / Linux) or junctions (Windows). DuMate has no filesystem access, so it gets a .zip to upload by hand.

- **Windows**: junctions are created with the native `_winapi` syscall first (~25x faster than spawning a `mklink /J` subprocess), falling back to `mklink /J` when unavailable; neither needs administrator rights
- **macOS / Linux**: symlinks created with `ln -s`
- **Automatic fallback**: when a link cannot be created, skillshuttle falls back to copying
- **Conflict protection**: when a product directory already holds a real directory with the same name and different content (judged by relative paths and file sizes), `sync` skips it with a warning (`--force` to overwrite - the old copy is backed up to `<central>/.backups/<timestamp>/` first) — a skill you maintain by hand is never silently wiped
- **Zero dependencies**: Python standard library only

![Demo](docs/demo.gif)

## Supported Products (14)

> Count: 14 = the declarative list in `src/config/products.py`; `skillshuttle products` reproduces it.

| Product | Company | macOS Path | Windows Path | Linux Path | Sync Method |
|---------|---------|-----------|--------------|------------|-------------|
| AutoClaw2 | Zhipu | `~/.openclaw-autoclaw/skills/` | `%USERPROFILE%\.openclaw-autoclaw\skills\` | same as macOS | symlink/junction |
| Kimi Code CLI | Moonshot AI | `~/.config/agents/skills/` | `%USERPROFILE%\.config\agents\skills\` | same as macOS | symlink/junction |
| MiniMax Code | MiniMax | `~/.agents/skills/` | `%USERPROFILE%\.agents\skills\` | same as macOS | native |
| WorkBuddy | Tencent | `~/.workbuddy/skills/` | `%USERPROFILE%\.workbuddy\skills\` | — | symlink + settings.json |
| Trae | ByteDance | `~/.trae/skills/` | `%USERPROFILE%\.trae\skills\` | — | symlink/junction |
| Trae CN | ByteDance | `~/.trae-cn/skills/` (IDE and SOLO modes share it; SOLO Agent merged into the unified Agent) | `%USERPROFILE%\.trae-cn\skills\` | — | symlink/junction |
| DuMate | Baidu | App-managed | App-managed | App-managed (.zip pack works) | pack .zip upload |
| CodeBuddy | Tencent | `~/.codebuddy/skills/` | `%USERPROFILE%\.codebuddy\skills\` | same as macOS | symlink + settings.json |
| Comate / Wenxin Kuaima | Baidu | `~/.comate/skills/` | `%USERPROFILE%\.comate\skills\` | same as macOS | symlink/junction |
| Qoder CN | Alibaba | `~/.qoder-cn/skills/` (IDE and CLI forms share it) | `%USERPROFILE%\.qoder-cn\skills\` | — | symlink/junction |
| QwenWork / 千问办公 | Alibaba | `~/.qwenworkcn/skills/` | `%USERPROFILE%\.qwenworkcn\skills\` | — | symlink/junction |
| Qwen Code | Alibaba | `~/.qwen/skills/` | `%USERPROFILE%\.qwen\skills\` | same as macOS | symlink/junction |
| DoubaoWork / 豆包工作 | ByteDance | `~/.super_doubao/super-doubao-runtime/workspace/.user_skills/` | `%LOCALAPPDATA%\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.user_skills\` | — | symlink/junction |
| ZCode | ZCode | `~/.zcode/skills/` | `%USERPROFILE%\.zcode\skills\` | same as macOS | symlink/junction |

CLI-based products use the same dotdir convention on Linux; desktop / IDE products without a Linux build are skipped automatically (`skillshuttle products` shows N/A). The per-product audit of paths, sync methods, settings switches, frontmatter requirements and command support lives in [docs/product-matrix.md](docs/product-matrix.md).

## Install

**Name map** (package ≠ repo ≠ command, and PyPI has look-alikes):

| Concept | Value | Note |
|------|-----|------|
| GitHub repo | `yxdwind/skillshuttle` | source code |
| PyPI package | `skillshuttle` (since v1.0.0; `cn-skill-sync` up to v0.31.0) | `pip install skillshuttle` |
| Python package | `agent_skill_manager` | mapped to `src/`, used for `import` |
| CLI command | `skillshuttle` (alias `askill`; both entry points are installed) | available after install; **the `askill` package on PyPI is unrelated** |
| Look-alike on PyPI | `agent-skill-manager` (`sm`) | a different, international project, no longer maintained — do not confuse |

```bash
# Install from PyPI (recommended)
pip install skillshuttle

# Development install
cd skillshuttle
pip install -e .

# If pip hits TLS certificate issues
python -m pip install -e . --no-build-isolation
```

### Other install methods

```bash
# pipx: the standard isolated install for Python CLIs (on PATH afterwards)
pipx install skillshuttle

# uv: install as a uv-managed isolated tool (upgrade via uv tool upgrade skillshuttle)
uv tool install skillshuttle

# Try without installing: uvx runs the command straight from PyPI
# (the Python ecosystem's equivalent of npx)
uvx skillshuttle version

# Machines without pip: every GitHub Release ships a single-file zipapp
# (pure stdlib; run it with any Python >= 3.10, nothing to install)
python skillshuttle-<version>.pyz status

# Machines without Python at all: each GitHub Release also ships native
# single-file binaries (~7MB, runtime embedded - just run, nothing to install)
skillshuttle-<version>-windows.exe status      # Windows (macOS/Linux same name, no suffix)
```

> **npx and the agent catalogue page**: skillshuttle itself is a Python CLI — the npm
> ecosystem cannot install it; the Python equivalent of npx is `uvx` above. The
> agent-facing catalogue page is live: `npx skills add https://github.com/yxdwind/skillshuttle --skill skillshuttle`
> installs this tool's self-description SKILL.md into the agent directories it detects
> (the agent then learns about this tool and can walk the user through the pip/pipx/uv
> install above); the CLI itself still needs pip/pipx/uv. skills.sh's security audit
> scans the whole repository — including the malicious-sample fixtures under `tests/`
> used as detection regressions — hence its Fail rating; the breakdown is on its
> security page.

After installing, the `skillshuttle` command is on your PATH. To let an agent manage skills on its own, install [`askill-ops`](https://github.com/yxdwind/skills) from the official skills repo: `skillshuttle install yxdwind/skills@askill-ops` (the `SKILL.md` at this repo's root is only the tool's self-description, not a capability skill).

## Command Reference

24 commands; `skillshuttle <command> --help` lists every flag.

| Command | What it does | Details |
|------|------|------|
| `status` | Installation status per product (audit score column; real dirs that differ from central are surfaced up front as conflicts); `--refresh` forces a fresh audit scan | — |
| `list` | Skills in the central repo (with audit scores) | [Security audit](#security-audit) |
| `sync [skill]` | Sync skills to every product; `--only` picks products, `--force` overwrites conflicts (backed up first), `--gc` removes dead links, and every run ends with a summary | [How it works](#how-it-works) |
| `watch` | Keep watching the central repo and sync every change; `--auto-adopt` pulls product-side skills into the central repo | [Core workflows](#watch--save-and-its-synced) |
| `web` | Local web dashboard (dark theme: status matrix, conflicts, audit scores, SSE live refresh, 127.0.0.1 only); sync/adopt/remove via the one-time token URL printed at startup (double confirmation + write log), `--read-only` disables writes | — |
| `install <source>` | Install a skill (local path / GitHub URL / skills.sh shorthand / zip); runs the spec and security checks by default, `--sync` syncs afterwards | [Security audit](#security-audit) |
| `search <term>` | Search the skills.sh registry; `--install N` installs the Nth result | [skills.sh ecosystem](#skillssh-ecosystem) |
| `get <source>` | Try before installing: print SKILL.md to stdout, `--dir` borrows the folder to a temp path, `--list` shows what a repo offers | — |
| `adopt <product\|all>` | Pull skills from a product directory into the central repo and distribute them to the rest; `--undo` reverts | [skills.sh ecosystem](#skillssh-ecosystem) |
| `pack <skill>` | Package a skill as .zip for DuMate | — |
| `update [skill]` | Check and apply updates for GitHub-origin skills; `--check` only looks | [Core workflows](#update--upgrade-skills-upgrade--upgrade-the-tool) |
| `rollback <skill>` | Restore the pre-update snapshot; `--list` shows what is available | — |
| `drift [product]` | Report product-dir skills that diverge from the central repo (new / differs) | — |
| `doctor` | Environment and repo health check (git / proxy / dead links / named drift skills / settings locks); `--fix --apply` runs only the automatic repairs | — |
| `audit [skill]` | Static security audit; `--residency` ranks description context cost, `--overlap` ranks description overlap, `--refresh` ignores the result cache and rescans | [Security audit](#security-audit) |
| `verify [skill]` | Check skills against the agentskills.io spec plus per-product frontmatter requirements; `--format github` for CI | [skills.sh ecosystem](#skillssh-ecosystem) |
| `new <skill>` | Scaffold a new skill; `--target` pre-fills frontmatter for a product | [Extend it](#extend-it) |
| `publish <skill>` | Gate-check a skill and publish it to a git repo; `--push` actually pushes | [skills.sh ecosystem](#skillssh-ecosystem) |
| `remove <skill>` | Remove the product links and the central copy (real directories on the product side are kept); `--dry-run` prints the plan | — |
| `bundle` | Export `askill-manifest.json`; `install --manifest` aligns a machine to it | [Team and multi-machine](#team-and-multi-machine) |
| `products` | List supported products; `--json --paths` exports the portable path declaration | — |
| `upgrade` | Upgrade the skillshuttle CLI itself; `--check` only compares | [Core workflows](#update--upgrade-skills-upgrade--upgrade-the-tool) |
| `uninstall` | Remove skillshuttle's links from every product (your skills and the central repo are kept) | [Core workflows](#uninstall--remove-skillshuttles-footprint) |
| `version` | Show the version | — |

**Exit codes**: `0` success (including dry runs and empty results) · `1` the operation failed · `2` usage error — scripts can branch on the exit code and use `--json` for machine-readable output.

## Core Workflows

### watch — save and it's synced

```bash
skillshuttle watch              # keep running: watch the central repo, sync every save to all products
skillshuttle watch --interval 5 # custom fallback polling interval (seconds)
skillshuttle watch --auto-adopt # skills installed on the product side are adopted into the central repo
```

`watch` hooks the operating system's native file events (inotify on Linux, kqueue on macOS, ReadDirectoryChangesW on Windows — all standard library), syncs about 0.25 s after a save (0.15 s debounce + snapshot diff); it reconciles every 30 s to restore links lost on the product side, and re-runs the security audit after every sync. When native events are unavailable it falls back to polling and never stops watching. Details: [docs/watch.md](docs/watch.md).

### status / drift — conflicts at a glance, backed-up overwrites

```bash
skillshuttle status               # real dirs that differ from central, surfaced up front
skillshuttle drift                # per-product divergence (new / differs)
skillshuttle sync <skill> --force # overwrite the conflicting copy with central (old copy backed up)
```

A real directory with the same name but different content (judged by relative paths and file sizes) is reported by `status` as a conflict — an attention block at the very top, and `--json` rows carry the status and reason — while `doctor` names those skills. Without `--force`, `sync` skips them and counts them in the end-of-run Summary. Overwriting always goes through `--force`, and the old copy is backed up to `<central>/.backups/<timestamp>/` first, so nothing is lost.

### update — upgrade skills; upgrade — upgrade the tool

```bash
skillshuttle update --check     # which GitHub-origin skills have a new version
skillshuttle update             # apply every update (sync + re-audit afterwards)
skillshuttle upgrade --check    # compare against PyPI: is there a newer skillshuttle
skillshuttle upgrade            # upgrade the CLI itself
```

`update` upgrades **skills** (origins are recorded in `~/.agents/skills/.askill-sources.json`); `upgrade` upgrades **skillshuttle itself**: a pip install upgrades in place (open a new terminal to pick it up), an editable install refuses and points to `git pull`, a uv tool install points to `uv tool upgrade skillshuttle`.

### uninstall — remove skillshuttle's footprint

```bash
skillshuttle uninstall --dry-run   # print the plan only
skillshuttle uninstall             # print the plan → confirm → run
```

Two hard rules: **links only, never data** — real directories in product folders and links pointing elsewhere are kept and listed; **the central repo is never touched**. The command ends with the instruction that removes the CLI itself (on Windows the running `skillshuttle.exe` is locked, so pip uninstalling itself often fails — the tool hands you that step instead). Full procedure: [docs/uninstall.md](docs/uninstall.md); restoring later is one command — re-run `skillshuttle sync` and every link and switch comes back.

### web — a local dashboard

```bash
skillshuttle web              # serve the dashboard: opens the browser, the terminal prints the one-time token URL
skillshuttle web --read-only  # view-only: sync/adopt/remove disabled
skillshuttle web --port 8765  # fixed port (default: a random free port)
```

One dark page for the whole estate: the skill × product status matrix, conflicts on top, per-skill audit scores, live via SSE. Loopback-only (127.0.0.1). Writes (sync / adopt / remove) go through the one-time token URL printed at startup and run only after double confirmation; every write is logged to `%LOCALAPPDATA%\skillshuttle\gui-actions.log`. Ctrl+C to stop; the token is regenerated on every launch.

![Web dashboard](docs/demo-web.gif)

## Security Audit

`skillshuttle audit` is a **zero-dependency static analysis** of a skill: it starts from 100 and deducts by severity (critical / high capped at 40 per category, benign low capped at 10 per category):

| Dimension | Severity | Examples |
|---------|---------|------|
| Prompt injection | critical | instruction-override phrasing (full patterns live in the test suite), guardrail-bypass instructions |
| Dangerous code | critical/high | `curl \| sh`, `rm -rf /`, `exec()`, `shell=True` |
| Secrets | high/medium | reading `~/.ssh`, hard-coded API keys, webhook exfiltration |
| Binaries | high | .exe/.dll and other executables smuggled into a skill |
| File integrity | high/medium | missing SKILL.md, oversized files, symlinks |

**Grades**: A ≥ 90 (safe) · B ≥ 80 (safe) · C ≥ 70 (caution) · D ≥ 60 (risky) · F < 60 (dangerous). `list` and `status` show every skill's grade.

Every `install` runs the spec check, the security audit and the per-product frontmatter check by default: a clean result prints one `[check]` summary line, risky / dangerous results are highlighted; `--audit` prints the full report, `--no-audit` skips the checks. Findings inside development / test paths (`test/`, `scripts/`, `docs/`, …) are down-weighted and labelled; the environment variable `ASKILL_AUDIT_DEV_MODE` switches this (`downweight` by default / `skip` / `off`).

```bash
skillshuttle install --sync --audit https://github.com/user/repo/tree/main/my-skill   # sync + full audit report
skillshuttle audit --format github --fail-on D,F                                      # CI gate: fail on D/F
skillshuttle verify --format github                                                   # spec check as GitHub Actions annotations
```

`--format github` emits GitHub Actions annotations you can wire into CI; a ready-to-copy workflow lives at [docs/examples/skill-gate.yml](docs/examples/skill-gate.yml).

## Team & Ecosystem

### skills.sh ecosystem

[skills.sh](https://skills.sh) (Vercel Labs) is the de-facto registry of the open Agent Skills ecosystem ([agentskills.io](https://agentskills.io) spec). skillshuttle connects in three directions, all with zero dependencies:

- **Consume**: `skillshuttle search pdf` to search, `skillshuttle install anthropics/skills@pdf` for shorthand installs, or paste a skills.sh page URL.
- **Publish**: the central repo `~/.agents/skills/` already follows the spec layout, so pushing it to GitHub gets it indexed by skills.sh. `skillshuttle verify` checks every item of the agentskills.io spec (name / description / length / directory match) plus per-product frontmatter requirements; errors block indexing, warnings are advisory. `skillshuttle new` scaffolds a skill with frontmatter pre-filled for the target product, and `skillshuttle publish` gate-checks and publishes it. Real-world reference: the official skills repo [yxdwind/skills](https://github.com/yxdwind/skills).
- **Bridge**: install skills into product directories with `npx skills add -g <repo>`, then `skillshuttle adopt all` pulls them into the central repo and distributes them to the remaining products.

### Team and multi-machine

```bash
skillshuttle bundle                                  # export askill-manifest.json (commit it to your repo)
skillshuttle bundle --external-only                  # remote-origin skills only
skillshuttle install --manifest askill-manifest.json # a teammate aligns in one command
```

No server: the manifest is plain JSON and travels through the code repo you already have.

### Shell completion

Bash / zsh / fish completion scripts ship with the project. From a source checkout use `completion/` at the repo root (`source completion/skillshuttle.bash`; for zsh put `completion/_skillshuttle` on your `$fpath`; for fish copy it to `~/.config/fish/completions/`). From PyPI the scripts ship inside the wheel; locate the directory with:

```bash
python -c 'import agent_skill_manager,os;print(os.path.join(os.path.dirname(agent_skill_manager.__file__),"completion"))'
```

Candidates come live from `skillshuttle list --quiet` / `skillshuttle products --json`, so a freshly installed skill shows up in Tab right away.

## How It Compares

PyPI also hosts a different CLI called `agent-skill-manager` (command `sm`) aimed at international agents such as Claude Code / Cursor / Windsurf. This project differs in both product coverage and sync model:

| Dimension | skillshuttle |
|------|------------------------|
| Product coverage | 14 domestic Chinese agents (count: `skillshuttle products`): Tencent CodeBuddy / WorkBuddy, Baidu Comate / DuMate, Alibaba QwenWork / Qoder CN, ByteDance DoubaoWork / the Trae family, MiniMax, Kimi, Zhipu AutoClaw2, ZCode |
| Sync model | the central repo `~/.agents/skills/` is the single source of truth and every product directory points at it through a junction / symlink — one copy on disk, change it once and every product sees it |
| Live sync | `skillshuttle watch` hooks the OS's native file events and reconciles on a timer to restore links lost on the product side |
| Network | offline first: install, sync and audit all run locally; only installing a new skill from GitHub touches the network |
| Security | a static audit runs on every install (prompt injection / dangerous code / secrets / binaries); scaffolds pre-fill frontmatter per product |
| Cross-platform | Windows junctions (no administrator rights) / macOS / Linux symlinks, same semantics everywhere |
| Team / multi-machine | `skillshuttle bundle` exports a committable manifest and `install --manifest` aligns a machine — no server |

In one sentence: those tools are built to **discover, download and deploy** skills from GitHub; skillshuttle is built to **maintain one local central repo and keep 14 Chinese products in sync with it** — installing from GitHub is just one of its entrances. Full competitive research: [docs/competitive-research-2026-11.md](docs/competitive-research-2026-11.md).

## Extend It

### Add a new product

Edit `src/config/products.py` and append to the `PRODUCTS` list:

```python
{
    "name": "New Product",
    "short": "new-product",
    "macos_path": HOME / ".newproduct" / "skills",
    "windows_path": HOME / ".newproduct" / "skills",
    "linux_path": HOME / ".newproduct" / "skills",  # omit (or None) when there is no Linux build
    "sync_method": "symlink",  # symlink | native | pack
    "note": "what makes this product special",
    "extra_dirs_macos": [],
    "extra_dirs_windows": [],
    "extra_dirs_linux": [],
    # Optional declarations, filled in per product:
    # "settings_file": HOME / ".newproduct" / "settings.json",
    # "settings_mode": "skills-switch",           # settings.json holds {"skills": {name: bool}}
    # "required_frontmatter": ["name", "version"],  # extra SKILL.md fields the product needs
}
```

Once declared, sync / status / watch behaviour, frontmatter validation and the consistency assertions in `tests/test_matrix.py` cover the new product automatically. The full adaptation checklist lives in [docs/onboarding-new-product.md](docs/onboarding-new-product.md); you can also open a [new product request](https://github.com/yxdwind/skillshuttle/issues/new?template=new-product-support.md).

### Run tests

```bash
pip install pytest
pytest tests/ -v
```

Core invariants are guarded by fixed-seed property tests ([`tests/test_properties.py`](tests/test_properties.py), zero-dependency and reproducible); the full list plus documented counterexamples lives in [docs/invariants.md](docs/invariants.md).

### Project structure

```
skillshuttle/
├── pyproject.toml · setup.py     # PEP 621 config + setuptools compatibility entry
├── src/                          # package root (mapped to the agent_skill_manager package)
│   ├── config/products.py        # 14 product definitions (paths / sync method / settings / frontmatter needs, all declarative)
│   ├── controllers/cli.py        # CLI commands (24 commands)
│   ├── models/ · services/ · utils/   # data models / business logic / filesystem and event watching
├── completion/                   # bash / zsh / fish completion scripts
└── tests/                        # 621 tests (43 files)
```

## Contributing

Please read [CONTRIBUTING.md](CONTRIBUTING.md) — the project uses Conventional Commits (enforced by commitizen); before committing run `ruff check src tests` + `mypy src` + `pytest tests -q`, and CI must be as green locally as it is on GitHub.

## Related Projects

- [yxdwind/skills](https://github.com/yxdwind/skills) — the official skills repo (skill-doctor / sync-troubleshoot; `skillshuttle install yxdwind/skills@<skill>` installs them; also the live example of skillshuttle publish)
- [manage-my-skills](https://github.com/hchcx/manage-my-skills) — a cross-platform skills manager for 20+ international products
- [awesome-agent-skills](https://github.com/libukai/awesome-agent-skills) — the ultimate guide to Agent Skills
- [skills CLI](https://www.npmjs.com/package/skills) — the agent skills package manager on npm
- [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) — Anthropic's official skill authoring reference

## Contributors

Thanks to everyone who has contributed to this project:

- [**@GLM**](https://github.com/zai-org) — AI co-developer (Zhipu GLM)

## Security & Privacy

- [Security policy (SECURITY.md)](SECURITY.md) — how to report a vulnerability, security guidelines
- [Privacy policy (PRIVACY.md)](PRIVACY.md) — data stays on your machine

## Known Limitations

- **`sync` and a locked `settings.json`**: on Windows, when the target product's IDE is running and holds its `settings.json` open (`WinError 5 / Access Denied`), `sync` still creates the skill link but cannot enable the skill inside that product. `sync` prints a prominent aggregated warning listing the "linked but not enabled" products and what to do — **close or restart that IDE and re-run `skillshuttle sync`** to make the skill take effect.
- **`watch` in restricted / container environments**: `watch` prefers native filesystem events and falls back to polling. In some sandboxes / containers events are never delivered, so it looks unresponsive even though the polling fallback is still watching; it works normally in a native terminal.
- **`drift` scans home-directory product folders**: in permission-restricted environments (some sandboxes) the scan may be interrupted by security policy; run it in a regular terminal with the usual permissions.
- **`publish` gate**: by default it checks **every** product that declares extra frontmatter requirements; when you only publish to some products, narrow it with `skillshuttle publish <skill> --repo owner/name --target <short> [--target ...]` so unrelated products' requirements do not block you.
- **Audit false positives**: `audit` down-weights findings in development / test paths (`test/`, `bin/`, …) but remains a static heuristic and can produce false positives; review high-severity findings against the source.
- **Audit results are content-cached**: conclusions are recomputed only when files change (keyed by relative path + size + mtime) and invalidated by pattern-set / audit-mode fingerprints; the cache serves reports and scores only and **never participates in conflict detection, sync or drift**. A same-size, same-mtime in-place rewrite can in theory show one extra round of stale conclusions (normal editors always bump mtime); `--refresh` or `ASKILL_AUDIT_CACHE=off` forces a rescan, and a corrupt cache file rebuilds itself.
- **`.backups` grows unbounded**: `--force` backups land in `<central>/.backups/<timestamp>/` and are never auto-cleaned; delete them manually once you are sure you will not roll back.
- **Conflict detection is structural**: same-name directories are compared by relative paths and file sizes, not per-file bytes — a copy that differs only in content while keeping identical paths and sizes reads as equivalent (no conflict is reported, and `--force` overwriting it produces no backup). Counterexamples and impact live in [docs/invariants.md](docs/invariants.md) (I6-R / I7a-R).

## License

[MIT](LICENSE)
