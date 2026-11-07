# ADR-0008：数据分类与存储规则注册

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-07 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129 6.1.4.2、C-GEN-01/02、C-DOM-03/05/09、C-ARCH-01/02/03/08、F-DATA-04、AC-DATA-06、C-13、G10、`docs/data-dictionary.md` §1/§5（D-05、D-09）、ADR-0007 |

## 背景

1. **条款要求**：GB/T 46129—2025 第 6.1.4.2 条要求"按照时序数据、结构化数据、非结构化数据等进行数据分类，并按照规定的存储规则（例如：位号、时间戳、数据值、质量位等）进行存储与调用"。
2. **现状**：三类数据的划分只存在于 `docs/data-dictionary.md` §1 的表格中，没有机器可读的规则载体；代码中也没有"分类 → 必备字段 → 存储位置"的注册表。合规矩阵 6.1.4.2 因此仍为"不满足"（`docs/compliance/gbt46129-matrix.md`）。
3. **编号缺口**：现有 `F-EQ-03`（测点管理与质量展示）、`F-DATA-02`（只读数据服务 API）、`F-DATA-03`（数据集生成）职责均不覆盖"分类与存储规则注册"。按 C-GEN-01，必须新增 `F-DATA-04`，不得借用既有编号。
4. **非结构化缺口**：非结构化数据当前无落盘实现（数据字典 D-05），本 ADR 不解决该缺口，只保证目录如实暴露"未实现"，不伪造字段。
5. **不决策的后果**：分类规则继续停留在文档层，新增字段只能靠人工比对；6.1.4.2 无法进入可验证状态，也无法向审查方提供机器可读证据。

## 决策

### 1. 规则唯一来源

新增 `config/data-classification.yaml`，声明三类数据及各自的存储规则：

| 分类码 | 存储形态 | 核验范围（scope） | 是否要求质量位 |
|---|---|---|---|
| `time_series` | Parquet + DuckDB | `<data_dir>/ts/*.parquet` | 是 |
| `structured` | SQLite（WAL） | `users/diagnosis/feature_set/warning/data_quality/report` | 否 |
| `unstructured` | 数据目录下的文件 | `objects/` | 否 |

- 字段清单、必填性、质量位取值域均写入该 YAML；代码不硬编码（C-DOM-03/05/09）。
- 配置带 `version`，字段增删须同步 `docs/data-dictionary.md` 并升版本。
- 未知键、未知分类码、字段名非 `snake_case`、重复字段一律解析失败，不静默忽略。

### 2. 分层落点

| 层 | 文件 | 职责 |
|---|---|---|
| domain | `src/nom/domain/data_classification.py` | `DataCategory`、`StorageField`、`StorageRule`、`DataClassificationCatalog`、`validate_catalog`；纯函数，无 I/O |
| ports | `src/nom/ports/data_catalog.py` | `DataCatalogProbe` 协议：按规则返回运行侧字段观测 |
| application | `src/nom/application/data_catalog.py` | 合并"声明规则 + 现场观测"，计算缺失字段与 `ok`；不读文件 |
| adapters | `src/nom/adapters/data_classification_loader.py` | YAML → 领域对象，严格校验 |
| adapters | `src/nom/adapters/data_catalog_probe.py` | 只读探测：Parquet 列名、SQLite 表结构、非结构化目录状态 |
| api | `src/nom/api/routes/data_catalog.py` | `GET /api/data-catalog`，只读 |
| script | `scripts/check_data_classification.py` | 只读校验，退出码 0/1 |

依赖方向保持 `api → application → domain`；适配器只由 `bootstrap.py` 装配（C-ARCH-01/02/05）。

### 3. 目录 API 语义

- 返回两类信息：**声明的规则**（分类、存储形态、字段、质量位取值域）与**实际观测**（对象名、实际列、缺失必备字段、说明）。
- 探测不到对象时记"未发现可核验的存储对象"，**不得**推断字段存在。
- 单类探测异常收敛为 `issues` 条目，接口仍返回 200；不因只读查询失败而整体 500。
- 响应字段显式建模为 Pydantic，禁止跨层裸 dict（C-ARCH-03）。
- 只返回文件名、表名、相对目录名，不返回绝对路径。
- 鉴权由 `F-SYS-07` 统一接入；当前与既有 `/api` 只读路由保持一致，不单独引入鉴权机制。

### 4. 非结构化数据处理

- `unstructured` 分类必须注册（标准要求分类完整），但探测结果固定为"未落盘、无法核验字段"。
- 不在本 ADR 中实现对象存储；D-05 单独立项，归属里程碑待确认。
- 因此 6.1.4.2 在本 ADR 落地后仍为"不满足"，不得对外宣称符合。

### 5. 校验脚本

`python scripts/check_data_classification.py`：

- 只读：不创建目录、不写库、不迁移；
- 逐类输出对象、缺失必备字段与说明；
- 任一未满足项即退出码 1；
- 支持 `--config` / `--app-config` / `--data-dir` / `--db-path`，便于 CI 与现场核验。

## 替代方案

| 方案 | 结论 | 理由 |
|---|---|---|
| 在 domain 中硬编码三类的字段清单 | 否决 | 违反 C-DOM-03/05；新增字段必须改代码，与"只加数据不改代码"冲突 |
| 只写文档表格，不落代码 | 否决 | 无法满足 AC-DATA-06，也无法向审查方提供机器可读证据 |
| 把规则并入 `config/default.yaml` 的 `Settings` | 否决 | 启动配置与领域规则耦合；`--check` 只读路径会加载无关规则；分类规则版本需独立演进 |
| 目录 API 直接读文件返回现状 | 否决 | api 层不得直接 I/O；探测必须经端口注入 |

## 影响

- 新增 1 个功能编号 `F-DATA-04`、1 条验收项 `AC-DATA-06`；主文档升 v1.5，功能总数 37 → 38，AC 52 → 53。
- 新增 1 个只读接口 `GET /api/data-catalog` 与 1 个只读脚本。
- 启动流程新增分类规则加载：配置非法时拒绝启动，不静默降级。
- 不改变质量位口径（沿用 ADR-0007 五值），不改变写入链路，不引入新依赖。

## 风险与缓解

| 编号 | 风险 | 缓解 |
|---|---|---|
| R-08-01 | YAML 与数据字典漂移 | 校验脚本 + §6 变更流程；字段变更必须同步两处 |
| R-08-02 | 目录接口泄露绝对路径 | 只返回文件名、表名、相对目录名；locator 为占位描述 |
| R-08-03 | 大目录拖慢只读接口 | 时序最多核验 50 个文件，超出显式标注截断并提供脚本全量核验 |
| R-08-04 | 只读探测与单写者模型冲突 | SQLite 以 `mode=ro` 打开；Parquet 只读 schema；不写不迁移 |
| R-08-05 | 非结构化"已分类但未实现"被误读为满足 | 目录报告 `implemented=false` 且 issues 明示 D-05；矩阵维持"不满足" |

## 验证方式

1. 领域与加载器单测：三类覆盖、质量位取值域、未知键、非法分类码、缺文件。
2. 应用层单测：缺字段、探测异常、空观测、逐类调用一次。
3. 适配器测试：Parquet 列名、SQLite 表结构、缺库、非法表名、非结构化不推断字段。
4. 组件测试：`GET /api/data-catalog` 返回三类与声明字段；未注入时不挂载（404）。
5. 脚本实测：三类逐项输出，非结构化如实报"未实现"，退出码 1。
6. 不以任何测试结果宣称 6.1.4.2 已符合。

## 待确认事项

1. `structured.scope` 当前为 6 张业务表；新增表时是否自动纳入核验（建议在迁移评审时同步更新 YAML）。
2. 非结构化落盘（D-05）的归属里程碑与验收方式。
3. `GET /api/data-catalog` 的鉴权归属 `F-SYS-07`，在权限矩阵落地前是否允许匿名只读（当前与既有 `/api` 路由一致）。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-07 | 起草并接受：规则模型 + 目录 API + 校验脚本；非结构化落盘不纳入 | 用户裁决（新增 F-DATA-04/AC-DATA-06，主文档升 v1.5） |