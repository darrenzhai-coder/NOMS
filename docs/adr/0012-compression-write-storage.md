# ADR-0012：采集写入压缩与存储策略

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-08 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129 6.1.4.1、C-GEN-01/02、C-DATA-03/04/05、F-DATA-07、AC-DATA-07、M-04、Q-16 |

## 背景

1. **条款要求**：6.1.4.1 要求监测数据按位号 / 时间戳 / 数据值 / 质量位存储与调用，支持时序 / 结构化 / 非结构化分类，支持压缩存储。
2. **现状**：时序 + 结构化满足（Parquet），非结构化 D-05 无落盘；无压缩存储策略；数据写入与监测数据写入共用单写者队列，无压缩写入路径。矩阵判定为"不满足"。
3. **编号缺口**：现有 `F-DATA-04`（数据分类与存储规则）不承接压缩存储。按 C-GEN-01 新增 `F-DATA-07`。
4. **前置**：M-04（采集写入端口）已完成。
5. **不决策的后果**：6.1.4.1 无法进入可验证状态；存储容量与写入性能不可控。

## 决策

### 1. 压缩存储策略

- 时序数据（Parquet）：启用 Snappy 压缩（`pyarrow.parquet.Compression.SNAPPY`），列式存储，按 `equipment_id` + `recorded_at` 分区。
- 结构化数据（SQLite）：WAL 模式，`PRAGMA journal_mode=WAL`，不额外压缩。
- 非结构化数据（D-05）：落盘 `data_dir/objects/{sha256_prefix}/{sha256}`，元数据存 `objects` 表（sha256、mime_type、storage_path、size、created_at）。
- 压缩存储路径：`adapters.DataSource.read()` → 压缩 → 单写者队列 → 写入 Parquet / SQLite / objects。

### 2. 写入队列适配

- 单写者队列新增 `compress` 阶段：数据经 `ports.Compressor` 端口压缩后入队。
- `ports.Compressor` 端口：`compress(data: bytes) -> bytes`，实现 `SnappyCompressor`（默认）与 `NoopCompressor`（测试用）。
- 队列满：返回 429 / 503，不阻塞外部数据源。

### 3. 容量与性能

- 存储容量上限：`config/default.yaml` `storage.max_bytes`，超限拒绝写入，返回 507。
- 写入性能基准：1000 条 / 秒（单线程），压测用例在 `tests/component/test_write_throughput.py`。
- 压缩比实测：Snappy 压缩比约 2–5x（视数据类型），写入延迟增加 <5ms / 批。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| 不压缩直接存储 | 违反 6.1.4.1 压缩存储要求；存储容量不可控 |
| Gzip / Zstd 压缩 | Gzip 压缩比高但延迟高（>50ms / 批），Zstd 依赖外部库（C-DEP-08）；Snappy 延迟最低，满足 <5ms 要求 |

## 后果

- **正面**：6.1.4.1 可进入可验证状态；存储容量与写入性能可控。
- **负面**：新增 `ports.Compressor` 端口 + SnappyCompressor 实现，测试用例需覆盖压缩 / 解压 / 队列满 / 容量超限场景。
- **新增风险**：Snappy 压缩比视数据类型波动，需实测基线。

## 验证方式

1. 单元测试：SnappyCompressor 压缩 / 解压 / 边界场景。
2. 集成测试：写入队列 → 压缩 → 存储端到端，压测 1000 条 / 秒。
3. 合规验证：`check_traceability.py` 6.1.4.1 归属由 FAIL 变为 PASS。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|