# `skillshuttle watch` — 改完即同步

`watch` 常驻监听中央仓库 `~/.agents/skills/`，文件一保存就同步到全部产品。它是 `sync` 的常驻自动化：一次性对齐用 `sync`，日常开着用 `watch`。

```bash
skillshuttle watch              # 常驻监听（推荐）
skillshuttle watch --interval 5 # 自定义降级轮询间隔与对账倍率（秒，默认 3）
skillshuttle watch --auto-adopt # opt-in：产品侧新装的 skill 自动收进中央仓库（账本 .askill-adoptions.json，adopt --undo 可撤销）
skillshuttle watch --json       # 机器可读事件流（供管道消费）
```

## 工作方式

- **事件驱动**：Linux 用 inotify、macOS 用 kqueue、Windows 用 ReadDirectoryChangesW，全部由标准库 ctypes / select 实现，零第三方依赖。文件一保存即刻感知，实测延迟约 0.25 秒（去抖 0.15 秒 + 快照比对，2026-12-10 A7 实测）。
- **去抖合并**：编辑器一次保存产生的多个系统调用事件合并为一次同步，只重新同步真正变化的 skill。
- **产品侧自愈对账**：每 30 秒（随 `--interval` 放大）做一次扫描，把「中央仓库有、产品目录缺」的链接补回去——手动删掉的、同步失败丢的、比 `watch` 启动更早存在的 skill 都会被补上。产品路径上已经有任何东西（真实目录 / 活链接 / 死 junction）则不动，你的手动副本归 `skillshuttle sync --force` 管。
- **删除也能感知**：skill 目录被删（包括中央仓库根目录被删）时，自动清理所有产品里的残留链接，杜绝死链。
- **冲突与打包提示**：产品目录里有同名冲突时保留本地并提示处理方式；DuMate 等 pack 类产品会提示运行 `skillshuttle pack` 刷新压缩包。
- **安全复检**：每次同步后重跑 `audit`；安全评级从 safe 跌到 risky / dangerous 时高亮告警并列出主要问题。
- **自动降级**：原生事件不可用（受限内核、部分容器）或运行中失效时，自动退回轮询模式（`--interval` 可调），监听不中断。

## 相关命令

- `skillshuttle sync`：一次性同步；`--gc` 清理死链，`--force` 覆盖冲突的真实目录（覆盖前自动备份到中央仓库 `.backups/<时间戳>/`，结尾输出一段汇总）。
- `skillshuttle doctor --fix --apply`：体检并执行 relink / gc 两类自动修复——与 `watch` 的对账用的是同一套判定，边界说明见 [reliability-model.md](reliability-model.md)。
- `skillshuttle drift`：查看产品目录里与中央仓库分叉的 skill。
