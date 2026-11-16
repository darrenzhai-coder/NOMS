# 验收证据 RTM（G21，9.1.1~9.2.4）

> 本证据包只记录可复现的检查事实；pending 项尚未完成验证，不得据此宣称符合 GB/T 46129—2025。豁免 ≠ 符合。

- 生成时间：2026-11-10T11:21:08.180819+00:00
- 统计：共 9 条，pass 1 / pending 8 / fail 0

| 条款 | 归属 | 状态 | 证据文件 | 命令 | 说明 |
|---|---|---|---|---|---|
| 9.1.1 | F-SYS-12 | pass | ✅ `src/nom/application/rtm_service.py`<br>✅ `src/nom/api/routes/rtm.py`<br>✅ `tests/unit/test_rtm.py` | `python -c from nom.application.rtm_service import RtmService; print('rtm-import-ok')` → pass | — |
| 9.1.2 | F-SYS-07 + 非软件（承担方：安全测评方） | pending | ✅ `src/nom/domain/auth.py`<br>✅ `docs/compliance/gbt46129-matrix.md` | `python -c from nom.domain.auth import derive_session_secret; print('auth-import-ok')` → pass | pending 原因：无安全验收记录与权限矩阵（矩阵 9.1.2 现状：不满足），须安全测评方会签 |
| 9.1.3 | 非软件（承担方：供货方）+ G12 | pending | ✅ `scripts/bench.py` | `python scripts/bench.py --help` → pass | pending 原因：D8 未决，无性能实测基准 |
| 9.1.4 | F-SYS-05 + G13/G21 | pending | ✅ `scripts/check_schema.py`<br>✅ `docs/data-dictionary.md` | `python scripts/check_schema.py --help` → pass | pending 原因：无精度抽样与标准偏差记录（M-15） |
| 9.1.5 | 非软件（承担方：验收方） | pending | ✅ `docs/exceptions.md` | — | pending 原因：豁免(E-03)，豁免 ≠ 符合；可用性按运行周期评价，交付后执行 |
| 9.2.1 | 非软件（承担方：需求方/设计方） | pending | ✅ `# NOM 文档 v1.md` | — | pending 原因：无验证试验设计文档（矩阵 9.2.1 现状：部分） |
| 9.2.2 | 非软件（承担方：设计方）+ ADR | pending | ✅ `docs/adr` | `python -c import pathlib; print(len(list(pathlib.Path('docs/adr').glob('*.md'))))` → pass | pending 原因：性能指标未量化（D8） |
| 9.2.3 | F-SYS-04 + G21 | pending | ✅ `tests`<br>✅ `datasets/scenarios` | `python -m pytest tests/unit/test_rtm.py --collect-only -q --no-header` → pass | pending 原因：无真实故障数据注入（M-16） |
| 9.2.4 | 非软件（承担方：测试方）+ G21 | pending | ✅ `deploy/linux/verify_all.sh`<br>✅ `tests/e2e` | `bash -n deploy/linux/verify_all.sh` → pass | pending 原因：无系统级测试报告；Linux 实机项需 A-07 实测 |
