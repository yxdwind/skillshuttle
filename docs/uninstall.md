# 卸载 skillshuttle

适用于 skillshuttle 1.1.0 及以上（`uninstall` 命令自 1.1.0 起提供）。macOS / Windows / Linux 通用。

## 先分清三件事

| 动作 | 作用 | 数据影响 |
| --- | --- | --- |
| `skillshuttle remove my-skill` | 把**一个技能**从所有产品目录移除 | 中央仓库里的技能本体还在 |
| `skillshuttle uninstall` | 把 skillshuttle 在各产品目录留下的**链接**全部收走 | 你的技能本体（中央仓库 + 产品里的真实目录）一个不动 |
| 卸载 CLI 本体 | pip / uv 卸载 skillshuttle 软件包 | 在 `uninstall` 之后做 |

两条底线写在实现里：**只删能证明指向中央仓库的链接；中央仓库 `~/.agents/skills` 永不触碰**——删它是数据损失，不是卸载。

## 前置检查

1. `skillshuttle --version` 确认 ≥ 1.1.0；低于的话先 `skillshuttle upgrade`。0.x 旧包（`cn-skill-sync`）没有 `uninstall`，先按 [upgrade-to-1.0.md](upgrade-to-1.0.md) 换到 1.x。
2. `skillshuttle doctor` 看一眼断链 / 漂移 / settings 锁。
3. **停掉 `skillshuttle watch`**：它的定时对账会把卸掉的链接补回来。
4. 关闭正在运行的产品 IDE（CodeBuddy / Trae / Comate 等），否则 `settings.json` 可能被占用（Windows 报 WinError 5），开关关不掉。
5. 存档现状，作为回滚锚：`skillshuttle status > status-before.txt`、`skillshuttle uninstall --dry-run > uninstall-plan.txt`。

## 第一步：清理产品足迹

```bash
skillshuttle uninstall --dry-run    # 只打印计划，不动任何东西
skillshuttle uninstall              # 打印计划 → 输入 y 确认 → 执行
skillshuttle uninstall --json       # 单独用只输出 JSON 计划；配合 --yes 则执行并输出 JSON 结果
skillshuttle uninstall --yes        # 跳过确认（脚本用）
```

执行细则：

- **删**：目标指向中央仓库的 symlink / junction。Windows 上「目标已删」的死 junction 也按残留清掉——判定读的是链接记录的原始目标，死链不会被误认为正常。
- **留**（宁留垃圾不误删）：产品目录里的真实目录（手工装的 skill，或链接创建失败降级复制出的副本）、指向中央仓库之外的链接、目标读不出来的链接。全部逐条列出。
- **跳过**：MiniMax Code（它的技能目录就是中央仓库）与 DuMate（没有本地目录；此前 `pack` 上传的 .zip 需在 App 内手动删除）。
- **开关**：删除链接的同时关闭各产品 `settings.json` 里的技能开关。
- **收尾**：打印卸载 CLI 本体该运行的命令（按安装方式给出；editable 安装会提示自行删除源码目录）。

## 第二步：卸载 CLI 本体

| 安装方式 | 怎么判定 | 命令 |
| --- | --- | --- |
| pip | `pip list` 里有 skillshuttle | `pip uninstall skillshuttle` |
| uv tool | `uv tool list` 里有 | `uv tool uninstall skillshuttle` |
| editable 开发装 | `pip list` 显示本地路径 | `pip uninstall skillshuttle` 摘掉注册；源码目录即代码，自行归档或删除 |
| 0.x 旧包 | `pip list` 里有 cn-skill-sync | `pip uninstall cn-skill-sync` |

Windows 上运行中的 `skillshuttle.exe` 会被占用导致 pip 卸载失败——关掉其他 skillshuttle 进程和终端后重试。装过多个 Python 环境的话，每个解释器都要查一遍：`python -m pip show skillshuttle`。

## 第三步：状态文件（可选）

| 路径 | 是什么 | 建议 |
| --- | --- | --- |
| `~/.agents/skills/` | **中央仓库：全部技能本体** | 默认保留；确要退役先备份；换机用 `skillshuttle bundle` 导出清单 |
| `~/.agents/skills/.askill-sources.json` | GitHub 来源追踪（`update` 用） | 留着无害；彻底退役可删 |
| `~/.agents/skills/.skillshuttle-welcome` | 首跑引导标记 | 可删可留 |
| `~/.agents/skills/.askill-adoptions.json` | `watch --auto-adopt` 采纳台账 | 有则删 |
| `~/.agents/skills/.skillshuttle-published.json` | `publish` 发布记录 | 有则删 |
| `~/.skillshuttle-versions/` | `update` 前的自动快照 | 有则按需删 |

skillshuttle 没有独立的全局配置文件，产品路径全部声明式写在包内。

> 删除中央仓库前注意：**MiniMax Code 的技能目录就是中央仓库**。备份要把点文件一起打进去（PowerShell 的 `Compress-Archive` 默认跳过隐藏文件，用管道喂）：
>
> ```powershell
> Get-ChildItem ~\.agents\skills -Force | Compress-Archive -DestinationPath skills-backup.zip
> ```

## 验证

- `where skillshuttle`（Windows）/ `command -v skillshuttle` 无结果；`pip list` 里没有 skillshuttle 与 cn-skill-sync。
- 产品目录里没有指向中央仓库的残留链接。Windows PowerShell 扫描：

  ```powershell
  $central = Join-Path $env:USERPROFILE '.agents\skills'
  $dirs = 'skillshuttle products --json --paths' # 或手动列出各产品目录
  Get-ChildItem "$env:USERPROFILE\.openclaw-autoclaw\skills", "$env:USERPROFILE\.config\agents\skills",
               "$env:USERPROFILE\.workbuddy\skills", "$env:USERPROFILE\.trae\skills", "$env:USERPROFILE\.trae-cn\skills",
               "$env:USERPROFILE\.codebuddy\skills", "$env:USERPROFILE\.comate\skills", "$env:USERPROFILE\.qoder-cn\skills",
               "$env:USERPROFILE\.qwenworkcn\skills", "$env:USERPROFILE\.qwen\skills", "$env:USERPROFILE\.zcode\skills" -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint } |
    Where-Object { ($_.Target | Select-Object -First 1) -and ($_.Target | Select-Object -First 1).StartsWith($central, 'OrdinalIgnoreCase') }
  ```

  无输出即无残留。

- 重新打开各产品 IDE，技能列表只剩手工安装的项。

## 回滚

链接是产物不是数据：`pip install skillshuttle` → `skillshuttle sync`，全部链接与 settings 开关原样重建，真实目录与中央仓库从未被碰过。中央仓库若已删除，从备份 zip 解回 `~/.agents/skills` 即可。
