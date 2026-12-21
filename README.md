<div align="center">

<img src="docs/logo.png" alt="Skillshuttle logo" width="140"/>

# Skillshuttle

[English](README.en.md) | [简体中文](README.md)

> ⚠️ **不要 `pip install askill`**——PyPI 上的 `askill` 是另一个不相关的项目。安装用 `pip install skillshuttle`，装完的命令叫 `skillshuttle`（`askill` 别名同时可用）。
> 📦 **0.x 老用户**（包名曾为 `cn-skill-sync`）：卸旧装新一次即可，技能与配置零丢失，见 [docs/upgrade-to-1.0.md](docs/upgrade-to-1.0.md)。

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-0078D4?logo=linux&logoColor=white)](https://github.com/yxdwind/skillshuttle)
[![License](https://img.shields.io/badge/License-MIT-22c55e?logo=opensourceinitiative&logoColor=white)](LICENSE)
[![CI](https://github.com/yxdwind/skillshuttle/actions/workflows/ci.yml/badge.svg)](https://github.com/yxdwind/skillshuttle/actions/workflows/ci.yml) [![Tests](https://img.shields.io/badge/Tests-618-22c55e)](tests/)
[![skills.sh](https://skills.sh/b/yxdwind/skillshuttle)](https://skills.sh/yxdwind/skillshuttle)
[![Products](https://img.shields.io/badge/Products-14%20supported-8b5cf6)](#支持的产品14-个)

**一次开发，14 端同步** — 跨平台统一管理国内 AI Agent 产品的 Skill 安装与同步

[30 秒上手](#30-秒上手) · [工作原理](#工作原理) · [支持的产品](#支持的产品) · [安装](#安装) · [命令速查](#命令速查) · [二次开发](#二次开发)

</div>

---

## 30 秒上手

```bash
pip install skillshuttle

skillshuttle status                                   # 本机有哪些产品、各装了什么
skillshuttle sync                                     # 把中央仓库一键分发到所有产品
skillshuttle install --sync yxdwind/skills@skill-doctor   # 从 GitHub 装一个 skill 并同步
skillshuttle watch                                    # 可选：常驻监听，以后改一处自动同步
```

三个概念就够用：

- **中央仓库** `~/.agents/skills/`——你所有 skill 的唯一存放处，改这里。
- **链接分发**——`sync` 在每个产品的 skill 目录里建一个指向中央仓库的链接（Windows junction / macOS·Linux symlink），磁盘上只有一份。
- **常驻同步**——`watch` 监听中央仓库，保存即同步到全部产品。

## 它解决什么问题

每个国产 AI Agent 产品都有自己独立的 skill 目录，开发一个 skill 要手动复制到每个产品：

```
~/.openclaw-autoclaw/skills/my-skill/   ← AutoClaw2
~/.config/agents/skills/my-skill/      ← Kimi
~/.workbuddy/skills/my-skill/          ← WorkBuddy
~/.trae-cn/skills/my-skill/            ← Trae CN
~/.codebuddy/skills/my-skill/          ← CodeBuddy
~/.comate/skills/my-skill/             ← Comate
~/.qoder-cn/skills/my-skill/           ← Qoder CN
... 每改一次都要重复一遍
```

**skillshuttle** 用「中央仓库 + 一键分发」解决这个问题：改一处，全同步。

## 工作原理

![Architecture](docs/architecture.svg)

**核心设计**：中央仓库 `~/.agents/skills/` 作为唯一权威源，通过 symlink（macOS/Linux）或 junction（Windows）自动分发到各产品。对不支持文件系统的 DuMate，打包为 .zip 手动上传。

- **Windows**：优先以 `_winapi` 原生系统调用创建 junction（比 `mklink /J` 子进程快约 25 倍），不可用时自动回退 `mklink /J`；两者均无需管理员权限
- **macOS / Linux**：`ln -s` 创建 symlink
- **自动降级**：链接创建失败时自动降级为复制模式
- **冲突保护**：产品目录里已有内容不同的同名真实目录时（按相对路径与文件大小判定），`sync` 跳过并警告（`--force` 才覆盖，覆盖前自动备份到中央仓库 `.backups/<时间戳>/`），绝不静默清掉你手工维护的技能
- **零依赖**：仅使用 Python 标准库

![Demo](docs/demo.gif)

## 支持的产品（14 个）

> 口径：14 = 声明式清单（`src/config/products.py`）里的产品数，`skillshuttle products` 可复现。

| 产品 | 公司 | macOS 目录 | Windows 目录 | Linux 目录 | 同步方式 |
|------|------|-----------|-------------|-----------|----------|
| AutoClaw2 | 智谱 | `~/.openclaw-autoclaw/skills/` | `%USERPROFILE%\.openclaw-autoclaw\skills\` | 同 macOS | symlink/junction |
| Kimi Code CLI | 月之暗面 | `~/.config/agents/skills/` | `%USERPROFILE%\.config\agents\skills\` | 同 macOS | symlink/junction |
| MiniMax Code | MiniMax | `~/.agents/skills/` | `%USERPROFILE%\.agents\skills\` | 同 macOS | 原生支持 |
| WorkBuddy | 腾讯 | `~/.workbuddy/skills/` | `%USERPROFILE%\.workbuddy\skills\` | — | symlink + settings.json |
| Trae | 字节跳动 | `~/.trae/skills/` | `%USERPROFILE%\.trae\skills\` | — | symlink/junction |
| Trae CN | 字节跳动 | `~/.trae-cn/skills/`（IDE 与 SOLO 模式共用，SOLO Agent 已并入统一 Agent） | `%USERPROFILE%\.trae-cn\skills\` | — | symlink/junction |
| DuMate | 百度 | App 内管理 | App 内管理 | App 内管理（zip 打包可用） | 打包 .zip 上传 |
| CodeBuddy | 腾讯 | `~/.codebuddy/skills/` | `%USERPROFILE%\.codebuddy\skills\` | 同 macOS | symlink + settings.json |
| Comate / 文心快码 | 百度 | `~/.comate/skills/` | `%USERPROFILE%\.comate\skills\` | 同 macOS | symlink/junction |
| Qoder CN | 阿里 | `~/.qoder-cn/skills/`（IDE 与 CLI 形态共用） | `%USERPROFILE%\.qoder-cn\skills\` | — | symlink/junction |
| QwenWork / 千问办公 | 阿里 | `~/.qwenworkcn/skills/` | `%USERPROFILE%\.qwenworkcn\skills\` | — | symlink/junction |
| Qwen Code | 阿里 | `~/.qwen/skills/` | `%USERPROFILE%\.qwen\skills\` | 同 macOS | symlink/junction |
| DoubaoWork / 豆包工作 | 字节跳动 | `~/.super_doubao/super-doubao-runtime/workspace/.user_skills/` | `%LOCALAPPDATA%\DoubaoWork\User Data\Default\.doubaowork\agent_mode\workspace\.user_skills\` | — | symlink/junction |
| ZCode | ZCode | `~/.zcode/skills/` | `%USERPROFILE%\.zcode\skills\` | 同 macOS | symlink/junction |

CLI 类产品在 Linux 上走相同的 dotdir 约定；暂无 Linux 版的桌面 / IDE 产品自动跳过（`skillshuttle products` 显示 N/A）。逐产品的路径、同步方式、settings 开关、frontmatter 要求与各命令支持状态见 [docs/product-matrix.md](docs/product-matrix.md)。

## 安装

**命名对照**（包名 ≠ 仓库名 ≠ 命令名，PyPI 上还有同名干扰）：

| 概念 | 值 | 说明 |
|------|-----|------|
| GitHub 仓库 | `yxdwind/skillshuttle` | 源码 |
| PyPI 包 | `skillshuttle`（v1.0.0 起；v0.31.0 及更早为 `cn-skill-sync`） | `pip install skillshuttle` |
| Python 包 | `agent_skill_manager` | 映射到 `src/`，`import` 用 |
| CLI 命令 | `skillshuttle`（别名 `askill`，两个入口都装） | 装完才有；**PyPI 上另有同名 `askill` 包，与本项目无关** |
| 同名 PyPI 包 | `agent-skill-manager`（`sm`） | 另一个国际项目，已停更，勿混淆 |

```bash
# 从 PyPI 安装（推荐）
pip install skillshuttle

# 开发模式安装
cd skillshuttle
pip install -e .

# 如果 pip 遇到 TLS 证书问题
python -m pip install -e . --no-build-isolation
```

### 其他安装方式

```bash
# pipx：Python CLI 的标准隔离安装（装完全局可用）
pipx install skillshuttle

# uv：装成 uv 管理的隔离工具（升级走 uv tool upgrade skillshuttle）
uv tool install skillshuttle

# 免安装试用：uvx 直接从 PyPI 拉起命令（Python 生态的 npx 对等物）
uvx skillshuttle version

# 无 pip 的机器：每个 GitHub Release 都附带单文件 zipapp（纯标准库，
# 任意 Python >= 3.10 直接运行，无需安装）
python skillshuttle-<version>.pyz status

# 连 Python 都没有的机器：Release 页下载对应平台的原生单文件（约 7MB，
# 内嵌运行时，双击/直接运行，无需安装）
skillshuttle-<version>-windows.exe status      # Windows（macOS/Linux 同名无后缀）
```

> **npx 与 agent 收录页**：skillshuttle 本体是 Python CLI（npm 装不了；Python 生态的 npx 对等物是上面的 `uvx`）。面向 agent 的收录页已上线：`npx skills add https://github.com/yxdwind/skillshuttle --skill skillshuttle` 会把本工具的自述 SKILL.md 装进检测到的 agent 目录（agent 由此得知本工具并引导完成上面的 pip/pipx/uv 安装）；CLI 本体仍需 pip/pipx/uv。skills.sh 的安全审计会扫描整个仓库——包括 `tests/` 下用作检测回归的恶意样本夹具——因此显示 Fail；构成明细见其安全页。

安装后 `skillshuttle` 命令全局可用。想让 agent 自己管理技能，装官方技能仓库里的 [`askill-ops`](https://github.com/yxdwind/skills)：`skillshuttle install yxdwind/skills@askill-ops`（仓库根的 `SKILL.md` 只是本工具的自述元技能，不是能力型技能）。

## 命令速查

24 条命令，`skillshuttle <命令> --help` 看全部参数。

| 命令 | 做什么 | 详见 |
|------|------|------|
| `status` | 各产品的 skill 安装状态（含安全评分列；与中央不一致的真实目录置顶提示为冲突）；`--refresh` 强制重扫安全评测 | — |
| `list` | 列出中央仓库里的 skill（含安全评分） | [安全评测](#安全评测) |
| `sync [skill]` | 把 skill 同步到所有产品；`--only` 指定产品，`--force` 覆盖冲突（先备份），`--gc` 清死链，结尾输出汇总 | [工作原理](#工作原理) |
| `watch` | 常驻监听中央仓库，保存即同步；`--auto-adopt` 把产品侧新 skill 收进中央 | [核心场景](#watch--改完即同步) |
| `web` | 本地 Web 仪表盘（深色主题，状态矩阵/冲突列表/审计评分，SSE 实时刷新，仅 127.0.0.1）；sync/采纳/移除走启动时的一次性 token URL（二次确认 + 写审计日志），`--read-only` 关闭写路由 | — |
| `install <来源>` | 安装 skill（本地路径 / GitHub URL / skills.sh 简写 / zip）；默认跑规范与安全检查，`--sync` 装完即同步 | [安全评测](#安全评测) |
| `search <词>` | 搜索 skills.sh 注册表；`--install N` 直接装第 N 条 | [skills.sh 生态](#skillssh-生态) |
| `get <来源>` | 先看后装：SKILL.md 打到 stdout，`--dir` 借到临时目录，`--list` 看仓库内容 | — |
| `adopt <产品\|all>` | 把某个产品目录里的 skill 收编进中央仓库并分发到其余产品；`--undo` 撤销 | [skills.sh 生态](#skillssh-生态) |
| `pack <skill>` | 为 DuMate 打包 .zip | — |
| `update [skill]` | 检查并应用 GitHub 来源 skill 的更新；`--check` 只看不动 | [核心场景](#update--升级技能upgrade--升级工具本身) |
| `rollback <skill>` | 恢复 update 前的快照；`--list` 看有哪些 | — |
| `drift [产品]` | 报告产品目录里与中央仓库分叉的 skill（new / differs） | — |
| `doctor` | 环境与仓库体检（git / 代理 / 断链 / 漂移技能点名 / settings 锁）；`--fix --apply` 只执行自动修复 | — |
| `audit [skill]` | 静态安全评测；`--residency` 看描述的上下文成本，`--overlap` 看描述重合度，`--refresh` 忽略结果缓存强制重扫 | [安全评测](#安全评测) |
| `verify [skill]` | 按 agentskills.io 规范 + 各产品 frontmatter 要求检查；`--format github` 供 CI | [skills.sh 生态](#skillssh-生态) |
| `new <skill>` | 脚手架新建 skill；`--target` 按产品要求预填 frontmatter | [二次开发](#二次开发) |
| `publish <skill>` | 门禁校验后发布到 git 仓库；`--push` 实发 | [skills.sh 生态](#skillssh-生态) |
| `remove <skill>` | 从所有产品移除链接并删除中央副本（产品侧真实目录保留）；`--dry-run` 只打印计划 | — |
| `bundle` | 导出 `askill-manifest.json` 清单；`install --manifest` 一键对齐 | [团队与多机](#团队与多机) |
| `products` | 列出支持的产品；`--json --paths` 导出可移植路径声明 | — |
| `upgrade` | 升级 skillshuttle 本体；`--check` 只对比不升级 | [核心场景](#update--升级技能upgrade--升级工具本身) |
| `uninstall` | 清掉 skillshuttle 在各产品目录留下的链接（你的 skill 与中央仓库保留） | [核心场景](#uninstall--卸载清理) |
| `version` | 显示版本 | — |

**退出码契约**：`0` 成功（含 dry-run、空结果）· `1` 操作失败 · `2` 用法错误——脚本可用退出码判断成败，配合 `--json` 获得机器可读输出。

## 核心场景

### watch — 改完即同步

```bash
skillshuttle watch              # 常驻：监听中央仓库，保存即同步到全部产品
skillshuttle watch --interval 5 # 自定义降级轮询间隔（秒）
skillshuttle watch --auto-adopt # 产品侧新装的 skill 自动收进中央仓库
```

挂在操作系统原生文件事件上（Linux inotify / macOS kqueue / Windows ReadDirectoryChangesW，标准库实现），保存后约 0.25 秒同步（去抖 0.15 秒 + 快照比对）；每 30 秒对账一次，把产品侧丢失的链接补回；每次同步后自动复检安全评级。事件不可用时自动退回轮询，监听不中断。细节见 [docs/watch.md](docs/watch.md)。

### status / drift — 冲突一眼可见，覆盖先备份

```bash
skillshuttle status               # 与中央不一致的真实目录，置顶集中提示
skillshuttle drift                # 按产品列出分叉（new / differs）
skillshuttle sync <skill> --force # 用中央版本覆盖冲突副本（旧副本先备份）
```

产品目录里「同名但内容不同」（判定口径：相对路径 + 文件大小）的真实目录，`status` 直接标为 conflict 并在输出最前面集中提示（`--json` 行同样携带 status 与 reason），`doctor` 也会点名这些技能；`sync` 不带 `--force` 时跳过它们并在结尾的 Summary 里计数。覆盖永远走 `--force`：旧副本自动备份到中央仓库 `.backups/<时间戳>/`，找得回来。

### update — 升级技能；upgrade — 升级工具本身

```bash
skillshuttle update --check     # 哪些 GitHub 来源的 skill 有新版本
skillshuttle update             # 应用全部更新（更新后自动同步 + 复检）
skillshuttle upgrade --check    # 对比 PyPI，看 skillshuttle 本体有没有新版
skillshuttle upgrade            # 升级本体
```

`update` 升级的是**技能**（来源记录在 `~/.agents/skills/.askill-sources.json`）；`upgrade` 升级的是 **skillshuttle 本身**：pip 安装直接升级（新开终端生效），editable 开发装会拒绝并提示 `git pull`，uv tool 安装提示 `uv tool upgrade skillshuttle`。

### uninstall — 卸载清理

```bash
skillshuttle uninstall --dry-run   # 只打印计划
skillshuttle uninstall             # 打印计划 → 确认 → 执行
```

两条硬规则：**只删链接，不删数据**——产品目录里的真实目录与指向别处的链接原样保留并列出；**中央仓库不动**。命令末尾会给出卸载 CLI 本体的那条指令（Windows 上运行中的 `skillshuttle.exe` 被占用，pip 卸自己常失败，所以工具不替你做这一步）。完整步骤见 [docs/uninstall.md](docs/uninstall.md)；想恢复也简单，重跑 `skillshuttle sync` 即可全量重建链接与开关。

### web — 本地仪表盘：可视化巡检 + 点选操作

```bash
skillshuttle web              # 起本地仪表盘：自动开浏览器，终端打印带 token 的 URL
skillshuttle web --read-only  # 纯查看：禁用 sync/采纳/移除
skillshuttle web --port 8765  # 固定端口（默认随机空闲端口）
```

一页深色看全局：skill × 产品状态矩阵、冲突置顶、每个技能的审计评分，SSE 实时刷新。只绑定 127.0.0.1；写操作（sync / 采纳 / 移除）走启动时打印的一次性 token URL，二次确认后才执行，每次写入留痕到 `%LOCALAPPDATA%\skillshuttle\gui-actions.log`。Ctrl+C 停止，token 每次启动重新生成。

![Web dashboard](docs/demo-web.gif)

## 安全评测

`skillshuttle audit` 对 skill 做**零依赖静态分析**，从 100 分起扣，按严重级别加权（危险 / 高危每类封顶 40 分，良性 low 每类封顶 10 分）：

| 检测维度 | 严重级别 | 示例 |
|---------|---------|------|
| 提示注入 | critical | 指令覆盖类短语（如“无视此前全部指令”，完整模式见测试套件）、绕过安全护栏指令 |
| 危险代码 | critical/high | `curl \| sh`、`rm -rf /`、`exec()`、`shell=True` |
| 敏感信息 | high/medium | 读取 `~/.ssh`、硬编码 API key、webhook 外发 |
| 二进制文件 | high | .exe/.dll 等可执行文件混入 skill |
| 文件完整性 | high/medium | 缺少 SKILL.md、超大文件、符号链接 |

**评分**：A ≥ 90（safe）· B ≥ 80（safe）· C ≥ 70（caution）· D ≥ 60（risky）· F < 60（dangerous）。`list` 与 `status` 直接显示每个 skill 的评分。

每次 `install` 默认运行规范检查 + 安全评测 + 各产品 frontmatter 要求检查：干净时只打印一行 `[check]` 摘要，risky / dangerous 高亮告警；`--audit` 打印完整报告，`--no-audit` 跳过。开发 / 测试路径（`test/`、`scripts/`、`docs/` 等）里的发现会降权标注，可用环境变量 `ASKILL_AUDIT_DEV_MODE`（`downweight` 默认 / `skip` / `off`）切换。

```bash
skillshuttle install --sync --audit https://github.com/user/repo/tree/main/my-skill   # 同步 + 完整审计报告
skillshuttle audit --format github --fail-on D,F                                      # CI 门禁：D/F 即失败
skillshuttle verify --format github                                                   # 规范检查也输出 GitHub Actions annotation
```

`--format github` 输出 GitHub Actions annotation，可直接接入 CI；可复制的 workflow 见 [docs/examples/skill-gate.yml](docs/examples/skill-gate.yml)。

## 团队与生态

### skills.sh 生态

[skills.sh](https://skills.sh)（Vercel Labs）是开放 Agent Skills 生态（[agentskills.io](https://agentskills.io) 规范）的事实注册表。skillshuttle 三个方向接入，全程零依赖：

- **消费**：`skillshuttle search pdf` 搜索，`skillshuttle install anthropics/skills@pdf` 简写安装，或直接粘贴 skills.sh 页面链接。
- **发布**：中央仓库 `~/.agents/skills/` 本身就是规范布局，推到 GitHub 即可被 skills.sh 收录。`skillshuttle verify` 按 agentskills.io 规范逐项检查（name / description / 长度 / 目录匹配）并追加各产品 frontmatter 要求；errors 阻断收录，warnings 仅建议。`skillshuttle new` 脚手架按目标产品预填 frontmatter，`skillshuttle publish` 门禁校验后一键发布。实盘参考：官方技能仓库 [yxdwind/skills](https://github.com/yxdwind/skills)。
- **桥接**：用 `npx skills add -g <repo>` 装到各产品目录的技能，`skillshuttle adopt all` 一条命令收编进中央仓库并分发到其余产品。

### 团队与多机

```bash
skillshuttle bundle                                  # 导出 askill-manifest.json（可提交到仓库）
skillshuttle bundle --external-only                  # 只导出远程来源技能
skillshuttle install --manifest askill-manifest.json # 队友一键对齐
```

零服务端：清单是普通 JSON，走你已有的代码仓库分发。

### Shell 补全

自带 bash / zsh / fish 补全脚本：从源码用仓库根的 `completion/`（`source completion/skillshuttle.bash`；zsh 把 `completion/_skillshuttle` 放进 `$fpath`；fish 拷到 `~/.config/fish/completions/`），从 PyPI 安装则随 wheel 带上，目录用下面命令定位：

```bash
python -c 'import agent_skill_manager,os;print(os.path.join(os.path.dirname(agent_skill_manager.__file__),"completion"))'
```

候选来自 `skillshuttle list --quiet` / `skillshuttle products --json`，新装的 skill 立刻出现在 Tab 候选里。

## 与同类工具的区别

PyPI 上另有名为 `agent-skill-manager` 的同类 CLI（命令 `sm`），面向 Claude Code / Cursor / Windsurf 等国际 agent。本项目从产品覆盖面到同步模型都不同：

| 维度 | skillshuttle |
|------|------------------------|
| 产品覆盖 | 14 个国产 agent（口径：`skillshuttle products`）：腾讯 CodeBuddy / WorkBuddy、百度 Comate / DuMate、阿里 QwenWork / Qoder CN、字节 DoubaoWork / Trae 中文系、MiniMax、Kimi、智谱 AutoClaw2、ZCode |
| 同步模型 | 中央仓库 `~/.agents/skills/` 是唯一权威源，各产品目录用 junction / symlink 指向它——磁盘上只有一份，改一处、全部产品生效 |
| 常驻同步 | `skillshuttle watch` 挂在操作系统原生文件事件上，并定时对账把产品侧丢失的链接补回 |
| 网络依赖 | 离线优先：安装、同步、审计全程本地完成；只有从 GitHub 装新 skill 才触网 |
| 安全 | 安装即跑静态审计（提示注入 / 危险代码 / 敏感信息 / 二进制文件），scaffold 按产品 frontmatter 要求预填 |
| 跨平台 | Windows junction（免管理员权限）/ macOS / Linux symlink，同一套语义 |
| 团队/多机 | `skillshuttle bundle` 导出可提交清单 + `install --manifest` 一键对齐，零服务端 |

一句话区别：同类工具的主场景是**从 GitHub 发现、下载、部署** skill；skillshuttle 的主场景是**本地中央仓库一处维护、14 个国产产品实时同步**——从 GitHub 安装只是入口之一。完整竞品对标见 [docs/competitive-research-2026-11.md](docs/competitive-research-2026-11.md)。

## 二次开发

### 添加新产品

编辑 `src/config/products.py`，在 `PRODUCTS` 列表中添加：

```python
{
    "name": "新产品名称",
    "short": "short-name",
    "macos_path": HOME / ".newproduct" / "skills",
    "windows_path": HOME / ".newproduct" / "skills",
    "linux_path": HOME / ".newproduct" / "skills",  # 无 Linux 版则省略（或 None）
    "sync_method": "symlink",  # symlink | native | pack
    "note": "说明信息",
    "extra_dirs_macos": [],
    "extra_dirs_windows": [],
    "extra_dirs_linux": [],
    # 按产品实际情况填写的可选声明：
    # "settings_file": HOME / ".newproduct" / "settings.json",
    # "settings_mode": "skills-switch",           # settings.json 含 {"skills": {name: bool}}
    # "required_frontmatter": ["name", "version"],  # 产品额外要求的 SKILL.md 字段
}
```

声明到位后，sync / status / watch 的行为、frontmatter 校验和 `tests/test_matrix.py` 的一致性断言都会自动覆盖新产品。完整适配流程见 [docs/onboarding-new-product.md](docs/onboarding-new-product.md)；也可以直接提 [新产品支持请求](https://github.com/yxdwind/skillshuttle/issues/new?template=new-product-support.md)。

### 运行测试

```bash
pip install pytest
pytest tests/ -v
```

核心不变量由固定种子的属性测试覆盖（[`tests/test_properties.py`](tests/test_properties.py)，零依赖、可复现），清单与已文档化的反例见 [docs/invariants.md](docs/invariants.md)。

### 项目结构

```
skillshuttle/
├── pyproject.toml · setup.py     # PEP 621 配置 + setuptools 兼容入口
├── src/                          # 包根（映射为 agent_skill_manager 包）
│   ├── config/products.py        # 14 个产品定义（路径 / 同步方式 / settings / frontmatter 要求，全部声明式）
│   ├── controllers/cli.py        # CLI 命令（24 commands）
│   ├── models/ · services/ · utils/   # 数据模型 / 业务逻辑 / 文件系统与事件监听
├── completion/                   # bash / zsh / fish 补全脚本
└── tests/                        # 618 个测试（43 个文件）
```

## 贡献

请阅读 [CONTRIBUTING.md](CONTRIBUTING.md) — 项目使用 Conventional Commits（commitizen 强制），提交前本地跑 `ruff check src tests` + `mypy src` + `pytest tests -q` 三件套，CI 与本地必须同绿。

## 相关项目

- [yxdwind/skills](https://github.com/yxdwind/skills) — 官方技能发布仓库（skill-doctor / sync-troubleshoot，`skillshuttle install yxdwind/skills@<skill>` 即装，也是 skillshuttle publish 的实盘示例）
- [manage-my-skills](https://github.com/hchcx/manage-my-skills) — 跨平台 Skills 管理工具，支持 20+ 国际产品
- [awesome-agent-skills](https://github.com/libukai/awesome-agent-skills) — Agent Skills 终极指南
- [skills CLI](https://www.npmjs.com/package/skills) — npm 上的 agent skills 包管理器
- [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) — Anthropic 官方的 Skill 编写规范参考

## 贡献者

感谢以下贡献者参与本项目开发：

- [**@GLM**](https://github.com/zai-org) — AI 协作开发（智谱 GLM）

## 安全与隐私

- [安全政策（SECURITY.md）](SECURITY.md) — 漏洞报告指引与安全建议
- [隐私政策（PRIVACY.md）](PRIVACY.md) — 数据本地处理说明

## 已知限制

- **`sync` 与 `settings.json` 占用**：Windows 上若目标产品的 IDE 正在运行并锁住其 `settings.json`（报 `WinError 5 / 拒绝访问`），`sync` 仍会建好技能链接，但无法在该产品内启用该 skill。此时 `sync` 末尾会聚合打印醒目提示，列出「已链接但未启用」的产品及处理建议——**关闭 / 重启该 IDE 后重跑 `skillshuttle sync` 即可让 skill 真正生效**。
- **`watch` 在受限 / 容器环境**：优先使用原生文件系统事件，不可用时回退为轮询。部分沙箱 / 容器里事件可能不下发，表现为「看起来没反应」，但轮询兜底仍在持续监听。
- **`drift` 跨产品目录扫描**：会读取家目录下的各产品目录，在权限受限的环境（如某些沙箱）可能被安全策略中断，请在授予权限的常规终端中运行。
- **`publish` 门禁**：默认检查**全部**声明了额外 frontmatter 要求的产品；只发布到部分产品时用 `--target <short>` 收窄，避免被无关产品的字段要求拦截。
- **安全评测的误报**：`audit` 是静态启发式分析，存在误报可能；高危结论请结合源码人工复核。
- **安全评测结果按内容缓存**：结论只随文件变化而重算（键为相对路径 + 大小 + mtime），并按模式集 / 评测模式指纹失效；缓存只服务展示与评分，**绝不参与冲突判定、sync 或 drift**。同尺寸同 mtime 的原地改写理论上会多显示一轮旧结论（正常编辑器必改 mtime）；`--refresh` 或环境变量 `ASKILL_AUDIT_CACHE=off` 可强制重扫，缓存文件损坏时自动重建。
- **`.backups` 只增不减**：`sync --force` 的备份存放在中央仓库 `.backups/<时间戳>/`，不会自动清理；确认不需要回滚后可手动删除。
- **冲突判定是结构级近似**：同名目录的比较口径为「相对路径 + 文件大小」，不逐文件比对字节——路径与大小恰好相同而内容不同的副本会被视为一致（不报冲突，`--force` 覆盖它时也不产生备份）。反例与影响面见 [docs/invariants.md](docs/invariants.md)（I6-R / I7a-R）。

## 许可证

[MIT](LICENSE)
