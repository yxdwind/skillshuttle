# 可观测基线（手工更新，无遥测）

> 建立：2026-11-15　用途：给 `market-analysis-2026-11-15.md` §7 的三情景判断提供**先行指标**，
> 替代没有一手数据支撑的 TAM / 渗透率推测。
> **本项目不内置任何遥测**（与 `PRIVACY.md` 的离线定位一致）；本文件全部数字都来自公开接口，可外部复核。

## 一、2026-11-15 基线

| 指标 | 基线 | 口径 / 注意 |
|------|------|-------------|
| GitHub stars / forks / issues | 2 / 1 / 0 | 瞬时快照 |
| PyPI 非镜像累计下载 | 3,073 | `without_mirrors`，2026-09-21 → 11-14；**仍含 CI 与自测流量** |
| 近 30 天 / 日均 | 1,023 / 36.5 | 同上 |
| 月度分布 | 9月 465 · 10月 1,814 · 11月(至14日) 794 | 同上 |
| 单日峰值 | 245（11-13） | 恰为 0.23/0.24/0.25 三版本发布日 → **峰值由发版自测驱动，非自然增长** |
| skills.sh 收录 | 1 skill / 2 installs | `skills.sh/yxdwind/skillshuttle` |
| 发版节奏 | 25 releases / 53 天 | 0.7.0 (9-21) → 0.25.0 (11-13) |
| 产品 / 命令 / 测试 | 14 / 24 / 621 | `skillshuttle products` · `grep -c add_parser` · `pytest -q`；**本行自 2026-12-08 起由 `release.py` 数字门禁按实测改写，不再冻结在基线日期** |
| 上游国产覆盖 | npx skills 9 行；DSH 7 行 | `scripts/check_upstream_paths.py` 对 2026-11-15 快照 |
| 上游 PR | [vercel-labs/skills#2763](https://github.com/vercel-labs/skills/pull/2763) OPEN | 5 个 agent 定义，见 `docs/upstream/` |

## 二、复现命令（全部只读）

```bash
# GitHub
curl -s https://api.github.com/repos/yxdwind/skillshuttle \
  | python -c "import json,sys; d=json.load(sys.stdin); print(d['stargazers_count'], d['forks_count'], d['open_issues_count'])"

# PyPI 下载量（recent 含镜像，overall 可取 without_mirrors）
# 包名分两段：cn-skill-sync = 0.x（2026-12-05 起冻结），skillshuttle = 1.0.0 起；总量 = 两段相加
# pypistats 对新包有索引延迟（2026-12-06 查 skillshuttle 仍 404），404 时稍后重试
for pkg in cn-skill-sync skillshuttle; do
  echo "== $pkg =="
  curl -s https://pypistats.org/api/packages/$pkg/recent; echo
  curl -s https://pypistats.org/api/packages/$pkg/overall \
    | python -c "import json,sys; d=json.load(sys.stdin).get('data',[]); print(sum(r['downloads'] for r in d if r['category']=='without_mirrors'))"
done

# 项目自身
pytest -q
grep -rh "add_parser(" src/controllers/parsers/*.py | wc -l
skillshuttle products --json | python -c "import json,sys; print(len(json.load(sys.stdin)))"

# 上游路径覆盖（离线可传 --agents FILE --dsh FILE）
python scripts/check_upstream_paths.py --json
```

## 三、月度记录

| 月份 | 日期 | stars | 非镜像月下载 | 非发版日基线 | skills.sh installs | 上游国产条目 | 备注 |
|------|------|------:|-------------:|--------------|-------------------:|-------------:|------|
| 2026-11 | 11-15 | 2 | 794（至 14 日） | 36.5（含发版） | 2 | 9 | 基线；PR #2763 发出 |
| 2026-11 | 11-16 | — | — | — | 2 | 9 | **PR #2763 被 antfu 关闭**，明确推荐 `.agents/skills` 统一路径 → Bear 信号已观测 [A15]（见 `market-analysis` §7）；同日发布 **v0.26.0** |
| 2026-11 | 11-29 | — | — | — | — | 9 | 发布 **v0.27.0**（opt-in `watch --auto-adopt`：产品侧 skill 自动纳管，2 秒预算 + `.askill-adoptions.json` 账本 + `adopt --undo` 撤销）：release workflow `46207445357` success、PyPI `cn-skill-sync==0.27.0`、GitHub Release `v0.27.0` 已创建；真实 PyPI 干净 venv 实装冒烟通过（CLI 报 0.27.0、15 条路径、21 命令、`auto_adopt` 模块可导入、新 flag 就位）。路径上游化路线不变（PR 仍 CLOSED），本版继续走「机制差异化」 |
| 2026-11 | 11-29 | — | — | — | — | 9 | 发布 **v0.28.0**（一键发版流水线 `scripts/release.py`：版本 bump + 数字口径同步 + changelog 生成 + 门禁 + 等 CI 全绿才打 tag + 发 PyPI + 真实索引实装验证 + 建 GitHub Release；`--check` 已接入 CI 成为「Public numbers in sync」作业）：release workflow `46217353392` success、PyPI `cn-skill-sync==0.28.0`、GitHub Release `v0.28.0` 已创建；真实 PyPI 干净 venv 实装冒烟通过（CLI 报 0.28.0、21 命令、15 产品）|
| 2026-11 | 11-28 | — | — | — | — | 9 | 发布 **v0.26.1**（`askill status` 分组竖排：15 产品挤成 6 字符列时整表切换为每技能一块、按状态归堆、全名不截断；`--json` 不变）；PyPI 0.26.1，GitHub Release 页 12-02 由 backfill 脚本补齐 |
| 2026-11 | 11-28 | — | — | — | — | 9 | 发布 **v0.26.2**（watch Windows 后端整类重写为 OVERLAPPED ReadDirectoryChangesW：启动武装窗口 + debounce 清除竞态两处丢事件，60 轮 stress 11 丢→0 丢）；PyPI 0.26.2，GitHub Release 页 12-02 由 backfill 脚本补齐 |
| 2026-12 | 12-02 | 2 | — | — | 2 | 9 | 发布 **v0.29.0**（`askill upgrade`：CLI 自升级——对比 PyPI（stdlib urllib 零依赖）+ PEP 610 安装方式判定（editable 拒绝→git pull、无 pip venv→uv tool upgrade）+ pip 在同解释器替换；`--check`/`--json`）；同 commit 修 **pytest==9.2.0 pin**（收集数漂移：9.1.x=489/9.2.0=491 同树，数字门禁两端必须同配置）；CI macos runner 两次未起跑被平台取消、`gh run rerun --failed` 后绿；发布路径：门禁→commit/push→CI 绿→手动推 tag（管线官方 fallback）→`--resume` 接力：release workflow `46908753527` success、PyPI 真索引冒烟 ✓、GitHub Release 已建；同日 **backfill 补齐 v0.20.1→v0.26.2 共 8 页 Release**（总 28，v0.20.1 起连续无缺口）；skills.sh installs 实测 2（skills.sh/api/search）|
| 2026-12 | 12-03 | 2 | — | — | 2 | 9 | 发布 **v0.30.0**（平台瘦身：删 TRAE SOLO CN——SOLO Agent 已并入 Trae 统一 Agent（docs.trae.cn changelog 实证）、删 Qoder CN IDE——与 Qoder CN 共目录的纯别名；显示名对齐品牌现状：Kimi Code CLI / 千问办公；Comate note 记 2026-09 组织并入百度搭子）：release workflow `47120709615` success、PyPI `cn-skill-sync==0.30.0`、GitHub Release 已建；13 products / 489 tests |
| 2026-12 | 12-03 | 2 | — | — | 2 | 9 | 发布 **v0.31.0**（加 Qwen Code——阿里开源 CLI `~/.qwen/skills/` 三平台，原生扫 `~/.agents/skills/`，上游 npx skills 已列且路径一致；askill-ops 同步发 1.4.0 对齐 14 平台口径）：release workflow `47127473288` success、PyPI `cn-skill-sync==0.31.0`、GitHub Release 已建；14 products / 489 tests / 22 commands |
| 2026-12 | 12-05 | 2 | — | — | 2 | 9 | **三名统一 skillshuttle + v1.0.0**：GitHub 仓库 agent-skill-manager→yxdwind/skillshuttle（旧 URL 301）、PyPI 包 cn-skill-sync→skillshuttle（旧包冻结 0.31.0）、CLI 主命令 skillshuttle（askill 永久别名）；发 **v1.0.0**（release workflow `47464523177` success、PyPI `skillshuttle==1.0.0`、GitHub Release 已建）；askill-ops 1.5.0 同步口径（`baf78f3`）；50 星评分 Alpha→Beta；首装冒烟双入口 ✓；后续 patch：welcome 版本横幅/产品数残留（9e0698f） |
| 2026-12 | 12-05 | 4 | — | — | 4 | 9 | 发布 **v1.0.1**（post-1.0.0 修复包：prog 按入口名动态 `98093c7`、help/输出残留 askill 清扫 ~219 处 `0ee0b9c`、版本横幅/welcome 14 产品 `ee624ee`/`9e0698f`、CHANGELOG 头部横幅）：release workflow `47483970165` success、PyPI `skillshuttle==1.0.1`、GitHub Release 已建；真装冒烟：banner/usage/别名全对，help 残留仅 manifest 文件名（刻意保留） |
| 2026-12 | 12-05 | 3 | — | — | — | 9 | 发布 **v1.0.2**（数字口径收口：产品徽章 15→14 并纳入 `release.py` 自动同步——徽章（双语 README）/`SKILL.md`/`package.json`/`pyproject.toml`/`docs/promotion/` 四稿共 11 条新规则由 `len(PRODUCTS)` 重写，漂移改由「Public numbers in sync」门禁拦截而非靠人记得；`SKILL.md` 产品表对齐 14 行声明，TRAE SOLO CN / Qoder CN IDE 标注为别名、补回 Qwen Code；宣传图与 README 动图重生成，生成脚本去掉改名前的硬编码项目路径）：release workflow `47504458082` success、CI run `47504333001` success、PyPI `skillshuttle==1.0.2`、GitHub Release `v1.0.2` 已建；真实 PyPI 干净 venv 实装冒烟通过（CLI 报 1.0.2）；14 products / 500 tests / 22 commands |
| 2026-12 | 12-05 | 3 | — | — | — | 9 | 发布 **v1.1.0**（新增 `skillshuttle uninstall`：清掉 skillshuttle 在各产品目录留下的链接——只删能证明指向中央仓库的链接（symlink/junction，死链也算），产品目录里的真实目录与外部链接原样保留并列出，中央仓库与用户自己的 skill 永不触碰；`--dry-run`/`--yes`/`--json`；CLI 本体由命令末尾打印的 `pip uninstall` 指令卸载（Windows 锁着运行中的 .exe，pip 卸自己常失败）。同时收掉三处旧账：usage 文本与三个补全脚本此前漏了 5–6 条命令，现已全覆盖，并加 `tests/test_completion.py` 把「注册的命令 ⊆ 每个用户可见清单」变成 CI 门禁）：release workflow `47531129903` success、CI run `47530969466` success、PyPI `skillshuttle==1.1.0`、GitHub Release `v1.1.0` 已建；真实 PyPI 干净 venv 实装冒烟通过（CLI 报 1.1.0）；14 products / 532 tests / 23 commands |
| 2026-12 | 12-06 | — | — | — | — | 9 | 发布 **v1.1.1**（patch：自 v1.1.0 起 10 个提交全是 docs/chore/fix(docs)，无新命令）：release commit `7e1939b`、CI `47617231168` success 后才打 tag（守「CI 绿才 tag」纪律）、release workflow `47618387845` success、`--resume 1.1.1 --yes` 验证 PyPI 真索引实装（CLI 报 v1.1.1）+ GitHub Release 已建；投稿文档版本两处自动同步 |
| 2026-12 | 12-12 | 4 | 1,161（两包合计，至 12 日） | — | 3（新名 1 + 旧名 2） | 9 | 发布 **v1.2.0**（minor：自 v1.1.1 起 20 个提交）+ **skills.sh 收录达成**：①性能三批——全量 sync 3.2→1.9s（链接已正确零重建）、status --json 4.0→1.8s（get_status scandir 8x、审计内容缓存）、watch 保存→同步 1.3→0.23s（debounce 0.15+快照 scandir 5.3x）、审计 fixtures 出库改运行时合成；②安装矩阵实测扩展——pipx/uv tool/uvx/npx skills add/单文件 zipapp（`skillshuttle-1.2.0.pyz` 135KB 随 Release 分发）；③身份对齐——SKILL.md/package.json name → skillshuttle，skills.sh 详情页上线（Installs 1），三家安全审计 Fail=pinned 旧 commit + fixtures 已出库待重扫；④路径安全——safe_child_path 守卫 + 15 测试（remove_skill 穿越/auto_adopt 逃逸/add-contributor.bat 出库）：release workflow `48962728785` success、CI run `48962568761` success、PyPI `skillshuttle==1.2.0`、GitHub Release `v1.2.0` 带 .pyz 已建；真实 PyPI 干净 venv 实装 + zipapp smoke（pyz 内报 v1.2.0）；14 products / 23 commands / 590 tests collected |
| 2026-12 | 12-15 | — | — | — | — | 9 | 发布 **v1.3.0**（minor：`skillshuttle web` 本地仪表盘两批——只读深色单页（skill×产品状态矩阵/冲突置顶/审计评分/SSE 实时刷新，仅 127.0.0.1）+ 写操作（sync/采纳/移除走启动时一次性 token URL、双确认、写审计日志、`--read-only`）+ footer/docstring/SECURITY.md 品牌修正）：release commit `e9f7271`、CI `49558989854`/CodeQL `49558989690`/macOS tests `49558989576` 三绿（macOS 又被平台无 runner 判 failure，认证 rerun 一次通过）、release workflow `49563870141` success、PyPI `skillshuttle==1.3.0`、GitHub Release `v1.3.0` 带 .pyz（144KB）+ 三平台原生 exe（binaries run `49564254236`：macOS job 排队超阈值，cancel+rerun 两轮后三绿）；管线修复：执行环境注入 `PIP_USER=1` 致冒烟 venv 拒装，release.py 剥离（`79a614e`）；14 products / 24 commands / 607 tests collected |
| 2026-12 | 12-16 | — | — | — | — | 9 | 发布 **v1.4.0**（minor：web 批次 3 深度视图——审计弹窗/产品下钻真表头/`GET /api/settings` 开关视图 + 修 v1.3.0 真 bug：esc() 对数字崩、页面在真实数据上从未渲染过（Playwright/Edge 真浏览器冒烟发现，工具转正 scripts/web_smoke.py）+ release gh 回退两修（gh auth 检查+匿名 API；匿名监视器 REST 键名 snake_case）+ Self-heal workflow（队列杀签名 cancelled+steps==0，对真实 JSON 验证））：release commit `afb41dc`、CI `49801455956`/CodeQL `49801456677`/macOS `49801456112` 三绿（门禁 ruff/mypy 未 pin 慢下载 ~5.5 分钟，通过；匿名回退键名 bug 致 [5/8] 空转，tag 手动推——已修 `339fef3`）、release workflow `49804832986` success、PyPI `skillshuttle==1.4.0` 实证、GitHub Release 带 .pyz（146KB）+ 三平台 exe（binaries run `49805032723`）；14 products / 24 commands / 613 tests collected |
| 2026-12 | 12-20 | — | — | — | — | 9 | 发布 **v1.4.1**（patch：安全修复三连——sources 遍历门（rollback/update/snapshot/check-update 四入口 is_safe_name，`rollback ../../x` 数据销毁路径封死，12-12 Socket 审计漏掉 sources 流）、remove 中央链接崩溃（rmtree 拒 reparse point，外部机 `remove statechart` 实测）+ web 被拒写 RST（WinError 10053，v1.3.0 起 ~1/10）；工程侧：门禁 ruff/mypy pin、gh 匿名回退（REST snake_case）、Self-heal workflow（签名 cancelled+steps==0 对真实 JSON 验证）、web 批次 3 遗留的 esc() 数字崩溃修复）：release commit `a7edc50`、**管线首次全程自动**（[1/8]→[7/8] 无人工干预：pin 后 ruff/mypy 秒过、匿名回退 CI/release 双等待成功），[8/8] gh release create 未登录退出 4——Release 手动 API 补建（id 490164179，curated notes + .pyz 147KB）；PyPI `skillshuttle==1.4.1` 实证 + 管线自带真装冒烟 ✓；14 products / 24 commands / 616 tests collected |
| 2026-12 | 12-22 | — | — | — | — | 9 | 发布 **v1.4.2**（patch：remove --dry-run（补全三脚本双树同步）+ release [8/8] REST 回退 + README remove 行事实修正【中央仓库保留→删除中央副本】）：release commit `3afea41`、CI/macOS/CodeQL 全绿 attempt 1；**管线后台跑被 Bash 默认 10 分钟超时掐死**（忘传 timeout 参数）——但实质步骤已全部完成（tag 已推、Publish to PyPI success、CI 绿），[7/8] 验证与 [8/8] 手动接管：**[8/8] REST 回退受控首战成功**（create_release_via_api 直调，Release+pyz 147KB），正文首版空壳（管线 [1/8] 已把 Unreleased 消费成版本节，切片锚错）→ PATCH 修复；PyPI `skillshuttle==1.4.2` 实证；14 products / 24 commands / 618 tests collected |
| 2026-12 | 12-23 | — | — | — | — | 9 | 发布 **v1.4.3**（patch：Web 技能描述——SKILL.md frontmatter description 进入状态负载，技能名悬停提示并可点击打开详情弹窗（描述/审计分/文件数/链接数/来源仓库），搜索框同样匹配描述文本；CI Self-heal 改走 REST rerun-failed-jobs 并把原始 HTTP 状态写入 annotation（此前 gh CLI 路径静默失败））：release workflow `51336994566` success、PyPI `skillshuttle==1.4.3`、GitHub Release 带 .pyz + 三平台 exe；14 products / 24 commands / 619 tests collected |
| 2026-12 | 12-23 | — | — | — | — | 9 | 发布 **v1.4.4**（patch：Web 详情弹窗显示每个已安装技能的作者与安装时间——GitHub 安装取账本 repo owner + installed_at，离线回退 LICENSE copyright 行与文件系统 birth time，无数据不显示、不编造）：release workflow `51358594064` success、PyPI `skillshuttle==1.4.4`、GitHub Release 带 .pyz + 三平台 exe；14 products / 24 commands / 621 tests collected |
| 2026-12 | 12-24 | 4 | 5,728（两包合计，至 12-24） | — | 5（新名 3 + 旧名 2） | 9 | 发布 **v1.4.5**（minor：Web 交互深度——矩阵排序/审计 A-F 等级筛选/产品聚焦/写操作页内确认；PyPI 更新徽章（后台线程周期性检查）；P3 架构——共享 SSE 广播线程（N 个标签页不再 N 个扫描循环）+ 25s 保活、启动预热状态缓存、窄屏吸顶技能列；测试隔离 sources 账本——12-23 pytest 误覆盖两条真实来源记录，test_adopt/test_core/test_matrix 改为按模块隔离 SOURCES_FILE）：release workflow `51593219128` success、CI `51592678995`/macOS `51592678904` 双绿、PyPI `skillshuttle==1.4.5`、GitHub Release 带 .pyz + linux/windows exe（macOS 原生二进制 12-24~12-25 因 GitHub 托管 runner 池持续 0 步取消，12-26 平台恢复后经 `workflow_dispatch`（run `51956104307`，Self-heal 重跑 attempt 2）补上，四件资产齐全）；指标快照：stars 4 / forks 1 / open issues 0；pypistats without_mirrors cn-skill-sync 4,429 + skillshuttle 1,299 = 5,728（skillshuttle last_month 1,299 / last_week 495 / last_day 168）；14 products / 24 commands / 621 tests collected |
| 2026-12 | 12-21 | — | — | — | — | 9 | **上游引用路线终结（Bear 信号实证）**：#3176 被 antfu（agent 代答）政策性关闭——「per our agent support policy, we prefer upstream agents to support the universal `.agents/skills` / `~/.agents/skills` directories rather than adding new dedicated agent entries」。上游明确不收新专用 agent 条目，产品矩阵作为上游数据源的价值终结；与 11-29 PR #2763 被关时立场一致且更明确（政策化）。skillshuttle 重心按既定判断落在审计/门禁侧；上游国产条目数预期不再增长 |
| 2027-01 | 01-02 | — | — | — | — | 9 | 发布 **v1.5.0**（minor：v1.4.5 后仅工程/文档改动——`binaries.yml` 增加 `workflow_dispatch`（按 tag 重建单个平台资产，修正 job.if 不能引用 matrix 的 422 语法问题）、metrics 补 v1.4.3~v1.4.5 三行与 12-24 快照、投稿清单页脚日期修正；无用户可见新功能）：release commit `e9a7cd4`、CI `53228271468`/CodeQL `53228271315` 成功（macOS tests `53228271256` 排队中）、release workflow `53229421669` success、PyPI `skillshuttle==1.5.0` 真索引实装冒烟 ✓、GitHub Release 带 `.pyz`（147.5KB）+ linux/windows 原生 exe（binaries run `53229607876`，macOS job 再次排队 0 步，待平台恢复后 `workflow_dispatch(tag=v1.5.0)` 补建）；14 products / 24 commands / 621 tests collected |

> 每月更新一行即可。**「非发版日基线」**是关键指标：把发版当天的自测下载剔除后，才能看出真实用户是否增长。
> 若该值连续两月不涨，而上游国产条目数持续上升 → Bear 情景（标准收敛）正在发生，应把重心从路径同步迁到审计/门禁。

## 四、情景先行指标对照

| 信号 | Bear | Base | Bull |
|------|------|------|------|
| 上游国产条目数 | 快速接近 15 | 缓慢补齐 | 本项目成为上游数据源（PR 被合并/引用） |
| 非发版日下载基线 | 持平或下降 | 缓慢上升 | 明显上升 |
| skills.sh installs | 个位数 | 两位数 | 三位数以上 |
| 上游 PR / 引用 | 无回应 | 有 review | 合并 + 第三方引用 `products --json --paths` |

> 这些是**判断依据**，不是预测值。任何数字变化都要回到本文件的复现命令核验，不引用未标注来源的二手数据。
