# 开源中国（OSCHINA）同步文章

> 基于 Vibe Work 参赛文章适配：OSCHINA 读者更看重技术实现与工程实践，弱化比赛语境，强化架构与代码。
> 标题候选：①《用 Python 标准库管理 14 个国产 AI Agent 的技能同步》②《junction + 中央仓库：解决国产 AI Agent 的 skill 割裂问题》
>
> **发文前实查**：产品数、测试数、中央仓库 skill 数随时间变化，发布前用 `skillshuttle status` / `skillshuttle list` 重新核对。

---

## 用 Python 标准库，管住 14 个国产 AI Agent 的技能同步

### 背景

Agent Skills 正在成为 AI 编程工具的标配扩展机制（一个文件夹 + 一份 SKILL.md）。国产工具新增 skill 支持的速度很快，但**目录各自为政**：AutoClaw 在 `~/.openclaw/skills/`，Kimi 在 `~/.config/agents/skills/`，Qoder 在 `~/.qoderwork/skills/`……同一个 skill 想跨工具复用，只能手工复制。

本文介绍我开源的 agent-skill-manager（`skillshuttle`）：用"中央仓库 + 文件系统链接"解决这个问题，全程只用 Python 标准库。

### 核心设计：junction/symlink 而非复制

中央仓库 `~/.agents/skills/` 是唯一权威源。分发时：

- **Windows**：`mklink /J` 创建 junction——不需要管理员权限，这是选 junction 而非 symlink 的关键原因
- **macOS**：`ln -s` 创建 symlink
- **降级策略**：链接创建失败（权限、跨盘等）自动降级为整目录复制
- **效果**：编辑中央仓库的 SKILL.md，14 个产品目录"立即"看到新版本，零同步延迟

实现上有三个坑值得记录：

1. Windows 判断 reparse point **不能**用 `os.path.islink()`（对 junction 返回 False）。早期版本用 `fsutil reparsepoint query`，每次调用都要 spawn 一个子进程；现在直接读 `os.lstat()` 返回的 `st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT`——`lstat` 打开的是路径本身而非目标，所以**目标已删除的死 junction 也能被识别**，这一点是清理逻辑的正确性关键（否则删除 skill 后每个产品都会残留一个指向不存在目录的链接）
2. `subprocess` 调用 `mklink` 时中文输出在 GBK 控制台会触发 `UnicodeDecodeError`，需要显式 `encoding="utf-8", errors="replace"`
3. `Path.exists()` 会**跟随链接**判断目标在不在，所以"链接是否存在"和"链接的目标是否存在"是两个问题——清理死链接时必须用前者

### 三名统一为 skillshuttle

v1.0.0 起，PyPI 包名、GitHub 仓库名、CLI 命令统一为 **`skillshuttle`**（`skillshuttle` 保留为别名入口）——此前包名 `cn-skill-sync`、仓库 `agent-skill-manager`、命令 `skillshuttle` 三名分离，正是这个项目最容易被搜索不到的原因。导入名仍是 `agent_skill_manager`，项目按 src 布局 + `package-dir` 映射组织（config / controllers / models / services / utils 分层）。

### 附带产物：零依赖安全评测引擎

skill 本质是"给 AI 的提示词 + 可执行脚本"，跨工具复用放大了供应链风险。工具内置 `skillshuttle audit`：纯静态分析、零第三方依赖，检测提示注入（instruction override）、危险代码（`curl | sh`、`exec`、`shell=True`）、敏感信息（读 `~/.ssh`、webhook 外发）、二进制混入四个维度，A-F 评分并在 `skillshuttle status` / `list` 中展示。开发/测试路径下的命中会被降权，避免良性噪声拉低评分。

实测对我自己中央仓库的 29 个 skill 打分：最高 100/A，最低 42/F——那个 F 级 skill 里有一个读取 `~/.ssh/id_rsa` 的脚本。

### v1.2.0：三批性能实测（每处都有同机 A/B 数字）

- 全量 sync：3.2s → 1.9s——过去每轮都把已正确的 1646 个 junction 删掉重建（CreateJunction 1.41s + rmdir 0.4s）；现在目标已正确则零操作，语义与输出不变
- status --json：4.0s → 1.8s——产品目录一次 scandir（stat 数据来自枚举本身）+ 审计结果按内容指纹缓存（文件没变就不重扫），进程内 get_status 8 倍
- watch 保存→同步：1.3s → 0.23s——debounce 0.4→0.15s、快照 scandir 化（447→85ms）、砍掉重复快照
- 审计的恶意样本夹具改为运行时合成：仓库里不再有攻击模式纯文本，检测能力由测试内建（P10 差分 oracle 同批落地）

### 工程实践

- GitHub Actions 三平台矩阵（ubuntu/windows/macOS × Python 3.10/3.13），598 个测试
- PyPI：`pip install skillshuttle`；也支持 `pipx` / `uv tool` / `uvx`（免安装直跑），无 pip 机器可用 GitHub Release 附带的单文件 zipapp（纯标准库）
- 与智谱 GLM-5.2 结对开发：AI 负责实现与测试用例生成，人负责需求收敛、跨文档一致性（架构图/README/代码三方同步是 AI 最容易漏的）与验收

### 链接

- 仓库：https://github.com/yxdwind/skillshuttle （MIT，求 star）
- 架构图与产品路径表见仓库 docs/

---

*本文同时是稀土掘金 Vibe Work 活动的参赛作品说明，欢迎交流。*
