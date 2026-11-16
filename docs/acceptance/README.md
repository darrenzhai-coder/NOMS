# 验收证据包（G21 / GB/T 46129—2025 9.1.1~9.2.4）

本目录提供 **可由他人按文档复现** 的验收证据，覆盖第 9 章 9 条验收条款：

| 条款 | 归属 |
|---|---|
| 9.1.1 | F-SYS-12（RTM 与证据包） |
| 9.1.2 | F-SYS-07 + 非软件（安全测评方） |
| 9.1.3 | 非软件（供货方）+ G12 |
| 9.1.4 | F-SYS-05 + G13/G21 |
| 9.1.5 | 非软件（验收方）；豁免 E-03 |
| 9.2.1 | 非软件（需求方/设计方） |
| 9.2.2 | 非软件（设计方）+ ADR |
| 9.2.3 | F-SYS-04 + G21 |
| 9.2.4 | 非软件（测试方）+ G21 |

> **声明**：本证据包只记录可复现的检查事实；`pending` 项尚未完成验证，
> 不得据此宣称符合 GB/T 46129—2025。**豁免 ≠ 符合。**

## 1. 产物

| 文件 | 说明 |
|---|---|
| `evidence-<date>.json` | 逐条款证据：文件存在性、命令、返回码、输出摘要 |
| `rtm.md` | 条款级追溯矩阵（由脚本生成，不手工维护） |
| `README.md` | 本文件，复现步骤 |

## 2. 复现步骤

在仓库根目录执行（Python 必须使用项目虚拟环境）：

```bash
.venv/Scripts/python.exe scripts/gen_acceptance_evidence.py
```

Linux 环境：

```bash
.venv/bin/python scripts/gen_acceptance_evidence.py
```

仅校验文件与条款映射、不执行命令：

```bash
.venv/Scripts/python.exe scripts/gen_acceptance_evidence.py --no-commands
```

## 3. 预期输出

```text
[PASS] 9.1.1 F-SYS-12
[PENDING] 9.1.2 F-SYS-07 + 非软件（承担方：安全测评方）
...
证据: docs/acceptance/evidence-<date>.json
RTM: docs/acceptance/rtm.md
结论: 通过（pending 项见上）
```

退出码：`0` 表示无 `fail`；`1` 表示存在 `fail`（缺文件、矩阵缺条款或命令返回非 0）。
`pending` 不导致非 0，但会在 JSON / RTM 中标注原因。

## 4. 状态口径

| 状态 | 含义 |
|---|---|
| `pass` | 证据文件齐全，命令（若有）返回 0，且无未决原因 |
| `pending` | 本机无法完成验证或存在已知未决项，原因写入 `notes`，**不视为通过** |
| `fail` | 证据文件缺失、矩阵缺条款或命令返回非 0 |

## 5. 与既有 RTM 的关系

- `src/nom/application/rtm_service.py`：面向 **F-xxx → AC-xxx → 测试用例** 的功能追溯，
  由 `GET /api/rtm/matrix` 与 `GET /api/rtm/coverage` 提供只读查询。
- 本证据包：面向 **第 9 章验收条款 → 证据文件 + 命令输出**，不重复扫描测试用例，
  也不复制 `rtm_service` 的覆盖率逻辑。

## 6. 已知未决（不得视为通过）

- 9.1.2：无安全验收记录与权限矩阵，须安全测评方会签。
- 9.1.3：D8 未决，无性能实测基准。
- 9.1.4：无精度抽样与标准偏差记录（M-15）。
- 9.1.5：豁免 E-03，豁免 ≠ 符合。
- 9.2.1：无验证试验设计文档。
- 9.2.2：性能指标未量化（D8）。
- 9.2.3：无真实故障数据注入（M-16）。
- 9.2.4：无系统级测试报告；Linux 实机项需 A-07 实测。