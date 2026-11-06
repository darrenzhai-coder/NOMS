# ADR-0004：领域层四层设备模型与编码序列

| 项 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-06 |
| 决策人 | 技术负责人 |
| 关联 | C-DOM-01、C-DATA-03/04/05/07、F-EQ-01、AC-EQ-01、M1-01 |

## 背景

M0 阶段 `src/nom/domain/` 为空壳（仅 `__init__.py`）。M1 需要在领域层落地 OSA-CBM 的设备分层结构（Site → System → Equipment → Component）+ Sensor 测点元数据，并实现业务编码序列（`SP-0001` 永不复用）、软删除与乐观锁。这是后续所有任务（规则引擎、检测、健康、RUL、预警、报告）的**数据基石**。

## 决策

1. **四层分层**严格按 ER 图：`Site → System → Equipment → Component`，`Sensor` 挂在 `Equipment` 下（一个测点可归属一个部件，也可归属设备本体）。
2. **编码序列**：`equipment.code = "SP-{4 位零填充序号}"`，由 `IdGen` 端口生成永不复用的序号；`site.code` / `system.code` 同理，前缀可配。
3. **软删除**：`equipment.deleted_at` 非空表示已注销；软删除设备在台账页可查但顶部提示"已注销"，其历史诊断/预警/质量仍可回溯。
4. **乐观锁**：`equipment.version` 每次写自增；更新时 `WHERE ... AND version = ?` 失败返回 409（AC-EQ-01）。
5. **领域模型用 `dataclasses` + 不可变值对象**：跨层传参禁止裸 dict（C-ARCH-03），单文件 ≤400 行（C-ARCH-08）。
6. **domain/ 禁 import `fastapi`/`sqlalchemy`/`sklearn`/`jinja2`/`requests`/`os`/`platform`**（C-ARCH-01）。持久化由 `application/` 通过仓储端口注入。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| 用 SQLAlchemy ORM 实体直接当领域模型 | 污染 domain/，违反 C-ARCH-01/03；迁移与业务逻辑耦合 |
| 用 Pydantic BaseModel 做领域实体 | Pydantic 是 fastapi 的隐式依赖，且引入序列化语义到领域层 |
| 编码用数据库 SEQUENCE | SQLite 无 SEQUENCE，且需跨表共享序号池；IdGen 端口更通用 |

## 后果

- **正面**：领域层可独立单测（不碰 DB/服务），覆盖率门槛 ≥85% 可验证。
- **负面**：`application/` 与 `adapters/` 需要实现仓储端口把 dataclass 映射到 SQLite；M1-01 不实现 CRUD API（API 在 M3）。
- **AC 影响**：AC-EQ-01（删除中间编码设备后新增不冲突；软删除后历史可查）直接可测。
- **下游影响**：M1-02 分类法 `applicable_categories` 引用 `equipment.category` 枚举；M1-03 规则 `fault_hint` 引用 `fault_mode.code`。

## 验证方式

1. `domain/` 单测不 import 任何框架（`grep -rn "from fastapi\|from sqlalchemy\|from sklearn" src/nom/domain` 为空）。
2. 设备四层模型 + 编码序列 + 软删除 + 乐观锁的单元测试全部通过。
3. 单文件有效行数 ≤400（`python scripts/check_lines.py`）。
4. `domain/` 新增文件覆盖率 ≥85%（M1 出口门槛）。