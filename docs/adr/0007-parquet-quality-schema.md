# ADR-0007：时序 Parquet 质量位与 schema 版本

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-07 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129 6.1.4.2、C-ARCH-04、C-DATA-02、C-GEN-02、C-13、F-DATA-01、F-EQ-03、G10、G22、`docs/data-dictionary.md` §1/§5（D-02、D-04） |

## 背景

1. **条款要求**：GB/T 46129—2025 第 6.1.4.2 条要求按位号、时间戳、数据值、**质量位**等规则存储与调用。当前合规矩阵该条状态为"不满足"（`docs/compliance/gbt46129-matrix.md`）。
2. **现状**：回放 Parquet 仅含 `sensor_id/metric/observed_at/value`（`src/nom/adapters/replay.py:105`）。质量门是**后置计算**，结果写 SQLite `data_quality` 表，不回落原始数据；一旦原始文件流出或质量门未运行，下游无法区分"坏数据"与"真实异常"。
3. **契约缺口**：端口层 `DataPoint`（`src/nom/ports/data_source.py:33`）无质量位字段，simulated/live_file/replay 三种数据源无法统一表达质量语义。
4. **版本缺口**：`datasets/` 无 schema 版本文件，字段增删不可追溯（数据字典 D-04）。
5. **不决策的后果**：检测与健康评分可能消费未标注质量的采样值，违背"数据不足/不确定"必须显式表达的约束（C-DATA-02）；6.1.4.2 无法进入可验证状态。

本 ADR 只定"质量位如何进入时序数据与读取契约"，不改实时采集链路（G14/DCS 接入另行决策）。

## 决策

### 1. 文件 schema

时序 Parquet 目标列：

| 列 | 类型 | 必填 | 说明 |
|---|---|---|---|
| equipment_id | TEXT | 是 | 新增；旧文件缺失时由文件名回填 |
| sensor_id | TEXT | 是 | 位号 |
| metric | TEXT | 是 | 监测变量 |
| observed_at | TEXT | 是 | UTC ISO 8601 |
| value | REAL | 是 | 测量值 |
| quality | TEXT | 是 | `good/suspect/bad/missing/unknown` |
| unit | TEXT | 否 | 工程单位 |

- **枚举扩展（★1 已裁定，2026-11-07）**：在数据字典原四值基础上新增 `unknown`，语义为"数据源未提供质量信息"，**不等于 good**；旧文件与 `live_file` 无质量位时统一落 `unknown`。

**枚举现状不一致（本 ADR 必须一并暴露）**：

| 来源 | 取值 | 备注 |
|---|---|---|
| `docs/data-dictionary.md:21/42` | `good/suspect/bad/missing`（四值） | 声明"对齐 domain 层 `QualityGrade` 现状取值" |
| `src/nom/adapters/quality_gate.py:36` | `good/degraded/bad`（三值） | `QualityGrade` **只存在于 adapters 层**，`domain/` 无同名类型 |

即：字典中的 `suspect` 与代码中的 `degraded` 语义重叠但字面不同，`missing` 在代码中仅作为 `QualityIssue` 的值存在。数据字典的"对齐 domain 层"表述不成立（待核）。在枚举口径未统一前，`quality` 列落地会导致字典与代码二义。本 ADR 采纳的口径为 `good/suspect/bad/missing/unknown`；`QualityGrade` 由 `adapters/quality_gate.py` 迁至 `domain`（★9 已裁定，2026-11-07）。
- **版本文件**：每个数据集目录放 `schema.json`，至少含 `schema_version`、`columns`、`generated_at`、`generator`。新增可选列升 MINOR，删除列或改类型升 MAJOR。
- **不可变**：原始 Parquet 只追加、不改写。

### 2. 读取契约

`ReplayDataSource` 先探测列（DuckDB `DESCRIBE`）：

- 有 `quality` 列 → 原值透传；
- 无 `quality` 列 → 填 `unknown`，并在批次级标记来源（如 `quality_source="absent"`），禁止在统计中把它计为 `good`；
- 版本不兼容（MAJOR 高于程序支持）→ 抛 `DataSourceError`，不做静默降级。

> **实现状态（2026-11-07）**：生成侧（F-DATA-03）与读取侧（`ReplayDataSource` 列探测、`unknown` 回填、MAJOR 校验、`quality_source` 标记）均已落地，单测见 `tests/adapters/test_data_sources.py::TestReplayQualityContract`。**但 D-08 命名映射未打通，生成产物尚不能被回放直接消费**，6.1.4.2 仍不得宣称符合。

### 3. 端口与领域对象

- `ports.data_source.DataPoint` 末尾新增 `quality: str = "unknown"`，带默认值以兼容现有构造点；
- `simulated` 显式产出 `good`；`live_file` 无质量信息时产出 `unknown`；
- 质量门结果**不回写**原始文件，改为写 `datasets/quality/{equipment_id}.parquet`（sidecar），按 `(sensor_id, observed_at)` 关联；
- SQLite `data_quality` 表结构不变，继续承载聚合统计。

### 4. 明确不做

- 不引入实时流或专用时序库；
- 不实现 DCS 实时质量位采集；
- 不改写历史 Parquet 文件；
- **不因此宣称 6.1.4.2 符合**：需数据集重新生成且质量位覆盖率可验证后，才可更新矩阵状态。

### 5. 生成器实现约束（F-DATA-03，2026-11-07 追加）

> 本节依据用户 2026-11-07 裁定：以扩写本 ADR 代替新增 ADR-0008；首版只生成 `normal` 场景；`epoch_start` 定义在场景 YAML。

**分层落点**（C-ARCH-01/02/05）：

| 层 | 文件 | 职责 |
|---|---|---|
| ports | `src/nom/ports/dataset_writer.py` | `DatasetWriter` Protocol：写 Parquet、写 `schema.json`、写 `manifest.json` |
| application | `src/nom/application/dataset_generation.py` | 读场景规格 → 调用 `domain.scenario` 退化函数 → 构造 `domain.dataset.DataPoint` → 交给 writer；不 import pyarrow、不做文件 I/O |
| adapters | `src/nom/adapters/parquet_dataset_writer.py` | 唯一使用 pyarrow 的实现；显式 `encoding="utf-8"`；只追加不改写 |
| bootstrap | `src/nom/bootstrap.py` | 新增 `build_dataset_writer()` / `build_dataset_generation()` 装配函数 |
| scripts | `scripts/gen_dataset.py` | 仅做 CLI 解析与调用 bootstrap；不直接 import `adapters` |

依赖方向：`scripts → bootstrap → application → domain`；`adapters` 只允许被 `bootstrap` 装配。

**场景数据**：`datasets/scenarios/*.yaml`，首版仅 `kind: normal`。字段：`id`、`kind`、`name_zh`、`description`、`equipment_model`、`duration_seconds`、`epoch_start`（UTC ISO 8601，固定值）、`seed`（整数，必填，生成器不使用未声明种子）、`sensors[]`（`metric` / `sampling_interval_seconds` / `noise_amplitude` / `noise_seed` / `baseline`（必填，正常工况基线，须在量程内；**禁止用代码中的量程中点代替**））、`quality`（可选，默认 `good`，取值须在 §1 五值内）、`params{}`。场景参数一律来自 YAML，禁止代码字面量（C-DOM-03/05）。首版 YAML 的 `baseline` 数值标注为“待业务校核”。

**确定性**：

- `observed_at = epoch_start + t_seconds`，`epoch_start` 取自场景 YAML；
- manifest 的 `generated_at` 取 `epoch_start`（数据集逻辑生成时间），**不写入运行时刻**；运行时刻只进日志；
- 同场景、同种子、同 YAML 两次生成，**全部产物字节一致**（满足 AC-DATA-05，含 manifest 自身）。

**产物清单**：

- `datasets/generated/<scenario_id>.parquet`（7 列，见 §1）；
- `datasets/generated/schema.json`（`schema_version`=1.0.0、`columns`、`generated_at`、`generator`）；
- `datasets/generated/manifest.json`（`seed`、`generated_at`、`scenario_id`、`epoch_start`、`schema_version`、`files[{path, sha256, rows}]`）；
- `datasets/quality/`：生成器**只创建目录**，不写 sidecar；sidecar 由质量门按 §3 写入。

**范围**：首版不含 `GRADUAL` / `ABRUPT` / `COMMON_CAUSE` 场景（依赖 TBD-06 故障分类法签署）；后续只新增场景 YAML，不改 `domain/`（C-DOM-09）。

### 6. 生成产物到运行目录的发布规则（D-08，2026-11-07 追加）

> 本节依据用户 2026-11-07 裁定：新增独立发布步骤；默认拒绝覆盖，`--force` 才覆盖；扩写本 ADR，不新建 ADR-0008。

**问题**：生成侧产物为 `datasets/generated/<scenario_id>.parquet`，回放侧 `ReplayDataSource` 固定读取 `<data_dir>/ts/<equipment_id>.parquet`（`adapters/data_source_registry.py`），两者目录与命名不重合，生成产物无法被回放消费。

**决策**：保留生成产物原样，新增独立发布步骤完成"构建产物 → 运行数据"投递。

| 层 | 文件 | 职责 |
|---|---|---|
| ports | `src/nom/ports/dataset_publisher.py` | `DatasetPublisher` Protocol 与 `PublishResult` |
| application | `src/nom/application/dataset_publish.py` | 纯规则：设备 ID 文件名安全校验、`<equipment_id>.parquet` 命名、schema MAJOR 校验 |
| adapters | `src/nom/adapters/dataset_publisher.py` | 读 manifest、校验单设备、冲突检查、复制 Parquet 与 `schema.json` |
| bootstrap | `src/nom/bootstrap.py` | `build_dataset_publisher()` |
| scripts | `scripts/publish_dataset.py` | 仅 CLI 解析与调用 bootstrap |

**规则**：

1. 由 `<source_dir>/manifest.json` 的 `scenario_id` 定位 `<scenario_id>.parquet`；
2. 从 Parquet `equipment_id` 列去重，首版必须恰好 1 个，否则拒绝发布；
3. 目标为 `<target_dir>/<equipment_id>.parquet`；`target_dir` 由 CLI `--target-dir` 显式给出（通常 `<data_dir>/ts`），不自动推断；
4. `schema.json` 随产物一并复制；目标已存在且内容不同则拒绝；
5. 目标 Parquet 已存在、或 schema 冲突时默认报错退出，`--force` 才覆盖；
6. `equipment_id` 必须匹配 ASCII 文件名规则 `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`，防止路径穿越（C-DATA-17）；
7. `schema_version` MAJOR 高于程序支持时拒绝发布，与读取侧口径一致。

**不做**：不自动发布；不在服务启动时扫描生成目录；不改写源产物；首版不支持多设备拆分（后续需要时另立规则）。

**验证**：`tests/component/test_dataset_publish_e2e.py` 覆盖「生成 → 发布 → 回放」全链路；`tests/unit/test_dataset_publisher.py` 覆盖覆盖冲突、多设备与 MAJOR 不兼容。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| A. 只在 `DataPoint` 加字段，不改文件 | 质量位不持久化，重启即丢，无法支撑验收 |
| B. 文件缺 `quality` 列时默认 `good` | 把"未知"当"合格"，违反保守判定原则，可能掩盖坏数据 |
| C. 质量门直接 UPDATE 原始 Parquet | 破坏不可变、需重写大文件、与只读并发冲突 |
| D. 引入 InfluxDB/TimescaleDB 等时序库 | 违反 C-ARCH-07 与"零外部中间件"约束 |
| E. 质量位仅存 sidecar、不进主文件 | 作为**补充**采纳；但主文件仍须有质量位，否则 6.1.4.2 无着落 |

## 后果

**正面**：质量语义可持久化、可审计；旧文件可读且不被误判为合格；三类数据源契约统一。

**负面**：`quality` 枚举扩展会影响 `quality_gate`/`warning_engine` 的分支判断；列探测增加一次查询；sidecar 增加文件生命周期管理；**必须同时统一字典四值与代码三值的差异**，否则新旧取值并存。

**新增风险**：

| 编号 | 风险 | 缓解 |
|---|---|---|
| R-07-01 | `unknown` 被误用于训练或验收 | 训练/验收前强制检查 `quality != unknown` 覆盖率；不达标判"数据不足" |
| R-07-02 | sidecar 与主文件时间对不齐 | 关联键强制 `(sensor_id, observed_at)`；缺失即降级为 `unknown` |
| R-07-03 | schema_version 未校验导致新旧混用 | 读取时校验 MAJOR；不兼容直接失败 |

**对验收的影响**：矩阵 6.1.4.2 在数据集重新生成并实测前，继续保持"不满足"。

## 验证方式

1. 新增单测：`ReplayDataSource` 对无 `quality` 列的文件返回 `unknown` 且批次标记来源；有列时透传。
2. 新增 `tests/unit/test_parquet_schema.py` 校验 `schema.json` 字段与版本语义。
3. `scripts/check_schema.py` 扩展校验数据字典与 `datasets/schema.json` 一致（G10 后续）。
4. 黄金数据集重新生成后，`quality` 列存在率与 `unknown` 占比可输出、可断言。
5. 不以任何测试结果宣称预测精度（TBD-18 仍有效）。

## 待确认事项

1. ~~是否同意在质量位枚举中新增 `unknown`~~ **已裁定（2026-11-07）：同意**。语义为"数据源未提供质量信息"，不等于 `good`；旧文件与 `live_file` 统一落 `unknown`。
2. ~~sidecar 目录命名~~ **已裁定（2026-11-07）：`datasets/quality/`**。
3. ~~`schema_version` 不兼容时的强度~~ **已裁定（2026-11-07）：读取即抛 `DataSourceError`，不静默降级**。
4. ~~旧文件是否回填质量位~~ **已裁定（2026-11-07）：不回填，统一按 `unknown` 处理**。
5. ~~`domain.dataset.DataPoint` 是否同步新增质量位~~ **已裁定（2026-11-07）：同步新增，默认 `unknown`**。
6. ~~质量位是否参与特征计算~~ **已裁定（2026-11-07）：不参与，仅用于过滤与置信度降级**。
7. ~~`unit` 列是否本期一并落地~~ **已裁定（2026-11-07）：本期落地**。
8. ~~`live_file` 数据源的实际质量信息格式~~ **已裁定（2026-11-07）：无样本前暂按 `unknown`，取得样本后补格式说明**。
9. ~~质量位枚举统一口径~~ **已裁定（2026-11-07）：采用 `good/suspect/bad/missing/unknown`**；`QualityGrade` 从 `adapters` 迁至 `domain`，并修正数据字典"对齐 domain 层"的不实表述。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-07 | 起草，状态提议 | G22、数据字典 D-02/D-04、GB/T 46129 6.1.4.2 |
| 2026-11-07 | ★1、★9 已裁定：新增 `unknown`；枚举取 `good/suspect/bad/missing/unknown`，`QualityGrade` 迁 `domain` | 用户裁决 |
| 2026-11-07 | ★2~★8 已裁定（sidecar 路径、MAJOR 失败、不回填、domain 同步、不参与特征、unit 本期、`live_file` 暂 `unknown`）；状态 提议 → 接受 | 用户裁决 |
| 2026-11-07 | 追加 §5 生成器实现约束（F-DATA-03）：分层落点、场景 YAML、确定性、产物清单 | 用户裁决（扩写本 ADR；首版仅 normal；`epoch_start` 入场景 YAML） |
| 2026-11-07 | 追加 §5 `baseline` 必填约束：正常基线由场景 YAML 声明，禁止量程中点回退 | 用户裁决 |
| 2026-11-07 | 生成侧 F-DATA-03 首版落地；读取侧（§2）仍为未实现 | 安全合规复核（有条件放行） |
| 2026-11-07 | 读取侧（§2）落地：列探测、`unknown` 回填、MAJOR 校验、`quality_source`；追加 §6 D-08 发布规则（新增发布步骤、默认拒绝覆盖、扩写本 ADR） | 用户裁决 |
| 2026-11-07 | 新增 ADR-0008（F-DATA-04 数据分类与存储规则注册），本 ADR 的质量位五值作为其时序质量位取值域来源；本 ADR 决策不变 | 用户裁决 |