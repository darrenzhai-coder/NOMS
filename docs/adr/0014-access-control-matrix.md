# ADR-0014：角色权限矩阵与路由级访问控制

| 项 | 内容 |
|---|---|
| 状态 | 已接受（Q-10 待用户确认） |
| 日期 | 2026-11-10 |
| 决策人 | 技术负责人 |
| 关联 | C-GEN-01、C-GEN-02、C-ARCH-01、C-ARCH-19、F-SYS-07、AC-SYS-05、Q-10、GB/T 46129—2025 7.1.3/7.5.8/9.1.2 |

## 背景

`domain/auth.py` 的 `User.role` 目前只是自由字符串（`admin`），系统没有权限判定：
- 页面路由对未登录请求一律渲染 guest 页面；
- 业务 API 全部匿名可访问；
- 越权请求没有统一 403 语义，也没有审计。

GB/T 46129—2025 7.1.3 要求访问控制、7.5.8 要求权限分级、9.1.2 要求安全审计可追溯。主文档已登记 `F-SYS-07 / AC-SYS-05`，但实现缺失。若不决策，新增路由会继续默认匿名，最小权限与审计追溯均无法证明。

Q-10（自检页/平台信息是否对运维员开放）仍未拍板。本 ADR 采用**最小权限的安全默认**（运维员只读可访问自检与平台信息，写操作仅管理员），并明确标注为**待用户确认**，不得视为已拍板。

## 决策

**在领域层定义角色枚举与权限矩阵，在 API 层以集中式中间件按“方法 + 路径”做路由级校验；未匹配的写路由一律拒绝（fail-closed）。**

### 1. 角色与权限

| 角色 | 权限 |
|---|---|
| `admin` | 全部权限（含配置变更、用户管理、备份/恢复、审计查询） |
| `operator` | 只读页面与数据、自检/平台信息只读、预警确认/静默/解决/反馈、运维记录写入、导出 |
| `viewer` | 只读页面与数据 |
| 未知角色 | 仅 `AUTHENTICATED`（会话自检、登出、改密），不授予任何业务读权限 |

- `role` 字段仍保持字符串存储（Alembic 无需迁移），由 `parse_role()` 归一化；未知值映射为 `UNKNOWN`，**不自动升级为 viewer**。
- 权限项：`AUTHENTICATED`、`PAGE_VIEW`、`DATA_READ`、`SELF_CHECK_READ`、`EXPORT`、`WARNING_WRITE`、`OPERATIONS_WRITE`、`CONFIG_WRITE`、`USER_MANAGE`、`BACKUP_RESTORE`、`AUDIT_READ`、`DENIED`。
- `DENIED` 不授予任何角色，用于未映射的写路由，保证默认拒绝。

### 2. 权限矩阵的存放位置

**选择：领域层代码常量表（`src/nom/domain/authz.py`）**，不采用 `config/` 下的 YAML。

理由：
1. 权限矩阵属于安全关键逻辑，放在配置文件里意味着运行期可被数据文件改变，需额外引入校验、签名与加载失败处理，反而扩大攻击面；
2. 矩阵必须被单元测试直接断言，代码常量表便于类型检查与编译期覆盖；
3. 修改权限矩阵属于跨模块结构性变更，本应走 ADR（C-GEN-02），固化在代码中可强制评审；
4. 现有 `config/default.yaml` 由非安全模块共享，混入权限矩阵会模糊“配置错误”与“授权错误”的边界。

### 3. 路由级校验方式

**选择：集中式 RBAC 中间件（`src/nom/api/security.py`）+ 纯函数路由策略表**，不在每个端点逐个加 `Depends`。

理由：现有 10 个页面与 40+ API 端点分散在 20 余个路由工厂中，逐端点挂依赖遗漏概率高；集中式策略表可按“默认拒绝”统一覆盖，新增路由天然受控，便于审计与测试。

行为：
- 未认证：API 返回 401 JSON 信封；受保护页面 302 到 `/login?next=...`；
- 已认证但越权：返回 403，并写审计（`access_denied`）；
- 豁免：`/login`、`/api/health`（ADR-0002 语义）、`/metrics`（探针只读）、`/static/**`、`/api/auth/login`；
- 会话自服务（`/api/auth/session|logout|password`）只要求 `AUTHENTICATED`；
- 页面：`/self-check` 需 `SELF_CHECK_READ`；其余已登记页面需 `PAGE_VIEW`；`/settings` 当前无真实配置写接口，页面本身按 `PAGE_VIEW` 放行，未来配置写 API 必须映射 `CONFIG_WRITE`；
- API：`GET/HEAD` 默认 `DATA_READ`（`/api/self-check` 为 `SELF_CHECK_READ`）；预警写操作映射 `WARNING_WRITE`；`POST /api/operations` 映射 `OPERATIONS_WRITE`；`POST /api/rules/reload`、`POST /api/perf/freeze` 映射 `CONFIG_WRITE`；`/api/rtm/evidence-package*` 映射 `EXPORT`；只读计算类 POST（因果推理、诊断定位、容量校验、质量检查、外部只读查询）映射 `DATA_READ`；其余写方法映射 `DENIED`。

### 4. Q-10 的安全默认

- `operator` 与 `admin` 可读 `/self-check` 页面与 `/api/self-check`；
- `viewer` 不可读自检页（403）；
- 所有写操作（配置、用户、备份/恢复）仅 `admin`。

**待用户确认**：若 Q-10 最终决定对运维员完全开放或完全关闭，只需调整 `ROLE_PERMISSIONS` 中 `operator` 的 `SELF_CHECK_READ`，并同步本 ADR 与测试。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| 权限矩阵放 `config/rbac.yaml` | 安全关键矩阵可被运行期数据文件改写，需额外的签名/校验/加载失败策略；现有配置链不具备该强度 |
| 每个端点加 `Depends(require(...))` | 端点分散在 20 余个工厂，遗漏即默认放行；新增路由无法自动覆盖 |
| 仅按角色名做 if/else（如 `if role == "admin"`） | 角色分散、不可枚举，权限项无法被测试逐项覆盖，也不利于后续扩展 |
| 未映射写路由默认放行 | 违反最小权限与 fail-closed，新增敏感接口会静默暴露 |
| 未知角色默认按 viewer 处理 | 会把脏数据/历史角色自动提升为只读业务权限，违背最小权限 |

## 后果

正面：
- 全部页面与 API 获得统一 401/403 语义，越权行为可审计；
- 新增写路由默认拒绝，降低遗漏风险；
- 权限矩阵可被单元测试逐项断言，变更强制走 ADR。

负面与新增风险：
- 既有匿名访问页面的行为改变（未认证浏览器将 302 到登录页）；`scripts/smoke_test.py` 与 E2E 已在登录态下断言页面，可兼容；
- `/metrics` 为保持探针可用而豁免，属于已知暴露面，登记为待确认（是否改为探针令牌）；
- `role` 仍为自由文本，用户管理（G04）未实现前无法在界面上创建 operator/viewer，测试通过仓储直接造数；
- 设置页当前按 `PAGE_VIEW` 放行，若未来在页面内直接引入配置写接口，必须同步改为 `CONFIG_WRITE`。

## 验证方式

1. `pytest tests/component/test_rbac_routes.py`：角色 × 代表性受保护路由的 200/403/401 断言；
2. `pytest tests/unit/test_auth.py`：既有登录/登出/改密/CSRF 行为不回归；
3. `python scripts/check_traceability.py`：F-SYS-07 / AC-SYS-05 仍闭合；
4. 手工核对：新增路由若未加入策略表，写方法返回 403（`DENIED`）。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-10 | 建立；确定代码内权限矩阵、集中式中间件、Q-10 最小权限默认 | F-SYS-07、AC-SYS-05、dev-plan B.6.2 G03 |