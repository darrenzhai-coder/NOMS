# ADR-0018：分级数据保留、清理任务与容量告警

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-10 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129—2025 7.4.2.7、C-GEN-02、C-ARCH-16、C-OBS-07、F-SYS-13（部分）、D3、ADR-0015 |

## 背景

1. 7.4.2.7 要求按数据分类设定保留期并具备清理与容量管理能力。当前配置仅有一个 `retention_days: 90`，无分级、无清理任务、无容量告警。
2. D3 已拍板：保留期临时默认 18 个月（约 540 天），最终值由机组换料大纲决定；代码必须可配置，并在低于换料周期折算值时拒绝启动。
3. 审计日志必须保全，不得由保留清理自动删除（C-AUD）。
4. 清理是写操作，不得在 `--check` 只读自检中执行（C-ARCH-16）。

## 决策

### 1. 分级保留配置

`config/default.yaml` 的 `data` 段：

```yaml
data:
  retention_days: 540
  refueling_cycle_days: 540
  retention:
    time_series_days: 540
    structured_days: 540
    unstructured_days: 540
    audit_days: 0        # 0 表示永久保留
```

- 四类数据对应 `DataTier`：`time_series` / `structured` / `unstructured` / `audit`。
- 默认值 540 天为临时默认，换料大纲确认后只改配置，不改代码。
- `audit_days=0` 表示审计数据永不自动清理；非 0 时仅允许大于换料周期且需单独审批，本期不提供自动删除审计的实现。

### 2. 启动校验

- `Settings.validate()` 检查 `retention_days < refueling_cycle_days` 时产生配置错误；`serve` 与 `--check` 在加载配置阶段即拒绝继续，错误信息明确给出两个值。
- 该规则使用数值比较，不做"低于多少天自动修正"，避免静默改变策略。

### 3. 清理任务

- 触发方式：`nom --cleanup` 手动触发；本期不启用后台定时器（避免与单写者/只读自检冲突），后台调度由部署层 cron/systemd timer 调用同一命令。
- 分层落点：

| 层 | 文件 | 职责 |
|---|---|---|
| domain | `src/nom/domain/retention.py` | `DataTier`、`RetentionPolicy`、`RetentionCutoff`、纯校验 |
| ports | `src/nom/ports/retention.py` | `RetentionRepository` 协议 |
| application | `src/nom/application/retention_service.py` | 计算 cutoff、执行清理、写审计 |
| adapters | `src/nom/adapters/retention_sqlite.py` | SQLite/Parquet/对象文件的实际删除与占用统计 |
| cli | `src/nom/cli.py` | `--cleanup` 入口 |

- 删除范围：
  - 时序：`<data_dir>/ts` 下按文件修改时间早于 cutoff 的 `*.parquet`/`*.csv`；`schema.json` 永不删除。
  - 结构化：`data_quality.observed_at`、`feature_set.observed_at`、`diagnosis_results.observed_at` 早于 cutoff 的行；表不存在时跳过。
  - 非结构化：`objects.created_at` 早于 cutoff 的行及其 `storage_path` 文件。
  - 审计：不删除。
- 每次清理写入一条审计记录，动作为新增常量 `AuditAction.RETENTION_CLEANUP`；沿用 ADR-0015 的哈希链与单写者通道，不改链字段。

### 4. 容量告警

- `--check` 新增 `capacity` 检查项：统计数据目录实际占用，达到 `storage.max_bytes` 的 80% 时在 detail 中标记"告警"。
- 容量告警不判失败（避免只读自检因容量趋势阻断启动），但必须在输出中可见；硬超限由存储适配器自身的写入拒绝负责。

## 备选方案

| 方案 | 结论 | 理由 |
|---|---|---|
| 保留单一 `retention_days` | 否决 | 无法按分类差异化，7.4.2.7 不可验证 |
| 在 `--check` 中顺手清理 | 否决 | 违反只读自检红线 |
| 自动清理审计日志 | 否决 | 破坏审计保全与哈希链完整性 |
| 启动时低于换料周期自动抬升 | 否决 | 静默修改业务策略，不可审计 |
| 本期实现后台线程定时清理 | 否决 | 与单写者、进程生命周期耦合，部署层定时器更简单可观测 |

## 后果

- 默认保留期从 90 天调整为 540 天；存量部署需评估磁盘容量（见 `docs/capacity-model.md`）。
- 新增 `--cleanup` 写命令与审计动作；`--check` 保持只读。
- 测试需覆盖启动拒绝、分级 cutoff、审计写入与只读边界。
- 未新增 F/AC 编号；不宣称整体符合 GB/T 46129—2025。

## 验证方式

- `Settings.validate()` 在 `retention_days < refueling_cycle_days` 时返回问题，`load_settings` 抛 `ConfigError`。
- `pytest tests/unit/test_retention.py`：cutoff、tier、清理结果与审计调用。
- `nom --cleanup --dry-run` 只输出计划不删除（实现提供 dry-run 开关）。
- `nom --check` 不含任何删除调用。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-10 | 初始版本，状态置为"接受" | D3、7.4.2.7、ADR-0015 |