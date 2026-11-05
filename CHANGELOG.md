# 变更日志

本文件记录本仓库每个里程碑的对外可见变更与**已知限制**（C-DOC-03）。
格式参考 Keep a Changelog，版本号遵循语义化版本；里程碑与版本的对应关系见下。

| 版本 | 里程碑 | 说明 |
|---|---|---|
| 0.1.0 | M0 | 骨架与工具链（可启动、可自检、可构建的空壳） |
| 0.2.0 | M1 | 领域骨架（设备模型、故障分类法、规则引擎、仿真数据集） |
| 0.3.0 | M2 | 闭环链路（数据源、检测、健康、RUL、预警、报告） |
| 0.4.0 | M3 | 界面（10 个页面、认证与会话、E2E） |
| 1.0.0 | M4 | 交付（四形态产物、部署件、分平台文档、逐平台冒烟） |

> 本系统只做辅助决策：不生成任何可直接下发的生产控制指令；涉及安全级系统、联锁、保护定值的操作必须由持证人员按正式规程执行并经人工复核。

---

## [0.1.0] — 2026-11-05 — M0 骨架与工具链

### 新增

- **工程基线**：`pyproject.toml`（Python `>=3.11,<3.12`）、`requirements.lock`（含 hash，C-DEP-02/03）、ruff / mypy / import-linter 三层静态检查配置。
- **分层契约**：`.importlinter` 固化 `api → application → domain` 单向依赖，`adapters` 仅允许被 `bootstrap.py` 装配（C-ARCH-01/02/05）。
- **配置体系**：`config/default.yaml` → `local.yaml` → `NOM_*` 环境变量 → CLI 的优先级链；`${DATA_DIR}` 展开；启动前校验；11 个 CLI 参数（C-ARCH-15）。
- **Platform 端口**：15 个方法的端口定义，Windows / Linux 两份实现与 `FakePlatform` 替身（C-ARCH-13）。
- **观测基线**：JSON 结构化日志、`request_id` 透传、统一响应信封、全局异常处理、`/metrics`、`GET /api/health`（C-OBS-01~07、C-API-02）。
- **健康自检**：`self_check` 纯探测共 11 项；`nom --check` 与服务端 `/api/health` 共用同一实现；`--check` 严格只读（C-ARCH-16、C-OBS-07）。
- **数据基座**：Alembic 基线迁移 `0001_baseline`；SQLite WAL / `busy_timeout` / `foreign_keys`；迁移前自动备份；备份保留策略；禁止 `create_all` 建生产表（C-DATA-08~11）。
- **并发模型**：单进程单写者队列 + 有界背压（队列满返回 429）（C-ARCH-19）。
- **静态资源校验**：`scripts/check_static.py` 大小写精确匹配校验（C-FE-01）；Windows 上返回 2 表示"无法判定"。
- **CI**：5 个 job —— lint/test（Windows、Linux）、无头 `LANG=C`、静态资源、依赖审计（C-TEST-06/11）。
- **测试**：121 个用例通过（单元、Platform 替身分支、组件），无跳过。

### 修复（M0 评审）

- 修复 Windows 上 `socket.socketpair()` 返回元组、不支持上下文管理导致的**测试收集期崩溃**；该缺陷此前被沙箱的跳过分支掩盖，会导致 CI 的 `windows-latest` 直接失败。
- 实现**桌面模式端口漂移**与严格模式拒绝启动，并补两条测试（C-ARCH-20）。
- 启动链路在数据目录位于**网络文件系统**时拒绝启动，不再只报告告警（C-DATA-16）。
- 区分"数据库版本高于程序"与"存在待执行迁移"：前者拒绝启动并提示恢复备份（C-DATA-09）。
- `--backup` 对目标不可写、锁冲突等错误**受控退出**，不再抛出未处理异常（ADR-0001）。
- import-linter 增补 `os/platform/sys` 禁令、`nom.ports` 来源模块与 bootstrap 反向依赖契约（C-ARCH-01/02）。
- 新增 `scripts/check_lines.py`（单文件 ≤400 有效行）并接入 CI（C-ARCH-08）。
- 版本号统一为**包元数据单一来源**，移除 `config/default.yaml` 中的重复版本（原为 `1.2.0`，与包版本 `0.1.0` 漂移）。
- 无头 CI job 纳入组件测试（C-TEST-11）。

### 已知限制

1. **`assets` / `models` 自检项为信息项**：静态产物与模型注册表分别在 M3、M2 交付，当前不阻塞启动。
2. **`--restore` 未实现**：恢复涉及审计表回滚与跨进程写，待 Q-04 定案后于 M2 交付；当前仅提供 `--backup`。
3. **认证与会话未实现**：`/api/health` 当前按 Q-01 决议提供匿名裁剪 + 只读探针令牌；其余接口与登录在 M3 交付。首启口令按 Q-02 决议（一次性 `bootstrap-token` 文件）实现于 M3。
4. **无前端页面**：`pages/`、`templates/`、`static/` 为占位，10 个页面在 M3 交付。
5. **未打包**：PyInstaller onedir 与四形态产物在 M4 交付。
6. **组件测试依赖套接字能力探测**：`tests/component/test_api.py` 在模块级探测本机是否允许 `socket.socketpair()`；禁止套接字的环境会整体跳过该文件。跳过属环境限制，不是用例失败，但 CI 必须确保该文件被实际执行。
7. **Windows 静态资源校验不可判定**：`check_static.py` 在大小写不敏感文件系统上返回退出码 2，必须在 Linux runner 执行（C-FE-01）。
8. **`--check` 端口探测语义**：服务运行期端口必被自身占用，仅 `--check` 传入 `include_port=True`；容器 healthcheck 自锁问题（T-02）需在 M4 前按所选方案回归。
9. **备份 manifest 未实现**：`--backup` 只产出备份文件本体；sha256/来源版本/保留策略等 manifest 与恢复流程一并延后至 M2（ADR-0001）。
10. **占位依赖**：`jinja2`、`duckdb`、`pyarrow`、`scikit-learn`、`argon2-cffi` 已在运行时依赖与 hash 锁中，但 M0 代码尚未引用；按打包基线保留，避免 M2/M3 再改锁。
11. **占位模型与配置**：`db/base.py` 的 `Base` 尚无表继承；`auth.bootstrap_admin` 尚无消费者（M1/M3 接入，ADR-0003）。
12. **匿名健康检查暴露检查项名称**：匿名响应只裁掉 `detail` 与路径/容量字段，检查项名称（如 `fs_type`、`disk_space`）仍可见；是否进一步收敛需安全负责人确认（评审项 U4）。

### 决策记录

- Q-01 `/api/health` 鉴权：见 `docs/adr/0002-health-probe-auth.md`
- Q-02 首启口令投递：见 `docs/adr/0003-first-boot-credential.md`
- Q-05 `--backup` 跨进程：见 `docs/adr/0001-backup-cross-process.md`