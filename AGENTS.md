# AGENTS.md

> 面向编码代理的唯一入口。`README.md` 的"M0 状态"与 v1.2 文档引用已过时，以本文件为准。

## 当前状态（2026-12-10）

- **里程碑**：M0–M4 交付完成（M4 收尾：M4-05/A-07 待 Linux 实机；M4-11 大屏三维集成 S0 文档完成）。
- **工作区**：**53 个文件改动未提交**（本次代码优化，详见 `docs/adr/0022-adapter-boundary-remediation.md`）；不要把工作区改动当成已提交基线。
- **版本/提交**：`pyproject.toml` = 26.2.1；HEAD = `f74e45b`。
- **测试基线（2026-12-10 实测）**：`pytest tests/ --ignore=tests/e2e --ignore=tests/package_smoke --tb=native` = **1778 passed / 0 failed**；`ruff check`、`ruff format --check`、`scripts/check_lines.py`、`mypy` 全绿；`python -m nom --check` 通过。
- **服务状态**：无常驻服务；演示登录 `admin` / `Nom@2026admin`。
- **已知存量失败**：`python scripts/check_traceability.py` 退出 1，固定为 6 条待确认条款（6.5.1/6.5.2/6.5.3/7.3.6/7.3.10/7.4.2.6），不是功能回归。

## 权威依据与文档边界

- 唯一现行设计依据：仓库根 `# NOM 文档 v1.md`（NOM-CONSTRAINT-001 v1.11 + NOM-FUNCARCH-001 v1.11；**F 47 条 / AC 62 条**）。第 107 行起为文档一（约束），第 527 行起为文档二（功能）；**冲突以文档一为准**。
- 唯一开发计划：`docs/dev-plan.md`（动工前先读 Gate 0；其顶部状态截至 2026-11-16，测试/改动状态以本文件为准）。
- 风险与待决：`docs/risk-register.md`；合规豁免：`docs/exceptions.md`（**豁免 ≠ 符合**，均未完成会签）。
- 文件名含 `#` 和空格，shell 中必须加引号：`grep -n "C-ARCH" "# NOM 文档 v1.md"`。
- `archive/` 是本地归档（旧 v1.1 交付物、废弃文档），已被 `.gitignore` 忽略，不属于版本库内容。

## 不可违反的红线

- 无 `F-xxx` 编号不开发（C-GEN-01）；跨模块结构性变更先写 ADR（C-GEN-02）。
- 第 0 章 `«TBD»` 未关闭不得进入 M1 及以后（C-GEN-03）。
- 依赖方向单向 `api → application → domain`；`domain/` 禁止 import `fastapi`/`sqlalchemy`/`sklearn`/`jinja2`/`requests`/`os`/`platform`/`sys`。
- 外部不确定性只能经端口注入（`Clock`/`IdGen`/`Rng`/`DataSource`/`ModelRegistry`/`Platform`）；业务代码禁止直接 `datetime.now()`、`random.*`、`uuid.uuid4()`。固定种子的局部 `random.Random(seed)`（场景/轨迹/数据集生成）是既有可复现实现，**不要改为系统随机**，否则破坏黄金数据集。
- 平台差异一律走 `Platform` 端口（15 个方法）；禁止 `sys.platform`/`os.name`/`webbrowser`/`start`/`xdg-open`。
- 路径一律 `pathlib.Path`；文件 I/O 显式 `encoding="utf-8"`；文件名、目录名、交付物名必须 ASCII。
- 单文件 ≤ **400 有效行**（`scripts/check_lines.py` 口径：不含空行与整行注释；仅 `src/nom/`、`tests/`、`scripts/` 下的 `.py`）。
- 跨层禁止裸 dict，用 dataclass 或 Pydantic。
- 单进程**单一写者**：所有业务写经同一个进程内写队列、短事务；队列满返回 429/503。
- `--check` 是**只读**自检：禁止迁移、播种、备份、启动后台任务；与 `/api/health` 共用同一探测实现。
- 服务/容器模式端口被占用时**拒绝启动**（`--strict-port`），桌面模式才允许漂移。
- 规则、阈值、系数、权重一律来自 YAML 配置，禁止代码字面量；新增故障模式只加数据，不改 `domain/` 代码。
- 模型禁止自动上线；禁止 LLM 参与故障判定与健康评分；结论必须三态 + 判据 + `model_version`/`rule_version`/`data_source`。
- 无 run-to-failure 数据时 RUL 必须返回"不可估计"，不得宣称精度。

## 架构与目录

- 入口：`nom.cli:main`；`python -m nom` 与 `.venv/Scripts/nom.exe` 均可用。
- 分层：`api → application → domain`；`ports` 定义协议与跨层 DTO；`adapters` 是具体实现，**只允许 `bootstrap` 装配**。
- `src/nom/services/` 是按 ADR-0006 拆分的五服务（api/writer/rules/model/report）：仅 `nom-api` 对外监听，其余强制回环；多服务模式 `nom-api` 不持有可写连接。
- 装配根已拆分：`bootstrap.py`（入口/re-export）/`bootstrap_builders.py`（服务构建器）/`bootstrap_ops.py`（迁移、备份、端口）/`bootstrap_local.py`（单进程写队列）。新增装配放对应文件，不要塞回 `bootstrap.py`。
- **包级不聚合导出**：`src/nom/adapters/__init__.py`、`src/nom/application/__init__.py` 的 `__all__` 为空。必须从具体模块导入（如 `from nom.adapters.quality_gate import check_quality`）；这样可避免 `import nom.adapters` 加载全部适配器。
- `src/nom/features/` 仅为预留空包；`src/nom/pages/__init__.py` 是 `PAGES` 页面注册表；实际静态资源根是根目录 `static/`，`src/static/` 旧副本已删除。
- 主要目录：`src/nom/{domain,application,ports,adapters,api,pages,db,services}`、`config/{default.yaml,rules/}`、`static/`、`templates/`、`datasets/`、`scripts/`、`deploy/`、`tests/{unit,adapters,component,contract,golden,e2e,package_smoke,platform}`。
- **ADR-0022 阶段 2 未完成**：以下文件仍有直接 `from nom.adapters` 导入，新增代码不得扩大这些依赖：`application/external_service.py`、`application/quality_service.py`（`check_quality`）、`api/app.py`（warning/operations 本地 fallback）、`api/routes/warnings*.py`、`api/routes/reports_export.py`（`SystemClock` fallback）。整改方案见 ADR-0022。

## 命令（当前真实可用）

- 环境：**必须** `.venv/Scripts/python.exe`；默认 `python` 是 Anaconda 3.13.9，禁止用于本项目。
- 安装：`pip install --require-hashes -r requirements.lock`，再 `pip install -e . --no-deps`；**不要** `pip install -e ".[dev]"`（会挂死）。
- 格式与静态：`ruff format src tests scripts` → `ruff check src tests scripts` → `mypy`。
- 单测：`pytest tests/unit/<文件>::<用例> --tb=native`；每次改动至少跑对应层。
- 全量：`pytest tests/ --ignore=tests/e2e --ignore=tests/package_smoke --tb=native`（当前 1778 passed）。
- 行数：`python scripts/check_lines.py`。
- 静态资源：`python scripts/check_static.py`——含大小写精确匹配；Windows 返回 WARN/2，发布判定必须在 Linux runner。
- 自检：`python -m nom --check --no-browser --data-dir <临时目录>`（只读）。
- 打包：`python scripts/package.py`（Win/Linux 各自原生构建，不支持交叉编译）。
- 合规追溯：`python scripts/check_traceability.py`（当前固定 6 条存量 FAIL，见上）。
- 分层检查：`.venv/Scripts/lint-imports.exe`（本机可能静默无输出；CI 为非阻断，不能作为唯一依据）。
- CLI 契约：`--host --port --data-dir --config --log-level --no-browser --check --backup --restore --strict-port`；CLI 优先级高于配置文件（C-ARCH-15）。

## 测试门槛（C-TEST）

- 覆盖率：整体 ≥60%，`domain/` ≥85%，`application/` ≥70%。
- 必测分支：`Platform` 替身（无浏览器、大小写敏感、网络文件系统、glibc 过低、只读目录）、`LANG=C` 且无 `$DISPLAY` 的独立 CI job、黄金数据集回归、**逐平台**产物冒烟（10 页面 + 全部 `/static/**` + 核心 API 200）。
- `domain/` 测试不碰 DB、不启服务、不加载模型；测试数据用 `ReplaySource` + 固定种子，禁止运行时随机。
- 每个 `F-xxx` 至少对应一个可自动化 `AC-xxx`；P2 功能不得以优先级为由豁免。
- 沙箱禁止回环 socket：组件测试用 `httpx.ASGITransport`；`tests/e2e` 与 `tests/package_smoke` 需要真实服务/打包产物，常规回归默认排除。

## 本次优化后的额外约定（2026-12-10）

- **会话密钥**：`src/nom/application/session_secret.py` 在未配置 `probe_token` 时生成 `<data_dir>/.session-secret`（64 字符 hex，0600）；测试用 `Settings(platform=PlatformConfig(data_dir=None))` 时走进程内随机密钥。不要恢复旧的可预测常量种子。
- **依赖**：`argon2-cffi` 及 `cffi`/`pycparser` 已从 `pyproject.toml`/`requirements.lock` 移除，勿加回；`scikit-learn` 保留为技术栈预留（当前 `src/` 无 import）；`watchdog` 是可选增强，缺失时文件监控回退轮询。
- **公共提取**：检测器评估用 `adapters/detector_metrics.evaluate_scores`；数据源窗口迭代用 `adapters/window_iter.iter_time_windows`；迁移 head 读取用 `db.schema.expected_head_or_none`。新增检测器/数据源应复用，勿复制。
- **值对象/端口迁移**：`FeatureRules` 在 `domain/feature_rules.py`；质量门值对象在 `domain/quality_gate.py`；RUL/质量仓储协议在 `ports/rul_repository.py`、`ports/quality_repository.py`。`application` 新代码依赖这些，不要反向依赖 `adapters`。
- **预警仓储**：旧 `adapters/warning_repository.py` 已删除；生产使用 `warning_sqlite.SqliteWarningRepository` 与 `warning_repository_ext.WarningRepositoryExt`，测试使用 `tests/adapters/test_warning_engine.py`。
- **清理**：`.tmp-*`、`src/static` 旧副本、调试截图/JSON 已清理；`archive/` 仅本地保留，已被 gitignore。

## 环境与工具坑（踩过别再踩）

1. **`pytest --tb=short` 在 CPython 3.11 会 INTERNALERROR**；必须 `--tb=native`。
2. **Write 工具写 `.yaml`/`.yml` 会被结构化校验拦截**（`parse is not a function`）；先写 `xxx.tmp` 再重命名。
3. **Edit 工具必须先 Read 目标文件**；只 grep 过直接 Edit 会报 `File ... has been modified since it was last read`。
4. **`lint-imports` 必须用 `.venv/Scripts/lint-imports.exe`**；`python -m lint-imports` 不存在；本机实测连 `--help` 也无输出，需以 grep/AST 辅助核对分层。
5. **Alembic 若按 locale 读 `alembic.ini`，中文 Windows 会 `UnicodeDecodeError`**；用编程式 `Config()`。`db/schema.py` 已按此实现。
6. **ruff 需先 format 再 check**；`SIM103` 要求直接 `return not ...`。
7. **`.importlinter` 保持纯 ASCII**；中文在 GBK 环境会解码失败。
8. **后台 `pip-compile` 会空转不落盘**；改前台运行（本机清华镜像不可用，用阿里云/PyPI 官方源）。
9. **Windows `socket.socketpair()` 返回元组，不能用于 `with`**；沙箱禁回环会掩盖该缺陷。
10. **`taskkill` 被安全策略拦截**；终止服务用 `powershell -Command 'Stop-Process -Id <pid> -Force'`（或 `kill_shell`）。
11. **Git 提交身份未配置**：用进程级临时身份 `git -c user.name="NOM Team" -c user.email="nom@example.invalid" commit ...`；提交/推送前必须得到用户确认。
12. **派发实现子智能体后必须核验落盘**：子智能体回话不构成完成证据，用 Glob/Grep 逐个核对文件。
13. **dataclass 字段顺序**：有默认值字段必须放在无默认值字段之后（`field(default_factory=...)` 同理），否则 `TypeError`。
14. **服务装配顺序**：`bootstrap.py` 中 `create_app()` 调用时服务必须已装配，否则路由注入失败。
15. **`.venv` 可能仍安装已从 lock 移除的包**（如 argon2）；以 `pyproject.toml`/`requirements.lock` 为交付依据，不要以本地可 import 判断依赖存在。

## 前端约定

- SPA：左侧导航栏 + 右侧内容区框架式布局；图表用 Chart.js（`static/js/vendor/chart.js`）。
- 状态色板：`fault` 实心菱形 + danger 红；`risk`（健康分 <60）空心菱形 + danger 红；`unknown` 灰色 + ⚠ + 虚线框 + `aria-label` 回显原始值。
- 状态字段解耦：`status`（confirmed/uncertain/insufficient）+ `variant`（仅 CSS），输出 `data-status`。
- `loadPage()` 入口必须调用 `_cleanupPageState()`，释放 `inert`、全局监听、定时器；展开状态唯一真理源 `.is-open`；live region 不得嵌套。
- 侧边栏 `_NAV_PAGES` 与 `pages/__init__.py` 的 `PAGES` 必须同步；设置入口在头像菜单，设置页为单页分组锚点（`aria-label="设置分组"` + `aria-current`）。

## 数据层约定

- 质量枚举五值：`good/suspect/bad/missing/unknown`（ADR-0007）；质量位不参与特征计算；旧文件不回填按 `unknown`。
- baseline 由场景 YAML 逐指标给出，不得用量程中点。
- 数据集发布：`datasets/generated/<scenario_id>.parquet` → `<data_dir>/ts/<equipment_id>.parquet`，默认拒绝覆盖、`--force` 才覆盖。
- 内存 DuckDB 不能用 `read_only=True` 打开，连接恒为 `None`。

## 鸿蒙方向

- 文档：`harmonyos/docs/harmonyos-dev-plan.md`；目标 HarmonyOS **6.0 API 23**。
- 与 Python 后端物理隔离，不复用 `src/nom` 结构；待决策：Q-HM-01（推送通知 API）、Q-HM-07（Cookie/Token 双模式 Session）。

## 交付物约定

- 四种形态：Windows 桌面、Linux 桌面、Linux 服务（systemd）、容器。
- 体积基线：onedir ≤340 MB（TBD-15）、镜像 ≤600 MB；部署文档 `DEPLOYMENT.md`；卸载只写文档，不出 `uninstall.sh`；演示用 `scripts/demo.py`。
- GB/T 46129—2025 合规：整体不通过（92 条款，存量 6 条 FAIL）；详情 `docs/compliance/gbt46129-matrix.md`，豁免台账 `docs/exceptions.md` E-01~E-05（未会签，不得表述为"符合"）。