## 变更说明

<!-- 做了什么、为什么这样做。 -->

## 关联

- 功能编号（C-GEN-01）：`F-xxx`
- 约束编号：`C-xxx`
- ADR（如涉及结构性变更，C-GEN-02）：`docs/adr/NNNN-xxx.md`
- 风险/待决事项：`T-xx` / `Q-xx`

## 对架构文档的影响

<!-- 有 / 无。有则说明改了哪一节，并同步更新文档（C-DOC-02）。 -->

## 回滚方式

<!-- 回滚步骤；涉及数据迁移时说明是否需要反向迁移与备份恢复。 -->

## 验证

- [ ] `ruff format --check src tests scripts`
- [ ] `ruff check src tests scripts`
- [ ] `mypy`
- [ ] `lint-imports`
- [ ] `pytest -q --tb=native`
- [ ] 涉及前端资源时：在大小写敏感文件系统上执行 `python scripts/check_static.py`
- [ ] 涉及 `--check` / `/api/health` 时：断言数据目录前后无变化

## 检查清单

- [ ] 无新增 TODO、无新增警告（C-PROC-02）
- [ ] 单文件 ≤ 400 行（C-ARCH-08）
- [ ] 无裸 dict 跨层传参（C-ARCH-03）
- [ ] 业务代码无 `datetime.now()` / `random.*` / `uuid.uuid4()` / `sys.platform`（C-ARCH-04/13）
- [ ] 规则、阈值、系数来自 YAML，未写成代码字面量（C-DOM-03/05/09）
- [ ] 新增/修改的字段、接口、配置项已同步数据字典与 API 文档（C-DOC-02）
- [ ] 涉及安全级系统、联锁、保护定值时，已注明**人工复核与授权**要求
- [ ] 未引入固定默认口令、密钥或敏感数据（C-SEC-12）