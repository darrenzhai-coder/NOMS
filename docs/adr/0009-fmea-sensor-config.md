# ADR-0009：FMEA 库与感知终端配置

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-11-08 |
| 决策人 | 技术负责人 |
| 关联 | GB/T 46129 6.1.1.1、C-GEN-01/02、C-DOM-03/05/09、F-FMEA-01、AC-FMEA-01、TBD-06、Q-16 |

## 背景

1. **条款要求**：6.1.1.1 要求对 SSCs 做失效模式与影响分析（FMEA），并针对不同故障模式与性能衰退规律设置感知终端、获取当前状况参数。
2. **现状**：全仓仅 `src/nom/domain/fault.py` 有一个未被引用的 `fmea_ref` 字段；无 FMEA 库、无条目数据、无导入链路，矩阵判定为"不满足"。
3. **编号缺口**：现有 `F-EQ-03`（测点管理）、`F-DIAG-01`（一键诊断）、`F-DATA-04`（数据分类）均不承接 FMEA 知识库。按 C-GEN-01 新增 `F-FMEA-01`。
4. **前置**：故障分类法 TBD-06 尚未签署。未签署前 FMEA 条目只能以 `draft` 导入，不得参与判定。
5. **不决策的后果**：6.1.1.1 无法进入可验证状态；诊断结论缺少"故障模式 → 感知手段"的可追溯依据。

## 决策

### 1. 条目来源与结构

- 唯一来源为 `config/fmea/*.yaml`，字段至少含：`code`、`equipment_type`、`failure_mode`、`failure_cause`、`failure_effect`、`detection_method`、`sensor_mapping`、`severity`、`occurrence`、`detection`、`status`。
- 条目与四层设备模型、故障模式码建立显式关联；关联缺失即解析失败，不静默忽略。
- 条目版本与 `content_sha256` 落库；诊断结论引用所用版本，保证可追溯。
- `status` 仅允许 `draft` / `approved`；只有 `approved` 条目可参与判定，`draft` 只读展示。

### 2. 分层落点

| 层 | 文件 | 职责 |
|---|---|---|
| domain | `src/nom/domain/fmea.py` | `FmeaEntry`、`SensorMapping`、`validate_entry`；纯函数，无 I/O |
| application | `src/nom/application/fmea_service.py` | 条目查询、按故障模式给出感知配置建议；不读文件 |
| adapters | `src/nom/adapters/fmea_loader.py` | YAML → 领域对象，严格校验 |
| api | `src/nom/api/routes/fmea.py` | `GET /api/fmea/modes`、`GET /api/fmea/modes/{code}`，只读 |
| script | `scripts/check_fmea.py` | 只读校验，退出码 0/1 |

依赖方向保持 `api → application → domain`；适配器只由 `bootstrap.py` 装配。

### 3. 只读与禁止项

- 接口仅允许 `GET`/`HEAD`，写方法返回 405；不提供在线编辑。
- **禁止 LLM 生成、修改或推断条目**；条目须经领域专家签署（`status=approved`）后方可作为判定依据。
- 感知建议无匹配条目时返回空列表并说明"未检索到"，不得凭空生成。

## 备选方案

| 方案 | 结论 | 理由 |
|---|---|---|
| 把 FMEA 条目硬编码在 `domain/fault.py` | 否决 | 违反 C-DOM-03/05/09；新增模式必须改代码 |
| 用数据库表在线维护条目 | 否决 | 引入写入口与权限面，且条目变更需专家签署，非运行时操作 |
| 由 LLM 生成条目初稿 | 否决 | 违反"无 LLM 参与故障判定"红线；条目必须可追溯、可签署 |
| 复用 `fmea_ref` 字符串字段 | 否决 | 无法表达原因/影响/感知手段/评分，无法满足 AC-FMEA-01 |

## 后果

- 新增 1 个 F 编号与 1 条 AC；主文档升 v1.7，功能总数 38 → 42。
- 新增 2 个只读接口与 1 个校验脚本；不新增写链路、不引入新依赖。
- TBD-06 未签署前，FMEA 能力只能以 `draft` 存在，6.1.1.1 仍不得宣称符合。
- 诊断结论新增 FMEA 版本引用，需同步数据字典与 OpenAPI。

## 验证方式

1. 领域单测：字段完整性、`draft` 不参与判定、悬空关联报错、`content_sha256` 稳定。
2. 应用层单测：按故障模式查询、无匹配返回空、版本引用正确。
3. 适配器测试：合法/非法 YAML、重复 `code`、未知键。
4. 组件测试：两个 `GET` 接口 200；`POST` 返回 405。
5. 脚本实测：缺失条目或悬空关联退出码 1。

## 待确认事项

1. TBD-06 故障分类法签署人与冻结时点（影响 `approved` 条目的生效时间）。
2. FMEA 条目由哪个角色维护、签署记录存放位置。
3. 感知终端配置建议是否需要与现场选型记录（6.1.1.2~6.1.1.5）关联。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-08 | 起草（提议）：条目模型 + 只读服务 + 校验脚本；不含感知终端采购 | Q-16 拍板纳入 M3.6；主文档升 v1.7 |