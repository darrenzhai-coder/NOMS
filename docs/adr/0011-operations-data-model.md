# ADR-0011：运维数据模型与生命周期元数据

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-08 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129 6.2.3、C-GEN-01/02、C-DOM-01/02/03/06、F-DATA-06、AC-DATA-06、Q-16 |

## 背景

1. **条款要求**：6.2.3 要求运维数据（巡检记录、维修工单、备件台账、润滑记录）与监测数据建立关联，支持按设备 / 时间 / 类型追溯。
2. **现状**：`domain/` 四层设备模型已定义，但运维数据无独立聚合根；巡检/维修/备件数据散落在 `operations` 表，未与设备模型建立显式关联，无生命周期元数据。矩阵判定为"不满足"。
3. **编号缺口**：现有 `F-DATA-04`（数据分类与存储规则）不承接运维数据模型。按 C-GEN-01 新增 `F-DATA-06`。
4. **不决策的后果**：6.2.3 无法进入可验证状态；健康评分与 RUL 缺少运维数据输入。

## 决策

### 1. 运维数据聚合根

- 新增 `domain/operations.py`，定义 `MaintenanceRecord` / `InspectionRecord` / `SparePart` / `LubricationRecord` 四个聚合根。
- 每个聚合根字段含：`id`、`equipment_id`（外键，关联四层设备模型）、`type`、`recorded_at`、`operator_id`、`content`（dataclass，结构化字段）、`attachments`（文件路径列表）、`status`、`source`、`content_sha256`。
- `content` 字段用 dataclass，禁止裸 dict；每个聚合根的 `content` schema 在 `config/operations_schema.yaml` 定义。

### 2. 生命周期元数据

- 设备聚合根新增 `lifecycle` 字段，含：`installed_at`、`commissioned_at`、`decommissioned_at`（nullable）、`operating_hours`、`last_overhaul_at`。
- 运维数据写入时自动更新 `lifecycle.operating_hours`。
- 生命周期元数据参与健康评分与 RUL 计算（`application/health.py` / `application/rul.py`）。

### 3. 与监测数据关联

- 关联通过 `equipment_id` + `recorded_at` 时间窗口建立，不引入显式外键（避免跨聚合事务）。
- 查询接口：`GET /api/operations?equipment_id=xxx&from=...&to=...`。
- 关联缺失：返回空列表，不报错；质量位记 `missing`。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| 在现有 `operations` 表上加字段 | 违反 C-DOM-01（聚合根显式定义），字段膨胀不可维护 |
| 引入外部 CMDB 同步 | 违反 C-DEP-08（运行时联网依赖），本期不引入外部系统依赖 |

## 后果

- **正面**：6.2.3 可进入可验证状态；健康评分与 RUL 可接入运维数据。
- **负面**：新增 4 个聚合根 + 迁移脚本，测试用例需覆盖关联缺失 / 时间窗口边界。
- **新增风险**：运维数据写入与监测数据写入共用单写者队列，需控制队列深度，避免阻塞。

## 验证方式

1. 单元测试：4 个聚合根各覆盖创建 / 查询 / 关联 / 缺失场景。
2. 集成测试：运维数据写入 → 健康评分与 RUL 计算端到端。
3. 合规验证：`check_traceability.py` 6.2.3 归属由 FAIL 变为 PASS。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|