# AGENTS.md

## 仓库现状（先看这条）

- 当前是**设计文档 + M0 代码**的混合仓库：根目录两份 Markdown 设计文档、`docs/`（风险登记册、开发计划、ADR）、`src/nom/`（M0 骨架）、`tests/`、`scripts/`、`.github/workflows/ci.yml`。已 `git init` 并按模块提交，未推远端。
- M0 已完成：依赖锁、三层静态检查、`Platform` 15 方法双实现 + `FakePlatform`、`--check` 只读自检、`/api/health`、Alembic 基线、写队列骨架、CI matrix。M1 起在 `src/nom/domain/` 落领域模型。
- 开工前先读 `docs/dev-plan.md` 的 **Gate 0**（Q-01/02/05 已拍板，决议见 `docs/adr/`）与 `docs/risk-register.md` 的致命/高风险项。
- 不要假设 M1 及以后的能力（领域模型、规则引擎、检测/健康/RUL、页面、打包）已存在；新增实现按本文「目标目录」落地，未定义模块先补 `F-xxx` + ADR（C-GEN-01/02）。

## 文档权威性

- **唯一现行依据**：`# NOM 文档 v1.md`（NOM-CONSTRAINT-001 v1.2 + NOM-FUNCARCH-001 v1.2，两份文档合一）。
  - 文档一（第 46 行起）= 约束即"规矩"；文档二（第 460 行起）= 功能与架构即"内容"。**冲突时以文档一为准**。
- `两份可直接纳入仓库的文档.md` 是 **v1.0，已废弃**（文件头有 Superseded 声明），仅历史归档；**不得**据其实现，也不得引用其 `%APPDATA%`、Windows-only 打包、旧编号等假设。
- 主文档文件名以 `#` 开头且含空格，shell 中**必须加引号**：`grep -n "C-ARCH" "# NOM 文档 v1.md"`。

## 不可违反的红线（改动前先核对编号）

- 无 `F-xxx` 编号不开发（C-GEN-01）；跨模块结构性变更先写 ADR（C-GEN-02）。
- 第 0 章 `«TBD»` 未关闭不得进入 M1 及以后（C-GEN-03）；逾期默认值见该表，不得自行发挥。
- 依赖方向单向 `api → application → domain`；`domain/` 禁止 import `fastapi`/`sqlalchemy`/`sklearn`/`jinja2`/`requests`/`os`/`platform`；`adapters/` 只允许被 `bootstrap.py` 装配（C-ARCH-01/02/05）。
- 外部不确定性只能经端口注入（`Clock`/`IdGen`/`Rng`/`DataSource`/`ModelRegistry`/`Platform`）；业务代码禁止直接 `datetime.now()`、`random.*`、`uuid.uuid4()`（C-ARCH-04）。
- 平台差异一律走 `Platform` 端口（15 个方法，见架构文档 2.4）；禁止 `sys.platform` / `os.name` / `webbrowser` / `start` / `xdg-open` 出现在业务代码（C-ARCH-13、C-CODE-11）。
- 路径一律 `pathlib.Path`；文件 I/O 显式 `encoding="utf-8"`；文件名、目录名、交付物名必须 ASCII（C-CODE-12、C-DATA-17/18/19）。
- 单文件 ≤ **400 行**（不含注释与空行）；跨层禁止裸 dict，用 dataclass 或 Pydantic（C-ARCH-08/03）。
- 单进程**单一写者**：所有业务写经同一个进程内写队列、短事务；队列满返回 429/503，禁止多线程各开写事务（C-ARCH-19）。
- `--check` 是**只读**自检：禁止迁移、播种、备份、启动后台任务；与 `/api/health` 共用同一探测实现（C-ARCH-16、C-OBS-07）。
- 服务/容器模式端口被占用时**拒绝启动**（`--strict-port`），桌面模式才允许漂移（C-ARCH-20）。
- 规则、阈值、系数、权重一律来自 YAML 配置，禁止代码字面量；新增故障模式只加数据，不改 `domain/` 代码（C-DOM-03/05/09）。
- 模型禁止自动上线；禁止 LLM 参与故障判定与健康评分；结论必须三态（判定/不确定/数据不足）+ 判据 + `model_version`/`rule_version`/`data_source`（C-AI-06/09/10/12，C-DATA-02）。
- 无 run-to-failure 数据时 RUL 必须返回"不可估计"，不得宣称精度（TBD-18）。

## 目标技术栈（已定，勿替换）

Python **3.11.x**（只锁 3.11，不做多版本矩阵）/ FastAPI + Uvicorn 单进程 / Jinja2 + 预构建静态产物 / SQLite(WAL) + Alembic / Parquet + DuckDB / scikit-learn / PyInstaller **onedir**（Windows、Linux 各构建一次，不支持交叉编译）。

禁止：外部 MQ、缓存中间件、服务注册中心、运行时联网依赖、`git clone` 后需要 `npm install` 的 Node 构建链。

Linux 产物的构建基线是 **glibc ≤ 2.28**（`manylinux_2_28` 或 `rockylinux:8`）；Ubuntu 20.04（glibc 2.31）只能用于运行验证，**不能**用于基线构建。

## 目标目录（附录 B，新建代码时照此落地）

```
src/nom/{domain,application,ports,adapters,features,api,pages,db,cli.py,bootstrap.py}
config/{default.yaml,rules/}   static/   templates/   datasets/{scenarios,generated}/
scripts/{train,evaluate,gen_dataset,check_static,package,seed}.py
deploy/{systemd,logrotate,nginx,docker,linux}   docs/
tests/{unit,component,contract,golden,e2e,package_smoke,platform}
```

`tests/platform/` 专放 `FakePlatform` 分支测试；`deploy/` 是交付物的一部分，不是可选项。

## 命令（文档规定；当前尚未落地，落地后按此执行）

- 格式化 + 静态检查 + 类型：`ruff format` → `ruff check` → `mypy src/nom/domain`（C-CODE-01/02）
- 单测：`pytest tests/unit/<文件>::<用例>`；每次改动至少跑对应层
- 静态资源硬校验：`python scripts/check_static.py`——含**大小写精确匹配**，必须在区分大小写的文件系统上执行；Windows 上通过不算数（C-FE-01）
- 打包：`python scripts/package.py`（干净环境一条命令复现，Win/Linux 各自 runner 构建）
- 自检：`nom --check`（只读，返回码 0/非 0）
- CLI 契约：`--host --port --data-dir --config --log-level --no-browser --check --backup --restore --strict-port`，CLI 优先级高于配置文件（C-ARCH-15）

首次实现后，把真实可用的命令与顺序补回本节，并删掉"尚未落地"的说明。

## 测试门槛（C-TEST）

- 覆盖率：整体 ≥60%，`domain/` ≥85%，`application/` ≥70%。
- 必测分支：`Platform` 替身（无浏览器、大小写敏感、网络文件系统、glibc 过低、只读目录）、`LANG=C` 且无 `$DISPLAY` 的独立 CI job、黄金数据集回归、**逐平台**产物冒烟（10 个页面 + 全部 `/static/**` + 核心 API 200）。
- `domain/` 测试不碰 DB、不启服务、不加载模型；测试数据用 `ReplaySource` + 固定种子，禁止运行时随机。
- 每个 `F-xxx` 至少对应一个可自动化 `AC-xxx`；P2 功能不得以优先级为由豁免。

## 文档陷阱

- v1.2 的 AC 重复编号**已于 2026-11-05 修复**：F-DIAG-03 → `AC-DIAG-04`、F-ANL-02 → `AC-ANL-02`、全局重启项 → `AC-03`；当前为 44 条记录 / 41 个唯一编号。引用时仍建议用「功能编号 + 内容」消歧，不要依赖编号顺序。
- 仍未闭环的文档矛盾（不得自行"顺手改"）：`/api/health` 匿名与 AC-SEC-01 的 401、首启口令在无 TTY 形态的投递、`--backup` 跨进程与单写者、恢复备份会回滚 `audit_log`、F-REP-02 的 Word 导出无接口无 AC。这些已登记为 `docs/risk-register.md` 的 Q-01~Q-10，须业务方决策。
- 若 v1.2 与代码冲突，先以约束文档为准，再在 `docs/exceptions.md` 走豁免流程；平台兼容与安全基线类约束**不可豁免**（第 17 章）。
- glibc 下限、冷启动、镜像 digest、交付体积、系统库依赖等必须实测（附录 D），禁止凭经验写入文档或代码。
- 面向用户文案、注释、文档用中文；标识符、文件名、日志字段、交付物名用 ASCII。