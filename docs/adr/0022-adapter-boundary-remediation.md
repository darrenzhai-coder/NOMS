# ADR-0022：适配器边界整改（跨层依赖收敛）

| 项 | 内容 |
|---|---|
| 状态 | 接受 |
| 日期 | 2026-12-10 |
| 决策人 | 技术负责人 |
| 关联 | C-ARCH-02、C-ARCH-05、C-GEN-02 |

## 背景

C-ARCH-02/05 规定适配器只能由 `bootstrap` 装配，`domain` / `application` / `api` / `ports` 不得直接导入 `nom.adapters`。代码审查发现 16 处跨层导入，主要集中在：

- `application/quality_service.py`、`feature_service.py`、`rul_service.py`、`external_service.py`；
- `api/app.py`、`api/routes/warnings.py`、`warnings_query.py`、`reports_export.py`。

`.importlinter` 虽配置了 forbidden 契约，但当前 `lint-imports` 在本机静默无输出，门禁实际未生效（CI 中亦降为非阻断）。不整改会导致应用层与具体实现强耦合，测试难以替换依赖，且冷启动被包级导入放大。

## 决策

按"值对象/协议上移、具体实现留在 adapters、装配统一在 bootstrap"的原则分阶段整改：

**阶段 1（本 ADR 落地）**
- `FeatureRules` 值对象迁至 `nom.domain.feature_rules`，`FeatureService` 只依赖领域值对象；
- 新增 `nom.ports.rul_repository.RulRepository` 协议，`RulService` 只依赖端口；
- 新增 `nom.ports.quality_repository.QualityRepository` 协议，质量服务只依赖端口与领域值对象；
- `api/routes/warnings*.py` 的适配器类型注解改 `TYPE_CHECKING`，消除运行时导入；
- `bootstrap` 负责所有适配器实例化。

**阶段 2（另立任务/ADR，本 ADR 不做）**
- `ExternalService` 的适配器工厂下沉 `bootstrap`；
- `QualityService` 的 `check_quality` 算法改为构造注入；
- `api/app.py` 中 warning/operations 的本地 fallback 装配下沉 `bootstrap_local`；
- `reports_export` 的 `SystemClock` fallback 改 bootstrap 注入；
- 恢复 `lint-imports` 为阻断门禁。

**明确不做**：不改变任何对外接口行为、不引入新依赖、不调整数据模型。

## 备选方案

- **全量一次性整改**：将所有适配器值对象与工厂迁移到 ports/domain。否决：改动面覆盖 10+ 文件与大量测试，回归风险高，且 `ExternalService`/`QualityService` 的运行时装配语义需要单独设计。
- **维持现状并豁免**：否决：违反 C-ARCH-02/05，且 `.importlinter` 已提示该约束，豁免不可接受。

## 后果

- 正面：应用层依赖收敛到 domain/ports；包导入开销下降；后续替换实现无需触碰应用服务。
- 负面：阶段 1 仍保留少量适配器导入（quality 的 `check_quality`、api fallback），需在阶段 2 收口；`ports` 协议增加维护面。
- 验收影响：不改变 F/AC 编号与接口契约；分层检查（`lint-imports`）恢复后可验证。

## 验证方式

1. `python -m compileall -q src` 与 `ruff check src tests scripts` 通过；
2. `pytest tests/ --ignore=tests/e2e --ignore=tests/package_smoke` 全绿；
3. `grep -rn "from nom.adapters" src/nom/application src/nom/api --include="*.py"` 的剩余项均在本 ADR 阶段 2 清单内；
4. `lint-imports` 修复后无 forbidden 违规。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-12-10 | 初始版本，阶段 1 整改 | C-GEN-02、C-ARCH-02/05 |