# ADR-0015：审计日志采集、哈希链与不可篡改保全

| 项 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-10 |
| 决策人 | 技术负责人 |
| 关联 | C-GEN-02、C-ARCH-19、C-DATA-08、F-SYS-09、AC-SYS-07、D4、GB/T 46129—2025 7.1.3/9.1.2 |

## 背景

系统目前没有 `audit_log` 表。`src/nom/db/backup.py` 虽已实现“恢复前导出审计段 / 恢复后合并”，但其 SQL 引用的是**不存在的旧列结构**（`entity_type/entity_id/user_id/details/created_at`），在真实迁移库上会因缺表失败。与此同时：
- 登录、登出、改密、预警状态变更、越权拒绝均无持久留痕；
- 没有任何防删改约束；
- D4 已拍板“备份含 `audit_log`，恢复前导出审计段到 `audit-archive/`，恢复后合并”，但缺少可承载该流程的表结构。

主文档已登记 `F-SYS-09 / AC-SYS-07`，不实现则审计追溯不可证明，且备份/恢复链路存在已登记缺口。

## 决策

**新增 `audit_log` 表与哈希链，写入统一经单写者队列；数据库层用触发器禁止 UPDATE/DELETE；恢复合并时重建链。**

### 1. 表结构

`audit_log` 至少包含：

| 列 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK AUTOINCREMENT | 链顺序唯一依据 |
| `ts` | TEXT | ISO8601 UTC 时间（注入 `Clock`） |
| `actor` | TEXT | 操作人用户名；匿名/失败登录记输入用户名 |
| `role` | TEXT | 归一化角色；匿名记 `anonymous` |
| `action` | TEXT | 受控枚举 `AuditAction` |
| `target_type` | TEXT | 目标类型（user / warning / config / backup / route） |
| `target_id` | TEXT | 目标标识 |
| `result` | TEXT | `success` / `failure` / `denied` |
| `request_id` | TEXT | 与 `X-Request-ID` 一致 |
| `detail_json` | TEXT | 规范化 JSON；**禁止写入口令、令牌、会话值** |
| `prev_hash` | TEXT | 上一条 `hash`；首条为 64 个 `0` |
| `hash` | TEXT | `sha256(prev_hash + 规范化字段)` |

### 2. 不可篡改

迁移 `0008_audit_log` 创建两个 SQLite 触发器：
- `BEFORE DELETE`：`RAISE(ABORT, 'audit_log is append-only')`
- `BEFORE UPDATE`：`RAISE(ABORT, 'audit_log is append-only')`

INSERT 必须保留（正常追加与恢复合并都需要）。降级迁移先删触发器再删表。

### 3. 哈希链

- 规范化字段：`ts, actor, role, action, target_type, target_id, result, request_id, detail_json`；
- `canonical = json.dumps(fields, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`；
- `hash = sha256((prev_hash + canonical).encode("utf-8")).hexdigest()`；
- `verify_audit_chain()` 逐条校验 `prev_hash` 与重算 `hash`，任一不匹配返回失败；
- 链计算在单写者队列的同一事务内完成（先取当前末尾 hash，再插入），避免并发分叉。

### 4. 写入点与写入通道

写入点：登录成功/失败、登出、改密、预警确认/静默/解决/重新激活/反馈、越权拒绝（403）、备份、恢复。

- 应用内写入经 `SqliteWriteQueue`（C-ARCH-19）提交；队列满时 `submit` 抛 `AppError(TOO_MANY_REQUESTS)` → HTTP 429；写失败封装为 503；
- CLI 的 `--backup` / `--restore` 单独创建短生命周期队列，写后关闭；
- **审计写入失败不改变备份/恢复的退出码**（可用性优先），但必须记录错误日志；该取舍已知并登记为风险；
- 配置变更/用户管理/导出写入点因 G04/G06/G16/G17 尚未实现，本期只定义 action 常量，不伪造写入。

### 5. 备份/恢复

- 导出：按表实际列动态导出 JSONL，兼容旧列结构（用于既有单测与历史归档）；
- 导入：按目标表实际列过滤；若目标表含 `prev_hash/hash`，则以目标库末尾 hash 为起点**重算链**后插入，保证合并后 `verify_audit_chain()` 仍成立；
- 旧格式记录映射：`user_id→actor`、`entity_type→target_type`、`entity_id→target_id`、`details→detail_json`、`created_at→ts`，`role=unknown`、`result=success`；
- 已有相同 `id` 的记录跳过（幂等）。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| 仅用应用层 `DELETE`/`UPDATE` 权限控制 | 任何拿到 SQLite 文件的进程都可绕过；不满足“不可篡改” |
| 用触发器禁止一切写入 | 无法追加，也无法恢复合并 |
| 每条记录独立哈希（不含前序） | 无法发现整条记录被删除或重排 |
| 引入外部 MQ/区块链/远程日志 | 违反单机、离线、无外部中间件红线 |
| 恢复时原样保留旧 hash | 恢复后目标库链起点不同，合并记录会导致整链校验失败 |
| 审计写入失败时回滚业务操作 | 会把审计故障放大为业务不可用（含备份），本期不采纳；改为记录错误并登记风险 |

## 后果

正面：
- 审计记录可校验、可定位断点；删除/修改被数据库拒绝；
- 备份/恢复链路不再因缺表失败，D4 语义可执行；
- 写入统一经单写者队列，符合 C-ARCH-19。

负面与新增风险：
- 触发器使任何运维 SQL 修数据都必须先删触发器，操作需审批；
- 恢复合并会重建链，历史归档的原始 hash 不再逐字保留（内容与顺序保留，链在新库内自洽）；
- 当前仅审计模块使用独立写队列，预警/运维业务写仍走各自连接，“全局单一写者”尚未完全收口（既有架构缺口，不在本期扩大）；
- 审计表增长无自动清理（保留策略 G11 未实现），长期容量风险已登记。

## 验证方式

1. `pytest tests/unit/test_audit.py`：追加、DELETE 被拒、UPDATE 被拒、哈希链篡改检测、队列满 429；
2. `pytest tests/component/test_audit_routes.py`：登录成功/失败、登出、越权拒绝产生记录，`verify_audit_chain()` 为真；
3. 空库 `alembic upgrade head` 成功，`sqlite_master` 中两个触发器存在；
4. 备份→改数据→恢复→审计段合并后，`verify_audit_chain()` 仍为真（新库内自洽）。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-10 | 建立；确定表结构、触发器、哈希链、单写者写入与恢复重建链 | F-SYS-09、AC-SYS-07、dev-plan B.6.2 G05、D4 |