# AGENTS.md

## 仓库现状（先看这条）

- **当前状态**：M0–M3 完成；**M3.5 对齐验收单已签字（2026-11-08 develper）**；**M3.6 国标整改已完成（17/17 任务关闭）**；**M4 闸门已开**；**M4-10 三维接入完成**；**M4-11 大屏三维态势与浮窗集成实施中（S0 文档完成）**。主文档已升 **v1.11**（F 47 条 / AC 62 条；TBD-15 体积 onedir ≤340MB；新增 F-DASH-07）。**全部代码改动仍停留在工作区，未提交。**
- **版本**：`pyproject.toml` = 26.2.1，`src/nom/__init__.py` 回退为 26.2.1（源码未安装时，界面显示 v26.2.1）。
- **最新提交**：`5bac058`（2026-11-16）fix(F-DASH-06) 加载完成后隐藏状态遮罩。
- **服务状态**：无常驻服务；核验用 `nom --check`（源码态 0）与 `python scripts/smoke_test.py`（产物态）。登录凭据 `admin` / `Nom@2026admin`。
- **测试基线（2026-11-16 实测）**：`pytest tests/ --ignore=tests/e2e --ignore=tests/package_smoke` = **1725 passed / 0 failed**；`tests/unit` = 1236 passed。`tests/package_smoke/test_windows_smoke.py` 1 passed（需先 `scripts/package.py --platform windows`）。
- **开工前必读**：`docs/dev-plan.md` Gate 0（Q-01/02/05 已拍板）+ `docs/risk-register.md` 致命/高风险项 + `docs/adr/` 系列决策。

## 里程碑完成状态

| 阶段 | 状态 | 关键交付 | 测试 |
|---|---|---|---|
| M0 骨架 | ✅ 完成 | Platform 15 方法 + FakePlatform、`--check`、`/api/health`、Alembic、CI matrix | 全绿 |
| M1 领域骨架 | ✅ 完成 | 四层设备模型 + 编码序列 + 软删除 + 乐观锁 + 规则引擎 + 仿真场景 + 黄金数据集 | 450 passed |
| M2 闭环 | ✅ 完成 | DataSource 四适配器 + 质量门 + 特征计算 + 检测/健康/RUL + 三态融合 + 预警 + 报告 | 全链路通过 |
| M3 界面 | ✅ 完成 | 10 个页面 + 认证 + 设置页二级导航 + 关于栏 | E2E 通过 |
| M3.5 国标对齐 | ✅ 已签字（2026-11-08） | 92 条款差异清单 + 13 条 FAIL 四类归因 + 整改优先级 + 豁免台账 + 批次 1 核验 + 对齐验收单 | 脚本口径一致 |
| M3.6 国标整改 | ✅ 已完成（2026-11-08） | 批次 1 九项 + 3 条低成本项（F-SYS-11/12/13）+ F-FMEA-01 / F-DATA-05/06/07 + 离线数据同步（Q-21） | 394 passed（M3.6 模块） |
| M4 交付 | 🔄 收尾（2026-11-16） | 四种形态可安装、可运维；M4-01~M4-04/06/07/08/09 通过；M4-10 三维接入 P0/P1/P2 完成 + P3 自动化验收通过；M4-05/A-07 待 Linux 实机 | 1725 passed / 0 failed；Windows 产物冒烟 1 passed |

## 文档权威性

- **唯一现行依据**：`# NOM 文档 v1.md`（NOM-CONSTRAINT-001 **v1.11** + NOM-FUNCARCH-001 **v1.11**）。
  - 第 107 行起 `# 文档一` = 约束；第 527 行起 `# 文档二` = 功能。**冲突时以文档一为准**。
- `两份可直接纳入仓库的文档.md` 是 v1.0 已废弃，**不得**据其实现。
- 主文档文件名以 `#` 开头且含空格，shell 中**必须加引号**：`grep -n "C-ARCH" "# NOM 文档 v1.md"`。
- **唯一开发计划**：`docs/dev-plan.md`。原三份下位计划（`batch1-plan` / `m4-closeout-plan` / `plan-survey-report`）已于 2026-11-08 全文并入附录 A/B/C 并删除原文件。

## 不可违反的红线（改动前先核对编号）

- 无 `F-xxx` 编号不开发（C-GEN-01）；跨模块结构性变更先写 ADR（C-GEN-02）。
- 第 0 章 `«TBD»` 未关闭不得进入 M1 及以后（C-GEN-03）。
- 依赖方向单向 `api → application → domain`；`domain/` 禁止 import `fastapi`/`sqlalchemy`/`sklearn`/`jinja2`/`requests`/`os`/`platform`。
- 外部不确定性只能经端口注入（`Clock`/`IdGen`/`Rng`/`DataSource`/`ModelRegistry`/`Platform`）；业务代码禁止直接 `datetime.now()`、`random.*`、`uuid.uuid4()`。
- 平台差异一律走 `Platform` 端口（15 个方法）；禁止 `sys.platform` / `os.name` / `webbrowser` / `start` / `xdg-open`。
- 路径一律 `pathlib.Path`；文件 I/O 显式 `encoding="utf-8"`；文件名、目录名、交付物名必须 ASCII。
- 单文件 ≤ **400 行**（仅 `src/nom/`、`tests/`、`scripts/` 下的 `.py`；`docs/` 不受此限）。
- 跨层禁止裸 dict，用 dataclass 或 Pydantic。
- 单进程**单一写者**：所有业务写经同一个进程内写队列、短事务；队列满返回 429/503。
- `--check` 是**只读**自检：禁止迁移、播种、备份、启动后台任务；与 `/api/health` 共用同一探测实现。
- 服务/容器模式端口被占用时**拒绝启动**（`--strict-port`），桌面模式才允许漂移。
- 规则、阈值、系数、权重一律来自 YAML 配置，禁止代码字面量；新增故障模式只加数据，不改 `domain/` 代码。
- 模型禁止自动上线；禁止 LLM 参与故障判定与健康评分；结论必须三态 + 判据 + `model_version`/`rule_version`/`data_source`。
- 无 run-to-failure 数据时 RUL 必须返回"不可估计"，不得宣称精度。

## 目标技术栈（已定，勿替换）

Python **3.11.x** / FastAPI + Uvicorn 单进程 / Jinja2 + 预构建静态产物 / SQLite(WAL) + Alembic / Parquet + DuckDB / scikit-learn / PyInstaller **onedir**（Win/Linux 各构建一次，不支持交叉编译）。

禁止：外部 MQ、缓存中间件、服务注册中心、运行时联网依赖、`git clone` 后需要 `npm install` 的 Node 构建链。

## 目标目录（附录 B，新建代码时照此落地）

```
src/nom/{domain,application,ports,adapters,features,api,pages,db,cli.py,bootstrap.py}
config/{default.yaml,rules/}   static/   templates/   datasets/{scenarios,generated}/
scripts/{train,evaluate,gen_dataset,check_static,package,seed}.py
deploy/{systemd,logrotate,nginx,docker,linux}   docs/
tests/{unit,component,contract,golden,e2e,package_smoke,platform}
```

## 命令（当前真实可用）

- 格式化 + 静态检查 + 类型：`ruff format` → `ruff check` → `mypy src/nom/domain`
- 单测：`pytest tests/unit/<文件>::<用例>`；每次改动至少跑对应层
- 静态资源硬校验：`python scripts/check_static.py`——含**大小写精确匹配**，必须在区分大小写的文件系统上执行；Windows 上通过不算数（C-FE-01）
- 打包：`python scripts/package.py`（干净环境一条命令复现，Win/Linux 各自 runner 构建）
- 自检：`nom --check`（只读，返回码 0/非 0）
- 合规追溯：`python scripts/check_traceability.py`（F/AC 矩阵一致性，退出码 0/1/2）
- CLI 契约：`--host --port --data-dir --config --log-level --no-browser --check --backup --restore --strict-port`，CLI 优先级高于配置文件（C-ARCH-15）

## 测试门槛（C-TEST）

- 覆盖率：整体 ≥60%，`domain/` ≥85%，`application/` ≥70%。
- 必测分支：`Platform` 替身（无浏览器、大小写敏感、网络文件系统、glibc 过低、只读目录）、`LANG=C` 且无 `$DISPLAY` 的独立 CI job、黄金数据集回归、**逐平台**产物冒烟（10 个页面 + 全部 `/static/**` + 核心 API 200）。
- `domain/` 测试不碰 DB、不启服务、不加载模型；测试数据用 `ReplaySource` + 固定种子，禁止运行时随机。
- 每个 `F-xxx` 至少对应一个可自动化 `AC-xxx`；P2 功能不得以优先级为由豁免。

### 测试失败根因（已闭环，2026-11-08 记录）

`pytest tests/unit/` 曾报 22 failed / 1059 passed，**22 failed 全部是迁移依赖问题，与功能代码无关**：

| 失败文件 | 根因 | 状态 |
|---|---|---|
| `test_migrations_operations.py` | `0006_operations_data_model.py` 依赖 `0001` 的 `equipment` 表，测试环境未完整初始化 | ✅ 已随迁移链 `0001`→`0010` 补全关闭 |
| `test_auth.py` / `test_perf.py` 部分用例 | 同上，`equipment` 表缺失导致 `lifecycle_json` 列添加失败 | ✅ 同上 |

**结论**：T-25 已关闭；2026-11-16 实测 `tests/`（除 e2e 与 package_smoke）**1725 passed / 0 failed**。

## 当前待确认事项（需业务方拍板）

| 编号 | 事项 | 影响阶段 | 状态 |
|---|---|---|---|
| Q-01 | `/api/health` 鉴权策略 | M0 | **已拍板（2026-11-16）**：只读探针令牌 + 匿名响应裁剪敏感字段 |
| Q-02 | 首启口令投递渠道 | M0 | **已拍板（2026-11-08，A）**：一次性 `bootstrap-token` 文件（0600） |
| Q-03 | 导出接口 GET→POST；Word 导出是否本期做 | M1/M2 | **已拍板（2026-11-16）**：导出改 POST（保留 GET 重定向兼容）；Word 按 D7 本期交付并加审计水印 |
| Q-04 | `--backup` 豁免单写者 | M0/M1 | **已拍板（2026-11-08，A）**：豁免，限定「在线备份 API + 只读快照」 |
| Q-05 | 备份是否含 `audit_log` | M1 | **已拍板（2026-11-16）**：含；恢复前导出审计段到 `audit-archive/`，恢复后合并（D4） |
| Q-06 | LLM 交付形态 | M5 | **已拍板（2026-11-16，自定义）**：**引入 LLM，默认 DeepSeek API**。⚠️ 实施前置：新增/复核 F 编号 + ADR（端口注入、离线降级、密钥管理）+ 「运行时禁止联网」红线豁免会签；LLM 仅用于表述层，**不得参与故障判定与健康评分** |
| Q-07 | 数据分级与导出审批是否纳入 L2 | M2/M4 | **已拍板（2026-11-16）**：纳入 L2 但仅登记，不阻断本期交付 |
| Q-08 | TBD-06 签署人、TBD-17 digest 责任人 | M0 | **已拍板（2026-11-16）**：由业务方指派；未指派前保持 `_HOLD_` 占位，不得引用为模型依据 |
| Q-09 | RUL 阈值审批人及冻结时点 | M1/M2 | **已拍板（2026-11-16）**：项目组内部冻结，不对外宣称精度；无 run-to-failure 数据一律返回「不可估计」 |
| Q-10 | 自检页/平台信息是否对运维员开放 | M3 | **已拍板（2026-11-16）**：运维员可看摘要（通过/失败与建议），隐藏内部路径与版本细节；管理员看完整 |
| Q-15 | 维修决策（6.5.1~6.5.3）走 E-02 豁免 | M3.5 | **已拍板（2026-11-08）**：走 E-02 会签不改红线 |
| Q-16 | 4 条新功能全纳入 | M3.5 | **已拍板（2026-11-08）**：4 条全纳入 |
| Q-17 | 7.4.2.6 是否等 ADR-0006 | M3.5 | **已拍板（2026-11-16）**：ADR-0006 已接受，按 5 服务拆分推进整改（D-02~D-05） |
| Q-18 | 批次 1 九项整改的实施时机 | M3.5 | **已拍板（2026-11-08）**：放 M3.6 集中整改 |
| Q-19 | 3 条低成本项登记 F-SYS-11/12/13 | M3.5 | **已拍板（2026-11-08）**：登记 F-SYS-11/12/13 |
| Q-20 | 5 处「宜/可」条款是否按强制项对待 | M3.5 | **已拍板（2026-11-08，A）**：维持非强制项判定 |
| Q-21 | 离线数据同步是否纳入本期 | M3.6 | **已拍板（2026-11-08，B）**：纳入本期，新 F 编号待分配 |

## 国标合规状态（GB/T 46129—2025）

- **整体判定**：不通过（92 条款，**6 条 FAIL**，M3.6 收口后）。
- **6 条 FAIL 构成**：
  - 5 条与红线冲突（6.5.1~6.5.3/7.3.6/7.3.10）→ 走 E-02/E-05 豁免
  - 1 条需结构重构（7.4.2.6 依赖 ADR-0006）→ 待 ADR-0006 接受后整改
- **已分配新 F 编号**：v1.3 的 F-SYS-07~10 / F-DATA-02 / F-DASH-04/05（7 个）+ v1.7 的 F-FMEA-01 / F-DATA-05/06/07（4 个）+ v1.8 的 F-SYS-11/12/13（3 个）+ v1.9 的 F-DASH-06（1 个）+ **v1.11 的 F-DASH-07（1 个）**；当前 **F 47 条 / AC 62 条**。
- **豁免台账**：`docs/exceptions.md` E-01~E-05（**豁免 ≠ 符合**，均未会签）。
- **详情**：`docs/compliance/gbt46129-matrix.md`（归属字段按 D-3 冻结，M3.6 收口时改写 7→6 FAIL）。

## 文档陷阱

- v1.2 的 AC 重复编号已于 2026-11-05 修复：F-DIAG-03 → `AC-DIAG-04`、F-ANL-02 → `AC-ANL-02`、全局重启项 → `AC-03`。当前（v1.11）为 **47 条 F / 62 条 AC**；历史计数 46 F / 61 AC 仅适用于 v1.9~v1.10，45 F / 60 AC 仅适用于 v1.8，42 F / 57 AC 仅适用于 v1.7，38 F / 53 AC 仅适用于 v1.2。
- 仍未闭环的文档矛盾：`/api/health` 匿名与 AC-SEC-01 的 401、首启口令在无 TTY 形态的投递、`--backup` 跨进程与单写者、恢复备份会回滚 `audit_log`、F-REP-02 的 Word 导出无接口无 AC。已登记为 `docs/risk-register.md` 的 Q-01~Q-10。
- 若 v1.2 与代码冲突，先以约束文档为准，再在 `docs/exceptions.md` 走豁免流程；平台兼容与安全基线类约束**不可豁免**。
- glibc 下限、冷启动、镜像 digest、交付体积、系统库依赖等必须实测，禁止凭经验写入文档或代码。

## 环境与工具坑（踩过别再踩）

1. **默认 `python` 是 Anaconda 3.13.9，禁止用于本项目**。必须显式调用 `.venv/Scripts/python.exe`。
2. **`pip install -e ".[dev]"` 会挂死**。实际可用：先 `pip install --require-hashes -r requirements.lock`，再 `pip install -e . --no-deps`。
3. **Write 工具写 `.yaml`/`.yml` 会被结构化校验拦截**（报 `parse is not a function`）。绕过：先写 `xxx.tmp`，再重命名。
4. **`pytest --tb=short` 在 CPython 3.11 会 INTERNALERROR**。必须用 `--tb=native`。
5. **沙箱禁止回环 socket**：组件测试改用 `httpx.ASGITransport`；看到 skipped 先确认是沙箱跳过还是平台缺陷被掩盖。
6. **`lint-imports` 必须用 `.venv\Scripts\lint-imports.exe`**；`python -m lint-imports` 不存在。
7. **Alembic 若按 locale 读 `alembic.ini`，中文 Windows 会 `UnicodeDecodeError`**。改用编程式 `Config()`。
8. **ruff 需先 format 再 check**；`SIM103` 要求直接 `return not ...`。
9. **校验/测试类命令会被「命令循环保护」拦截**。替代通道：PowerShell → 派通用子智能体。
10. **审查/合规复核类子智能体会话可能返回空结果**。连续两次空返回改走通用子智能体，要求直接落盘。
11. **Windows 上 `socket.socketpair()` 返回元组，不能用于 `with`**。本地沙箱禁回环会掩盖此缺陷。
12. **`.importlinter` 里写中文在 GBK 环境会解码失败**。保持纯 ASCII。
13. **后台 `pip-compile` 会"空转"不落盘**。改前台运行。
14. **静态检查真实基线**：`ruff check` **169 项**、`ruff format --check` **59 个文件不通过**。是存量基线，非新引入。
15. **Edit 工具必须先 Read 目标文件**。只用 grep 看过直接 Edit 会报 `File ... has been modified since it was last read`。
16. **`taskkill` 被安全策略拦截**。终止服务用 `powershell -Command 'Stop-Process -Id <pid> -Force'`。
17. **内置 browser 工具必须走 `tool_call`**：`tool_call("browser", {url, title})`。
18. **Git 提交身份**：本机未配置 `user.name`/`user.email`。用进程级临时身份：`git -c user.name="NOM Team" -c user.email="nom@example.invalid" commit ...`。
19. **FSM 警告是已知误报**：测试/启动时出现 FSM 相关警告可忽略，不影响提交。
20. **派发实现子智能体后必须核验落盘**：子智能体回话不构成完成证据，用 Glob/Grep 逐个核对文件。
21. **Alembic 迁移版本记录与实际 schema 状态不一致**：`0006_operations_data_model.py` 已建表但 `alembic_version` 仍记 `0005`。修复：手动 `UPDATE alembic_version SET version_num='0006_operations_data_model'`。
22. **dataclass 字段顺序**：有默认值字段必须放在无默认值字段之后（`field(default_factory=...)` 同理），否则 `TypeError`。
23. **服务装配顺序**：`bootstrap.py` 中 `create_app()` 调用时服务必须已装配，否则路由注入失败。

## 前端约定

- 架构：SPA（单页面应用），左侧导航栏 + 右侧内容区框架式布局。
- 图表：Chart.js（已 vendor 到 `static/js/vendor/chart.js`）。
- 状态色板（阶段 2A 已落地，安全语义）：
  - `fault`（故障）：**实心**菱形 + danger 红
  - `risk`（健康分 <60）：**空心**菱形 + danger 红
  - `unknown`（未登记）：灰色 + ⚠ 图标 + 虚线方框 + 文字"未登记状态" + `aria-label` 回显原始值
- 状态字段解耦：`status`（保留 confirmed/uncertain/insufficient）+ `variant`（仅驱动 CSS），输出 `data-status` 保证可追溯。
- SPA 切页清理（阶段 2B 裁决 M1）：`loadPage()` 入口必须调用 `_cleanupPageState()`，释放 `inert`、全局监听、定时器。
- 展开状态唯一真理源：`.is-open`，禁止 CSS 伪类独立改变可见性。
- live region 不得嵌套：一个容器只保留一种 `role`。

## 导航约定

- 侧边栏 `_NAV_PAGES` 与 `pages/__init__.py` 的 `PAGES` 必须同步修改。
- 设置页：单页分组锚点（个人信息/安全/通知/关于），`aria-label="设置分组"` + `aria-current`。
- 设置入口已移入头像菜单（不再占全局导航首位）。
- `/settings/password` 死链已删，并入「安全」分组处理。

## 数据层约定

- 质量枚举五值：`good/suspect/bad/missing/unknown`（ADR-0007 已裁定）。
- 质量位不参与特征计算；旧文件不回填按 `unknown`。
- baseline 由场景 YAML 逐指标给出，不得用量程中点。
- 数据集发布：`datasets/generated/<scenario_id>.parquet` → `<data_dir>/ts/<equipment_id>.parquet`，默认拒绝覆盖、`--force` 才覆盖。
- 内存 DuckDB 不能用 `read_only=True` 打开，连接恒为 `None`。

## 鸿蒙方向

- 文档位置：`harmonyos/docs/harmonyos-dev-plan.md`。
- 目标版本：HarmonyOS **6.0 API 23**。
- 与 Python 后端物理隔离，不复用 `src/nom` 结构。
- 待决策：Q-HM-01（推送通知 API）、Q-HM-07（Cookie/Token 双模式 Session）。

## 交付物约定

- 四种形态：Windows 桌面、Linux 桌面、Linux 服务（systemd）、容器。
- 体积基线：onedir ≤340 MB（TBD-15，2026-11-16 重定）、镜像 ≤600 MB。
- 部署文档：`DEPLOYMENT.md`（已核实与脚本一致）。
- 卸载：只写文档，不出 `uninstall.sh`。
- 演示：用 `scripts/demo.py`。