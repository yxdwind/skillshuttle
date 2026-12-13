# 架构健康体检 2026-12-13（对照 2026-10-31 版）

> 第三次体检。上一份：[architecture-health-check-2026-10-31.md](architecture-health-check-2026-10-31.md)。
> 本轮覆盖 v1.2.0（f200104）及之后的安装方法扩展与 skills.sh 收录。

## 总评

**健康**。核心架构（中央仓库 + 原生链接分发 + 声明式产品表）未变，性能三批
全部以同机 A/B 数字落地且 CI 三 workflow 全绿；本轮新增的风险面（skills.sh
整树扫描审计）已定位根因并完成大部分缓解。

## 维度

| 维度 | 10-31 基线 | 12-13 现状 | 变化 |
|---|---|---|---|
| 版本 / 测试 | v0.26.x / 453 collected | **v1.2.0 / 590 collected**（CI 矩阵 ubuntu+windows × 3.10/3.13 全绿） | +137，含 15 个路径安全测试 |
| 产品 / 命令 | 14 / 21 | 14 / 23（+uninstall） | 声明式表未变 |
| 分发正确性 | 手工推理 | **P10 差分 oracle**：随机破坏事件后 sync 收敛到独立计算的期望态 + 中央字节不变 + 二次 sync 零变化 | 从"推理正确"到"机器验证" |
| 性能（全量 sync） | ~87 s（重建全部链接） | **1.9 s**（14.8x：_winapi 25x + 链接已正确零操作） | 详见 metrics.md 12-12 行 |
| 性能（status --json） | 7.8 s（审计逐行计费） | **1.8 s**（get_status scandir 8x + 审计内容缓存） | 详见 metrics.md |
| watch 延迟 | 未测（宣称 0.4 s） | **0.23 s 实测**（debounce 0.15 + 快照 scandir 5.3x + 砍重复快照） | 文档改为实测值 |
| 安装渠道 | pip / 源码 | **pip / pipx / uv tool / uvx（实测）/ npx skills（实测）/ 单文件 zipapp** | GitHub Release 附 .pyz |
| 安全 | audit 引擎 + 453 项测试 | + safe_child_path 路径守卫（remove_skill 穿越 / auto_adopt 逃逸 / 15 测试）、恶意夹具出库改运行时合成 | 攻击模式不再进仓库纯文本 |
| skills.sh | 未收录 | **详情页上线**（Installs 1）+ 三家审计 Fail（pinned 旧 commit，待平台重扫） | 收录由安装遥测驱动 |
| CI | 三 workflow | 三 workflow + 平台盲区修复（linux mypy/ruff 0.16.9 视角本地复现） | 推送后必须等 CI 的纪律成立两次 |

## 本轮关键决策与教训

1. **A6 重新设计**：原方案「状态清单式 O(δ)」在 cProfile 揭示真凶（每轮
   rmdir+重建全部已正确 junction，44%）后废弃——链接级「目标已正确则零操作」
   以零状态文件、零语义变化达成同样目标。方案估算应先小基准验证。
2. **A4 负结果归档**：四种单遍化机制全部实测后回滚（正则引擎成本是
   逐位置逐一尝试，分组不减量）；诚实收益在 A2 缓存。
3. **平台盲区**：Windows 本地 mypy/ruff 与 CI（ubuntu + pin 版本）不同视——
   `mypy==1.14.1 --platform linux` + CI 同 pin 本地复现成为推送前动作。
4. **Windows 目录 mtime 惰性刷新**：scandir 缓存值跨扫描漂移 ~1ms 会产生
   幽灵 diff——快照类优化的隐形坑，目录条目必须走 open-query。
5. **布局事实**：pyproject `package-dir: agent_skill_manager = "src"`——
   磁盘包根就是 src/，completion 是唯一映射位外子包；zipapp 首版拷错树
   产出 7 条目空壳即由此而来。

## 待办

- skills.sh 三家审计 pinned 旧 commit `73d3a70`，等平台重扫后验证转绿；
  剩余风险面：README/SECURITY/docs 的 verbatim 攻击模式已在本轮去 verbatim
  （README 双语 + vibe-work-article），SECURITY.md 的功能性威胁模型描述与
  tests 内的检测常量按设计保留。
- 旧名 skills.sh 条目（/yxdwind/agent-skill-manager）下架需走平台渠道，
  从我方无法执行。
- `add-contributor.bat/.py` 已出库（99ef739）；后续不要再引入一次性推送脚本。
