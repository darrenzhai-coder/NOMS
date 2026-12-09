# 数据字典（G10）

> 依据：GB/T 46129—2025 第 6.1.4.2 条（按位号、时间戳、数据值、质量位等规则存储调用）；
> `# NOM 文档 v1.md` 的 C-DATA-02~19；`docs/compliance/gbt46129-matrix.md` 第 6.1.4.2 条。
>
> 编制日期：2026-11-07　｜　状态：草稿，未经评审不构成验收依据。
> 本字典定义**目标 schema**；第 5 节如实登记现状差异。目标字段存在不等于已实现，
> 现状列标"不满足"的条目不得对外宣称符合标准。

---

## 1. 数据分类

| 分类码 | 名称 | 存储形态 | 判定边界 |
|---|---|---|---|
| `time_series` | 时序数据 | Parquet + DuckDB | 按时间戳顺序产生的测点采样值，含质量位 |
| `structured` | 结构化数据 | SQLite（WAL） | 有固定列与主键的业务实体，经 Alembic 迁移建表 |
| `unstructured` | 非结构化数据 | 数据目录下的文件 | 报告附件、知识库文档等大对象，以摘要寻址 |

命名约定：字段名一律 `snake_case`；时间一律 UTC ISO 8601 字符串；布尔用 `INTEGER 0/1`；
质量位枚举固定为 `good|suspect|bad|missing|unknown`（`unknown` 表示数据源未提供质量信息，**不等于 `good`**）。
说明：`QualityGrade` 已按 ADR-0007 ★9 迁至 `domain/quality.py` 并统一为本节五值；旧值 `degraded` 在读取侧映射为 `suspect`（见 §5 D-07）。

**可执行规则（v1.5）**：上表三类的判定边界、存储形态、必备字段与质量位取值域已落为 `config/data-classification.yaml`，由 `GET /api/data-catalog` 只读提供、`scripts/check_data_classification.py` 核验（F-DATA-04、ADR-0008）。新增分类或字段只改该 YAML 并同步本节，不改 `domain/` 代码。

## 2. 通用字段约定

- 所有结构化实体必须有稳定主键 `id`（TEXT，非自增），便于备份恢复与跨表引用。
- 所有结构化实体必须记录 `created_at`、`updated_at`（TEXT，UTC ISO 8601）。
- 并发编辑类实体（设备台账、预警、用户、报告）必须有 `version`（INTEGER，C-DATA-07）。
- 时序数据必须携带质量位；无质量位的采样值不得进入分析链路（C-DATA-02）。
- 非结构化对象以 `sha256` 作为内容完整性凭据，路径字段必须为相对数据目录的 ASCII 路径。

## 3. 必备字段

### 3.1 时序数据（time_series）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| equipment_id | TEXT | 是 | 设备唯一标识，与结构化实体一致 |
| sensor_id | TEXT | 是 | 测点/位号标识（国标 6.1.4.2 的"位号"） |
| metric | TEXT | 是 | 监测变量名，如 `vibration_rms` |
| observed_at | TEXT | 是 | 采样时间戳，UTC ISO 8601 |
| value | REAL | 是 | 测量值，统一 SI 单位 |
| quality | TEXT | 是 | 质量位：`good/suspect/bad/missing/unknown` |
| unit | TEXT | 否 | 工程单位 |

### 3.2 结构化数据（structured）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| id | TEXT | 是 | 业务主键，非自增 |
| created_at | TEXT | 是 | 创建时间，UTC ISO 8601 |
| updated_at | TEXT | 是 | 最近更新时间 |
| version | INTEGER | 否 | 乐观锁；并发编辑类实体必填 |

### 3.3 非结构化数据（unstructured）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| id | TEXT | 是 | 对象主键 |
| sha256 | TEXT | 是 | 内容摘要，用于完整性校验 |
| mime_type | TEXT | 是 | 媒体类型 |
| storage_path | TEXT | 是 | 相对数据目录的 ASCII 路径 |
| size_bytes | INTEGER | 是 | 字节数 |
| created_at | TEXT | 是 | 落盘时间 |

## 4. 现状实体清单

| 实体 | 分类 | 存储 | 迁移状态 | 字段齐备情况 |
|---|---|---|---|---|
| users | structured | SQLite `users` | 0002_users | `id/created_at/updated_at` 齐备；缺 `version` |
| diagnosis | structured | SQLite `diagnosis` | 0003_operations_tables | `created_at/updated_at` 已补；主键为自增 INTEGER（D-06） |
| feature_set | structured | SQLite `feature_set` | 0003_operations_tables | `created_at/updated_at` 已补；主键为自增 INTEGER（D-06） |
| warning | structured | SQLite `warning` | 0003_operations_tables | `created_at/updated_at` 已补；主键 TEXT 符合约定 |
| data_quality | structured | SQLite `data_quality` | 0003_operations_tables | `created_at/updated_at` 已补；主键为自增 INTEGER（D-06） |
| report | structured | SQLite `report` | 0003_operations_tables | `created_at/updated_at` 已补；主键 TEXT 符合约定 |
| telemetry | time_series | 生成侧 Parquet `{scenario_id}.parquet`（F-DATA-03）；运行侧 Parquet `{equipment_id}.parquet` | 生成侧有 `schema.json`（1.0.0）；运行侧无 schema 版本 | 生成侧含 `quality` 七列（ADR-0007 §5）；运行侧读取侧已支持可选 `quality` 列（缺列回填 `unknown`）；发布步骤按 ADR-0007 §6 把生成产物投递为 `{equipment_id}.parquet` |
| equipment | structured | SQLite `equipment` | 0007_equipment_table | `id/system_id/code/name/created_at/updated_at` 与 `lifecycle_json`（F-DATA-06）；缺 `version`（D-10） |
| objects | unstructured | SQLite `objects` | 0004_objects_table | `id/sha256/mime_type/storage_path/size_bytes/created_at` 齐备（F-DATA-04） |
| diagnostic_results | structured | SQLite `diagnostic_results` | 适配器内建表（`adapters/diagnostic_sqlite.py`，非 Alembic） | 诊断结果缓存；无 `updated_at`（D-11） |
| audit_log | structured | SQLite `audit_log` | **未实现**（G05 迁移待补，当前仅被 `db/backup.py` 引用） | 备份/恢复合并的对象；`id/action/entity_type/entity_id/user_id/details/created_at` 由备份模块假定 |
| perf_test | structured | SQLite `perf_test` | 运行时 `CREATE TABLE IF NOT EXISTS`（性能测量临时表，`application/perf_service.py`） | 仅 `id/value/ts`，非业务实体，用于 DB 写入吞吐测量 |
| knowledge_doc | unstructured | 未实现 | 未实现 | P2，未落盘 |
| kb_docs | unstructured | SQLite FTS5 索引库 `datasets/kb/index/kb.sqlite`（非 Alembic；`adapters/kb_index_builder.py` 重建） | 清单级文档元数据（doc_id/title/doc_type/status/classification/view_roles/ingest_mode）；来源 `datasets/kb/manifest.csv` |
| kb_chunks | unstructured | 同上（`datasets/kb/index/kb.sqlite`） | 文档切片（chunk_id/doc_id/title/section/text/classification/view_roles/status/ingest_mode）；来源各文档 `chunks.jsonl` |
| kb_fts | unstructured | SQLite FTS5 虚拟表（`datasets/kb/index/kb.sqlite`） | `chunk_id/title/section/text`，`unicode61` 分词；检索时汉字空格化后 MATCH，Python 层再作子串过滤 |

## 5. 现状差异与风险

| 编号 | 差异 | 影响 | 关联 |
|---|---|---|---|
| D-01 | ~~五张表无 Alembic 迁移~~ **已修复（0003_operations_tables，2026-11-07）** | 生产库启动后写入不再因 `no such table` 失败 | C-05、G22 |
| D-02 | 旧运行侧时序 Parquet 只有 `sensor_id/metric/observed_at/value`；生成侧已产 7 列含 `quality`，读取侧已支持可选 `quality` 列并对缺列回填 `unknown` | 6.1.4.2 读取链路已具备；**D-08 命名映射未打通前仍不满足** | C-13、G10、ADR-0007（★1/★9 已裁定；生成侧、读取侧均已实施） |
| D-03 | ~~五个结构化实体缺 `created_at/updated_at`~~ **已修复（0003 + 仓储显式写入）** | 审计与保留期清理具备时间基准 | C-04、G11、G22 |
| D-04 | 生成侧已有 `datasets/scenarios/normal_pump.yaml`、`datasets/generated/schema.json`（1.0.0）与 `manifest.json`；读取侧已实现列探测与 MAJOR 校验；`labels.parquet` 未实现 | 时序格式变更可追溯；读取侧已具备，完整标签集仍缺 | C-13、M1-06 |
| D-05 | 非结构化数据无落盘实现 | 报告附件、知识库文档无统一完整性校验 | M-05、G16 |
| D-06 | `diagnosis/feature_set/data_quality` 用自增 INTEGER 主键，与 §3.2 的 TEXT 主键约定不一致（**待确认**） | 备份恢复后 ID 可能漂移，跨表引用不稳 | C-DATA-07、G22 |
| D-07 | ~~`QualityGrade` 位于 `adapters/quality_gate.py` 且为三值 `good/degraded/bad`~~ **已修复（2026-11-07）**：迁至 `domain/quality.py`，统一五值；读取侧将旧 `degraded` 映射为 `suspect` | 枚举二义已消除 | ADR-0007 ★9、C-DATA-02 |
| D-08 | ~~生成产物按 `{scenario_id}.parquet`，运行/回放按 `{equipment_id}.parquet`，无法直接消费~~ **已明确（2026-11-07）**：新增发布步骤 `scripts/publish_dataset.py`，按 ADR-0007 §6 投递为 `<data_dir>/ts/<equipment_id>.parquet`；默认拒绝覆盖，`--force` 才覆盖；首版仅单设备 | 生成数据集可被回放消费；多设备拆分待后续 | ADR-0007 §6、F-DATA-03 |
| D-09 | ~~数据分类仅存在于文档表格，无可执行的规则注册~~ **已修复（2026-11-07）**：新增 `config/data-classification.yaml`、`GET /api/data-catalog` 与只读校验脚本，三类必备字段可核验 | 6.1.4.2 的分类与存储规则具备机器可读证据；非结构化仍无落盘（D-05） | C-13、F-DATA-04、ADR-0008 |
| D-10 | ~~迁移链无 `equipment` 建表，0006 却执行 `ADD COLUMN`~~ **已修复（0007_equipment_table，2026-11-10）**：建表与 `lifecycle_json` 扩展归位到 0007，并兼容既有手工建表 | 空库升级到 head 不再报 `no such table: equipment`；`equipment` 仍缺 `version`（并发编辑乐观锁，待确认） | C-DATA-08、F-DATA-06、G22 |
| D-11 | `diagnostic_results` 由适配器内建表，非 Alembic 迁移；无 `updated_at` | 新库可自愈，但 schema 变更不可追溯；时间戳不满足 §3.2 | C-DATA-08、G10 |

> D-01 为阻断级缺口，建议单列任务（迁移补齐）后再关闭 G10 的"字段齐备"部分；
> 本字典不因此降低目标字段要求。

## 6. 变更流程

1. 新增或修改实体字段，先改本字典并说明依据；
2. 结构化变更必须同时提交 Alembic 迁移（C-DATA-08），禁止 `create_all`；
3. 时序字段变更须升 `schema_version` 并保留旧文件可读；
4. 运行 `python scripts/check_schema.py` 校验本字典与代码引用一致；
5. 数据分类或字段变更必须同步 `config/data-classification.yaml` 与本节，并运行 `python scripts/check_data_classification.py`。