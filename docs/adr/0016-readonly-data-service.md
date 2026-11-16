# ADR-0016：只读实时/准实时数据服务与契约版本化

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-10 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129—2025 7.4.2.3、7.4.2.5、C-GEN-01/02、C-API-01/02/03、C-ARCH-04、F-DATA-02、AC-DATA-04 |

## 背景

1. 7.4.2.3 要求平台提供实时/准实时数据查询能力；7.4.2.5 要求接口具备版本化与可导出的接口描述。当前仓库只有演示数据 stub 与面向页面的零散只读接口，没有统一的、版本化的只读数据服务，也没有 OpenAPI 导出脚本。
2. 平台必须遵守"只做辅助决策、不生成生产控制指令"的边界，因此数据服务只允许读，不允许通过同一通道写入或修改任何数据。
3. 接口被前端、脚本与第三方只读系统共同消费，不兼容变更若无版本约束会造成静默破坏。
4. 前置已由 2026-11-07 方案 A 分配 `F-DATA-02`；本 ADR 为该功能的结构性前置（C-GEN-02）。

## 决策

### 1. 只读端点

新增 `/api/v1/data` 前缀下的只读端点：

| 方法 | 路径 | 用途 |
|---|---|---|
| GET/HEAD | `/api/v1/data/equipment` | 设备列表（分页、`system_id`/`code`/`name` 过滤） |
| GET/HEAD | `/api/v1/data/equipment/{equipment_id}` | 单设备详情 |
| GET/HEAD | `/api/v1/data/timeseries` | 时序查询（设备、测点、时间范围、分页） |
| GET/HEAD | `/api/v1/data/quality` | 质量位查询（设备、测点、时间范围、分页） |

- **禁止任何写通道**：不注册 POST/PUT/PATCH/DELETE；框架对未注册方法返回 405。
- 时间参数统一为 UTC ISO 8601；服务层校验 `start < end` 与分页上限。
- 数据来源仅限已落库内容：SQLite 结构化表与 `<data_dir>/ts/*.parquet`；不调用外部数据源，不生成数据。
- 查询失败返回原有统一错误码；不存在的设备返回 NOT_FOUND。

### 2. 契约版本化

- 路由前缀 `v1` 为 API 主版本；响应使用 `VersionedEnvelope`，在统一信封基础上增加：
  - `api_version`：当前为 `"v1"`；
  - `schema_version`：响应载荷结构版本，当前为 `"1.0"`。
- 只做向后兼容的字段追加；删除字段、改语义、改类型必须提升 `schema_version`，破坏性路径变更必须提升 URL 主版本。
- 版本常量集中在 `nom.application.readonly_data_service`，路由与导出脚本共用同一来源。

### 3. 分层落点

| 层 | 文件 | 职责 |
|---|---|---|
| ports | `src/nom/ports/readonly_data.py` | `ReadonlyDataRepository` 协议与查询 DTO |
| application | `src/nom/application/readonly_data_service.py` | 参数校验、分页、契约元数据 |
| adapters | `src/nom/adapters/readonly_data_sqlite.py` | SQLite + DuckDB/Parquet 只读实现 |
| api | `src/nom/api/routes/readonly_data.py` | 只读路由与版本化信封 |
| script | `scripts/export_openapi.py` | 导出 `docs/api/openapi-v1.json` |

依赖方向 `api → application → domain`；适配器只由 `bootstrap.py` 装配。

### 4. OpenAPI 导出

- 导出脚本构造包含只读路由的最小应用并写出 `docs/api/openapi-v1.json`。
- 导出物纳入仓库，作为契约基线；CI/评审以 diff 判断是否发生不经版本化的契约变更。

## 备选方案

| 方案 | 结论 | 理由 |
|---|---|---|
| 复用现有演示数据 stub | 否决 | 数据不是已落库内容，无法满足 7.4.2.3 的"实时/准实时"数据查询语义 |
| 提供统一 `/api/data` 并允许 POST 查询 | 否决 | 引入写通道与权限面，违反最小权限与只读边界 |
| 不做版本化，仅靠 Git 历史 | 否决 | 第三方消费方无法在运行时判断契约版本，7.4.2.5 不可验证 |
| 运行时动态生成 OpenAPI 不落盘 | 否决 | 无法对契约变更做可审计 diff |

## 后果

- 新增只读数据服务与 OpenAPI 导出脚本；不新增写链路、不新增运行时依赖（DuckDB 已存在）。
- 契约测试需覆盖每个已发布端点及 405 行为。
- 旧演示接口保留，不做删除，避免前端回归；新功能统一走 `/api/v1/data`。
- 未新增 F/AC 编号；不宣称整体符合 GB/T 46129—2025。

## 验证方式

- `pytest tests/contract -q --tb=native`：逐端点断言响应 schema、版本字段与写方法 405。
- `python scripts/export_openapi.py --check`：导出物与仓库基线一致时退出 0。
- 代码评审确认路由层无写方法。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-10 | 初始版本，状态置为"接受" | F-DATA-02、7.4.2.3/7.4.2.5 |