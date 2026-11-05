# NOM — 核电智能运维平台

离线、单机、单进程部署的核电设备智能运维与辅助决策系统。本仓库当前处于 **M0（骨架与工具链）** 阶段。

> 本系统只做**辅助决策**：不生成任何可直接下发的生产控制指令；涉及安全级系统、联锁、保护定值的操作必须由持证人员按正式规程执行并经人工复核。

## 权威依据

- 唯一现行设计依据：仓库根目录 `# NOM 文档 v1.md`（NOM-CONSTRAINT-001 v1.2 + NOM-FUNCARCH-001 v1.2）
- 风险与待决事项：`docs/risk-register.md`
- 开发计划与闸门：`docs/dev-plan.md`（**动工前先读 Gate 0**）
- 工程约定：`AGENTS.md`

`两份可直接纳入仓库的文档.md` 为 v1.0 废弃版本，仅供历史归档，**不得据其实现**。

## 环境要求

| 项 | 要求 |
|---|---|
| Python | **3.11.x**（`>=3.11,<3.12`，不做多版本矩阵） |
| 打包解释器 | Windows：CPython 3.11.x 64 位；Linux：CPython 3.11.x |
| Linux 构建基线 | glibc **≤ 2.28**（`manylinux_2_28` 或 `rockylinux:8`）；Ubuntu 20.04 仅作运行验证 |
| 运行时 | 单进程，无外部 MQ / 缓存 / 服务注册中心 / 联网依赖 |

## 开发快速开始

```bash
# 1. 使用 Python 3.11 创建虚拟环境
py -3.11 -m venv .venv
.venv/Scripts/activate        # Windows
# source .venv/bin/activate   # Linux

# 2. 安装（按 hash 锁安装，C-DEP-02；避免 `pip install -e ".[dev]"` 的长时间解析）
pip install --require-hashes -r requirements.lock
pip install -e . --no-deps

# 3. 质量基线
ruff format --check src tests scripts
ruff check src tests scripts
mypy
lint-imports

# 4. 测试
pytest -q

# 5. 静态资源大小写精确校验（须在大小写敏感文件系统上执行；C-FE-01）
python scripts/check_static.py
```

可复现安装（M0 交付要求，C-DEP-02）：

```bash
pip install --require-hashes -r requirements.lock
```

## 命令行契约

```text
nom --host --port --data-dir --config --log-level --no-browser
    --check --backup --restore --strict-port
```

CLI 参数优先级高于配置文件（C-ARCH-15）。`--check` 为**严格只读**自检，与 `GET /api/health` 共用同一探测实现（C-ARCH-16、C-OBS-07）。

## 目录

```text
src/nom/{domain,application,ports,adapters,features,api,pages,db}
config/{default.yaml,rules/}   static/   templates/   datasets/
scripts/    deploy/{systemd,logrotate,nginx,docker,linux}
docs/       tests/{unit,component,contract,golden,e2e,package_smoke,platform}
```

> `templates/`、`static/{css,js,vendor}`、`datasets/{scenarios,generated}`、`deploy/*`、`tests/{contract,golden,e2e,package_smoke}` 当前是**占位空目录**（git 不跟踪空目录），对应内容分别在 M1–M4 交付。

## 状态

M0（骨架与工具链）已完成并进入阶段审查。已落地：

| 能力 | 说明 |
|---|---|
| 依赖与工具链 | Python 3.11、hash 锁、ruff / mypy / import-linter 三个分层契约、CI matrix（Win/Linux/无头/静态/审计） |
| 配置体系 | `default.yaml` → `local.yaml` → `NOM_*` 环境变量 → CLI；`${DATA_DIR}` 展开；启动前校验 |
| CLI | 文档规定的 11 个参数；`--check` 只读自检；`--backup` 在线备份；`--restore` 待 M2（Q-04） |
| Platform 端口 | 15 个方法；Windows / Linux 实现；`FakePlatform` 七个分支 |
| 观测 | JSON 结构化日志、`request_id` 透传、统一信封、全局异常、`/metrics`、`GET /api/health` |
| 数据基座 | Alembic 基线迁移、SQLite WAL / busy_timeout / foreign_keys、迁移前自动备份、保留策略 |
| 并发 | 单写者写队列 + 有界背压（队列满 429） |
| 静态资源 | `scripts/check_static.py` 大小写精确校验（Windows 返回 2：无法判定） |

已知限制：`assets` / `models` 自检项在 M2/M3 交付前是信息项（不阻塞启动）；HTTP 组件测试在禁止回环套接字的沙箱中自动 skip。各里程碑进度见 `CHANGELOG.md`（C-DOC-03）。