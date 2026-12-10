# 隐含不变量清单（Invariants）

> 2026-12-08 「把每个隐含不变量找出来：证明它，或者给出反例」的产出。
> 这里的"证明"采取**可执行规格**的形式：每条不变量要么由
> `tests/test_properties.py` 里的种子化属性测试覆盖（固定种子、跨机器可复现），
> 要么由既有的示例回归测试覆盖；真正做模型检验（Coq/TLA+ 级）对一个
> 文件系统工具并不现实，我们如实声明这一点，而不是假装证明了。
> 反例部分记录**确实存在**的不变量违反，连同根因与影响面。

## 不变量表

| # | 不变量 | 状态 | 验证位置 |
|---|--------|------|----------|
| I1 | 无 `--force` 时，与中央内容不同的真实目录绝不被修改（v0.13.0 冲突保护） | 属性已证（50 例） | `test_p1_without_force_a_differing_real_dir_is_never_touched` |
| I2 | `--force` + 备份目录时，被覆盖副本与备份字节一致（2026-12-07） | 属性已证（结构不同的前提下） | `test_p2_force_backup_is_byte_identical_to_the_overwritten_copy` |
| I3 | `status` 的 ok/conflict/missing 与主目录+附加目录的真实状态一一对应（BUGFIX 2026-08-14） | 属性已证（40 例×4 模式） | `test_p3_status_matches_primary_and_extra_dir_state` |
| I4 | 附加目录冲突的原因必须指向附加目录路径，绝不指主目录（issue 2.1） | 属性已证（20 例） | `test_p4_extra_dir_conflict_names_the_extra_dir` |
| I5 | 共享目录的产品中，主产品失败时次产品绝不报告成功（P3-8） | 属性已证（20 例） | `test_p5_shared_dir_failure_propagates_to_secondary` |
| I6 | `_dirs_equivalent` 是自反的 | 属性已证（40 例） | `test_p9a_equivalence_is_reflexive_for_random_trees` |
| I7 | `sync --gc` 只删「死链且名字不在中央」的链接；真实目录与活链一律不动（v0.25.0） | 属性已证（20 例） | `test_p6_gc_never_removes_real_dirs_or_live_links` |
| I8 | Summary 计数对任意行集合穷尽且互斥（sum == len） | 属性已证（200 例） | `test_p7_summary_counts_partition_every_row` |
| I9 | 原子写往返一致且成功后不留临时文件（回归 4.2） | 属性已证（60 例） | `test_p8_atomic_write_round_trips_and_cleans_up` |
| I10 | `remove_path` 只删链接本身，绝不穿透到中央仓库目标 | 示例测试覆盖 | `tests/test_utils.py`（remove_path 系列） |
| I11 | 链接目标永远在中央仓库内（junction/symlink 由 create_link 构造保证） | 构造性成立 + 示例测试 | `tests/test_windows_junction.py` |
| I12 | 审计缓存（A2）只服务报告与评分，绝不参与冲突判定 / sync / drift；签名（schema 版本 + 评测模式 + 模式集）或文件 stat 指纹变化即失效；损坏自愈 | 属性已证（9 例） | `tests/test_audit_cache.py` |
| I13 | 连续第二次 sync 对已处目标态的 settings.json 原子写为 0（A1） | 属性已证（2 例） | `test_p11_*`（tests/test_properties.py） |
| I16 | status 的链接判定：reparse/symlink 条目且名字 = 已枚举中央技能即为 ok（A3 scandir 化）。工具建的链接指向中央（I11）且被枚举的技能必存在，故活链性由构造保证；唯一行为差 = 用户手工建的指向外部已删目录的同名死链（旧 missing → 新 ok），已文档化并经真机 1778 行差分验证 | 真机差分 + P3/P4 属性测试 | `tests/test_properties.py`、`_scandir_link_map`（engine.py） |

## 反例（真实存在的不变量违反）

### I6-R：等价判定是「结构等价」而非「内容等价」

`_dirs_equivalent` 比较相对路径 + 文件大小，不比较内容。两个目录可以
**每个文件字节都不同**（只要路径与大小恰好相同）而被判为"等价"。

- 反例由 `test_p9b_counterexample_same_sizes_different_bytes` 固定复现
  （同一字节流按位翻转 0x20，路径与大小不变）。
- 影响：`status` 的 ok/copy 判定、`sync` 的冲突判定、`drift` 的 differs
  判定共用这一谓词——内容被篡改但大小不变的副本不会被识别。
- 为什么不改：逐文件哈希会把审计已经承担的 I/O 成倍放大（见
  `audit.py` 的 stat 缓存注释）；这是**已知的、文档化的近似**，
  而非隐藏缺陷。测试 p9b 的断言方向就是锁定"当前是近似"这一事实。

### I7a-R：`--force` 的备份只在「结构不同」时触发

由 P2 在本次属性化过程中当场抓到：内容不同但结构等价（路径+大小相同）
的目录，`--force` 会按"等价"直接替换为链接，**不产生备份**——备份
保证的上界与 I6 的判定粒度相同。`test_p2` 对该类输入显式跳过并注明。

## 历史缺陷 → 属性映射

| 历史 bug | 属性测试 |
|----------|----------|
| v0.13.0 冲突保护（rm+link 会静默毁掉用户技能） | P1 |
| 2026-12-07 force 备份（含 I7a-R 边界） | P2 |
| BUGFIX 2026-08-14（extra 目录不检查导致 status 误报 missing） | P3 |
| issue 2.1（extra 冲突误报主目录路径） | P4 |
| P3-8（共享目录次产品谎报成功） | P5 |
| v0.25.0 gc（死链清理误伤风险） | P6 |
| 回归 4.2（原子写残留临时文件） | P8 |

其余历史修复（watch 的 2.2 提交记录 sha、v0.26.2 的 OVERLAPPED 丢事件等）
仍由各自的示例回归测试覆盖（`tests/test_watch.py`、`test_watcher.py`），
未属性化的原因：它们的行为依赖时间/事件序列，随机化生成的价值低于
确定性回归用例。
