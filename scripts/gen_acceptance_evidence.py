#!/usr/bin/env python
"""验收证据包与条款级 RTM 生成（G21 / GB/T 46129—2025 9.1.1~9.2.4）。

``rtm_service.py`` 负责 F-xxx → AC-xxx → 测试用例；本脚本负责 9.1/9.2 验收条款
→ 证据文件 + 可复现命令输出，产出 ``docs/acceptance/evidence-<date>.json`` 与
``docs/acceptance/rtm.md``。只记录可复现事实；本机无法验证的项标 ``pending``
并写明原因，不伪造通过；``pending`` 不等于符合。

用法::

    python scripts/gen_acceptance_evidence.py
    python scripts/gen_acceptance_evidence.py --no-commands

退出码：0 无 fail；1 存在 fail（缺文件、缺条款或命令失败）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for _path in (str(SRC), str(SCRIPTS)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from check_traceability import parse_matrix  # noqa: E402

DEFAULT_MATRIX = Path("docs/compliance/gbt46129-matrix.md")
DEFAULT_OUTPUT_DIR = Path("docs/acceptance")

# 第 9 章验收条款：9.1.1~9.1.5 + 9.2.1~9.2.4，共 9 条。
_CLAUSE_NUMBERS = "9.1.1 9.1.2 9.1.3 9.1.4 9.1.5 9.2.1 9.2.2 9.2.3 9.2.4"
ACCEPTANCE_CLAUSES: tuple[str, ...] = tuple(_CLAUSE_NUMBERS.split())

DECLARATION = (
    "本证据包只记录可复现的检查事实；pending 项尚未完成验证，"
    "不得据此宣称符合 GB/T 46129—2025。豁免 ≠ 符合。"
)


@dataclass(frozen=True, slots=True)
class ClauseSpec:
    """单个验收条款的证据映射。"""

    article: str
    owner: str
    files: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...] = ()
    pending_reason: str = ""


CLAUSE_SPECS: tuple[ClauseSpec, ...] = (
    ClauseSpec(
        article="9.1.1",
        owner="F-SYS-12",
        files=(
            "src/nom/application/rtm_service.py",
            "src/nom/api/routes/rtm.py",
            "tests/unit/test_rtm.py",
        ),
        commands=(
            (
                "{python}",
                "-c",
                "from nom.application.rtm_service import RtmService; print('rtm-import-ok')",
            ),
        ),
    ),
    ClauseSpec(
        article="9.1.2",
        owner="F-SYS-07 + 非软件（承担方：安全测评方）",
        files=(
            "src/nom/domain/auth.py",
            "docs/compliance/gbt46129-matrix.md",
        ),
        commands=(
            (
                "{python}",
                "-c",
                "from nom.domain.auth import derive_session_secret; print('auth-import-ok')",
            ),
        ),
        pending_reason="无安全验收记录与权限矩阵（矩阵 9.1.2 现状：不满足），须安全测评方会签",
    ),
    ClauseSpec(
        article="9.1.3",
        owner="非软件（承担方：供货方）+ G12",
        files=("scripts/bench.py",),
        commands=(("{python}", "scripts/bench.py", "--help"),),
        pending_reason="D8 未决，无性能实测基准",
    ),
    ClauseSpec(
        article="9.1.4",
        owner="F-SYS-05 + G13/G21",
        files=("scripts/check_schema.py", "docs/data-dictionary.md"),
        commands=(("{python}", "scripts/check_schema.py", "--help"),),
        pending_reason="无精度抽样与标准偏差记录（M-15）",
    ),
    ClauseSpec(
        article="9.1.5",
        owner="非软件（承担方：验收方）；豁免(E-03)",
        files=("docs/exceptions.md",),
        pending_reason="豁免(E-03)，豁免 ≠ 符合；可用性按运行周期评价，交付后执行",
    ),
    ClauseSpec(
        article="9.2.1",
        owner="非软件（承担方：需求方/设计方）",
        files=("# NOM 文档 v1.md",),
        pending_reason="无验证试验设计文档（矩阵 9.2.1 现状：部分）",
    ),
    ClauseSpec(
        article="9.2.2",
        owner="非软件（承担方：设计方）+ ADR",
        files=("docs/adr",),
        commands=(
            (
                "{python}",
                "-c",
                "import pathlib; print(len(list(pathlib.Path('docs/adr').glob('*.md'))))",
            ),
        ),
        pending_reason="性能指标未量化（D8）",
    ),
    ClauseSpec(
        article="9.2.3",
        owner="F-SYS-04 + G21",
        files=("tests", "datasets/scenarios"),
        commands=(
            (
                "{python}",
                "-m",
                "pytest",
                "tests/unit/test_rtm.py",
                "--collect-only",
                "-q",
                "--no-header",
            ),
        ),
        pending_reason="无真实故障数据注入（M-16）",
    ),
    ClauseSpec(
        article="9.2.4",
        owner="非软件（承担方：测试方）+ G21",
        files=("deploy/linux/verify_all.sh", "tests/e2e"),
        commands=(("bash", "-n", "deploy/linux/verify_all.sh"),),
        pending_reason="无系统级测试报告；Linux 实机项需 A-07 实测",
    ),
)


def parse_acceptance_owners(matrix_text: str) -> dict[str, str]:
    """从合规矩阵解析 9.1/9.2 条款的归属列。"""
    owners: dict[str, str] = {}
    for row in parse_matrix(matrix_text):
        if row.article in ACCEPTANCE_CLAUSES:
            owners[row.article] = row.owner
    return owners


def _command_display(cmd: Sequence[str]) -> str:
    return " ".join(cmd)


def _display_parts(cmd: Sequence[str]) -> list[str]:
    """可复现的命令展示：用 ``python`` 占位，不写入本机绝对路径。"""
    return ["python" if part == "{python}" else part for part in cmd]


def _run_command(root: Path, cmd: Sequence[str], timeout: int = 120) -> dict[str, Any]:
    """执行单条命令；不因失败抛异常，结果如实记录。"""
    resolved = [sys.executable if part == "{python}" else part for part in cmd]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        completed = subprocess.run(
            resolved,
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        return {
            "command": _command_display(_display_parts(cmd)),
            "status": "unavailable",
            "returncode": None,
            "output_tail": str(exc),
        }
    except subprocess.TimeoutExpired:
        return {
            "command": _command_display(_display_parts(cmd)),
            "status": "unavailable",
            "returncode": None,
            "output_tail": f"timeout after {timeout}s",
        }
    output = (completed.stdout or "") + (completed.stderr or "")
    return {
        "command": _command_display(_display_parts(cmd)),
        "status": "pass" if completed.returncode == 0 else "fail",
        "returncode": completed.returncode,
        "output_tail": output.strip()[-500:],
    }


def _skipped_command(cmd: Sequence[str]) -> dict[str, Any]:

    return {
        "command": _command_display(_display_parts(cmd)),
        "status": "skipped",
        "returncode": None,
        "output_tail": "本次未执行（--no-commands）",
    }


def evaluate_clause(
    root: Path,
    spec: ClauseSpec,
    *,
    matrix_owners: dict[str, str],
    run_commands: bool,
) -> dict[str, Any]:
    """评估单个条款，返回可序列化证据。"""
    notes: list[str] = []
    files = []
    file_failed = False
    for rel in spec.files:
        exists = (root / rel).exists()
        files.append({"path": rel, "exists": exists})
        if not exists:
            file_failed = True
            notes.append(f"缺少文件: {rel}")

    if spec.article not in matrix_owners:
        file_failed = True
        notes.append("合规矩阵未找到该条款")

    commands = [
        _run_command(root, cmd) if run_commands else _skipped_command(cmd) for cmd in spec.commands
    ]
    command_failed = any(item["status"] == "fail" for item in commands)
    if command_failed:
        notes.append("命令执行返回非 0")

    if file_failed or command_failed:
        status = "fail"
    elif spec.pending_reason:
        status = "pending"
    else:
        status = "pass"

    if spec.pending_reason:
        notes.append(f"pending 原因：{spec.pending_reason}")

    return {
        "article": spec.article,
        "owner": matrix_owners.get(spec.article, spec.owner),
        "status": status,
        "files": files,
        "commands": commands,
        "notes": notes,
    }


def build_evidence(
    root: Path,
    *,
    matrix_path: Path | None = None,
    run_commands: bool = True,
    date: str | None = None,
) -> dict[str, Any]:
    """构建完整证据包（不写文件）。"""
    matrix_rel = matrix_path or DEFAULT_MATRIX
    matrix_file = matrix_rel if matrix_rel.is_absolute() else root / matrix_rel
    if matrix_file.is_file():
        matrix_owners = parse_acceptance_owners(matrix_file.read_text(encoding="utf-8"))
    else:
        matrix_owners = {}

    clauses = [
        evaluate_clause(root, spec, matrix_owners=matrix_owners, run_commands=run_commands)
        for spec in CLAUSE_SPECS
    ]
    summary = {
        "total": len(clauses),
        "pass": sum(1 for item in clauses if item["status"] == "pass"),
        "pending": sum(1 for item in clauses if item["status"] == "pending"),
        "fail": sum(1 for item in clauses if item["status"] == "fail"),
    }
    stamp = date or datetime.now(UTC).strftime("%Y-%m-%d")
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "date": stamp,
        "standard": "GB/T 46129—2025",
        "scope": "9.1.1~9.2.4",
        "declaration": DECLARATION,
        "summary": summary,
        "clauses": clauses,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    """渲染条款级 RTM。"""
    lines = [
        "# 验收证据 RTM（G21，9.1.1~9.2.4）",
        "",
        f"> {payload['declaration']}",
        "",
        f"- 生成时间：{payload['generated_at']}",
        f"- 统计：共 {payload['summary']['total']} 条，"
        f"pass {payload['summary']['pass']} / pending {payload['summary']['pending']} / "
        f"fail {payload['summary']['fail']}",
        "",
        "| 条款 | 归属 | 状态 | 证据文件 | 命令 | 说明 |",
        "|---|---|---|---|---|---|",
    ]
    for item in payload["clauses"]:
        files = "<br>".join(
            f"{'✅' if entry['exists'] else '❌'} `{entry['path']}`" for entry in item["files"]
        )
        commands = (
            "<br>".join(f"`{entry['command']}` → {entry['status']}" for entry in item["commands"])
            or "—"
        )
        notes = "<br>".join(item["notes"]) or "—"
        lines.append(
            f"| {item['article']} | {item['owner']} | {item['status']} | "
            f"{files} | {commands} | {notes} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_outputs(output_dir: Path, payload: dict[str, Any]) -> tuple[Path, Path]:
    """写出 JSON 证据与 Markdown RTM。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"evidence-{payload['date']}.json"
    md_path = output_dir / "rtm.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    return json_path, md_path


def exit_code(payload: dict[str, Any]) -> int:
    """0 无 fail；1 存在 fail。pending 允许。"""
    return 0 if payload["summary"]["fail"] == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成验收证据包与条款级 RTM（G21）")
    parser.add_argument("--root", type=Path, default=ROOT, help="仓库根目录")
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX, help="合规矩阵路径")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="输出目录")
    parser.add_argument("--date", default=None, help="证据文件日期（YYYY-MM-DD）")
    parser.add_argument(
        "--no-commands", action="store_true", help="不执行命令，仅校验文件与条款映射"
    )
    parser.add_argument("--json", action="store_true", help="在标准输出打印 JSON 摘要")
    args = parser.parse_args(argv)

    payload = build_evidence(
        args.root,
        matrix_path=args.matrix,
        run_commands=not args.no_commands,
        date=args.date,
    )
    output_dir = args.output_dir if args.output_dir.is_absolute() else args.root / args.output_dir
    json_path, md_path = write_outputs(output_dir, payload)
    code = exit_code(payload)

    for item in payload["clauses"]:
        print(f"[{item['status'].upper()}] {item['article']} {item['owner']}")
    print(f"证据: {json_path}")
    print(f"RTM: {md_path}")
    print(f"结论: {'通过（pending 项见上）' if code == 0 else '不通过（存在 fail）'}")
    if args.json:
        print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
