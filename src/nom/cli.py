"""命令行入口（C-ARCH-15）。

参数优先级高于配置文件；``--check`` 为严格只读自检（C-ARCH-16）。
本模块只负责参数解析、结果呈现与退出码，装配逻辑集中在 ``nom.bootstrap``。
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nom import __version__
from nom.application.config import Settings

__all__ = ["EXIT_FAILED", "EXIT_OK", "EXIT_UNIMPLEMENTED", "build_parser", "main", "load_settings"]

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_UNIMPLEMENTED = 3

_LOGGER = logging.getLogger("nom.cli")

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def build_parser() -> argparse.ArgumentParser:
    """构造 CLI 解析器，覆盖文档规定的全部参数。"""
    parser = argparse.ArgumentParser(
        prog="nom",
        description="NOMS 核电智能运维平台（只做辅助决策，不生成生产控制指令）",
    )
    parser.add_argument("--version", action="version", version=f"nom {__version__}")
    parser.add_argument("--host", dest="host", default=None, help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", dest="port", type=int, default=None, help="监听端口")
    parser.add_argument("--data-dir", dest="data_dir", type=Path, default=None, help="数据目录")
    parser.add_argument("--config", dest="config", type=Path, default=None, help="配置文件路径")
    parser.add_argument(
        "--log-level",
        dest="log_level",
        default=None,
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="日志级别",
    )
    parser.add_argument(
        "--no-browser", dest="no_browser", action="store_true", help="不自动打开浏览器"
    )
    parser.add_argument(
        "--strict-port", dest="strict_port", action="store_true", help="端口被占用时拒绝启动"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", dest="check", action="store_true", help="只读启动自检后退出")
    mode.add_argument("--backup", dest="backup", action="store_true", help="执行一次备份后退出")
    mode.add_argument(
        "--restore", dest="restore", type=Path, metavar="BACKUP", help="从备份恢复后退出"
    )
    parser.add_argument(
        "--cleanup", dest="cleanup", action="store_true", help="执行一次分级保留清理后退出"
    )
    parser.add_argument(
        "--dry-run", dest="dry_run", action="store_true", help="与 --cleanup 连用，只统计不删除"
    )
    return parser


def load_settings(
    config_path: Path | None = None,
    cli_overrides: Mapping[str, Any] | None = None,
) -> Settings:
    """加载配置（延迟导入装配根，保持本模块无基础设施依赖）。"""
    from nom.bootstrap import load_settings as bootstrap_load

    return bootstrap_load(config_path=config_path, cli_overrides=cli_overrides)


def _cli_overrides(args: argparse.Namespace) -> dict[str, object]:
    """把非空 CLI 参数转成配置覆盖项。"""
    overrides: dict[str, object] = {}
    if args.host is not None:
        overrides["listen_host"] = args.host
    if args.port is not None:
        overrides["listen_port"] = args.port
    if args.data_dir is not None:
        overrides["data_dir"] = args.data_dir
    if args.log_level is not None:
        overrides["log_level"] = args.log_level
    if args.no_browser:
        overrides["open_browser"] = "never"
    if args.strict_port:
        overrides["strict_port"] = True
    return overrides


def _load(args: argparse.Namespace) -> Settings | None:
    """加载配置；任何失败都记录并返回 None，由调用方转退出码。"""
    try:
        return load_settings(config_path=args.config, cli_overrides=_cli_overrides(args))
    except Exception as exc:  # noqa: BLE001 - 配置阶段失败必须转为退出码而非堆栈
        _LOGGER.error("配置错误：%s", exc)
        return None


def _configure_logging(settings: Settings, *, to_file: bool) -> None:
    """初始化日志；只读模式禁止落盘与建目录（C-ARCH-16）。"""
    from nom.bootstrap import setup_logging

    setup_logging(settings, to_file=to_file)


def _run_check(settings: Settings) -> int:
    """执行只读自检并输出结果。"""
    from nom.bootstrap import collect_checks

    report = collect_checks(settings, include_port=True)
    for item in report.items:
        level = logging.INFO if item.ok else logging.ERROR
        state = "OK" if item.ok else "FAIL"
        _LOGGER.log(level, "[%s] %s: %s", state, item.name, item.detail)
    _LOGGER.info("自检结果：%s", "通过" if report.ok else "未通过")
    return EXIT_OK if report.ok else EXIT_FAILED


def main(argv: list[str] | None = None) -> int:
    """CLI 主入口，返回进程退出码。

    ``nom service ...`` 分流到服务子命令（D-02、ADR-0006）；
    其余参数与返回值保持单进程全功能模式不变。
    """
    argv_list = list(sys.argv[1:] if argv is None else argv)
    if argv_list and argv_list[0] == "service":
        from nom.services.cli import service_main

        return service_main(argv_list[1:])

    parser = build_parser()
    args = parser.parse_args(argv_list)

    # 配置加载前先给一个基础日志配置，保证错误可见（仅 stdout）。
    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT, stream=sys.stdout)

    settings = _load(args)
    if settings is None:
        return EXIT_FAILED
    read_only = bool(args.check or args.backup or args.restore is not None)
    _configure_logging(settings, to_file=not read_only)

    if args.check:
        return _run_check(settings)
    if args.cleanup:
        from nom.retention_cli import run_retention_cleanup

        return run_retention_cleanup(settings, dry_run=bool(args.dry_run))
    if args.backup:
        from nom.bootstrap import run_backup

        return run_backup(settings)
    if args.restore is not None:
        from nom.bootstrap import run_restore

        return run_restore(settings, args.restore)

    from nom.bootstrap import serve

    return serve(settings, config_path=args.config)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
