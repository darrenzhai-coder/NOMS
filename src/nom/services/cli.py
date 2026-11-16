"""``nom service`` 子命令（D-02、ADR-0006）。

用法::

    nom service --name api --data-dir /var/lib/nom --strict-port
    nom service --name writer --port 8090
    nom service --name rules --check

不改变 ``nom`` 默认行为：不带 ``service`` 时仍为单进程全功能模式。
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from nom.application.config import Settings
from nom.services.registry import SERVICE_NAMES, SERVICE_SPECS

__all__ = ["EXIT_OK", "EXIT_USAGE", "build_parser", "service_main"]

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"

_LOGGER = logging.getLogger("nom.services.cli")


def build_parser() -> argparse.ArgumentParser:
    """构造服务子命令解析器。"""
    parser = argparse.ArgumentParser(
        prog="nom service",
        description="按 ADR-0006 启动单个服务进程（api/writer/rules/model/report）",
    )
    parser.add_argument(
        "--name",
        dest="name",
        default=None,
        choices=list(SERVICE_NAMES),
        help="服务名称（--list 时可省略）",
    )
    parser.add_argument("--host", dest="host", default=None, help="监听地址（非 api 强制回环）")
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
        "--check", dest="check", action="store_true", help="只读自检后退出（不启动服务）"
    )
    parser.add_argument(
        "--list", dest="list_services", action="store_true", help="列出服务清单与端口后退出"
    )
    return parser


def _cli_overrides(args: argparse.Namespace) -> dict[str, object]:
    """把非空参数转成配置覆盖项（优先级高于配置文件，C-ARCH-15）。"""
    overrides: dict[str, object] = {}
    if args.host is not None:
        overrides["listen_host"] = args.host
    if args.port is not None:
        overrides["listen_port"] = args.port
    if args.data_dir is not None:
        overrides["data_dir"] = args.data_dir
    if args.log_level is not None:
        overrides["log_level"] = args.log_level
    overrides["open_browser"] = "never"
    overrides["strict_port"] = True
    return overrides


def _load(args: argparse.Namespace) -> Settings | None:
    """加载配置；失败返回 ``None``。"""
    from nom.bootstrap import load_settings

    try:
        return load_settings(config_path=args.config, cli_overrides=_cli_overrides(args))
    except Exception as exc:  # noqa: BLE001 - 配置失败转退出码
        _LOGGER.error("配置错误：%s", exc)
        return None


def _print_services() -> None:
    """输出服务清单（名称/默认端口/写权限/对外）。"""
    for spec in SERVICE_SPECS:
        external = "对外" if not spec.loopback_only else "仅回环"
        write = "写" if spec.writable else "只读"
        print(f"{spec.name:<8} {spec.default_port:<6} {write:<4} {external:<6} {spec.description}")


def service_main(argv: list[str] | None = None) -> int:
    """服务子命令入口，返回进程退出码。"""
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format=_LOG_FORMAT, stream=sys.stdout)

    if args.list_services:
        _print_services()
        return EXIT_OK

    if args.name is None:
        parser.error(f"--name 必填；可选：{', '.join(SERVICE_NAMES)}")

    settings = _load(args)
    if settings is None:
        return EXIT_FAILED

    from nom.bootstrap import setup_logging

    if args.check:
        # 只读自检禁止落盘（C-ARCH-16）。
        setup_logging(settings, to_file=False)
        from nom.services.runner import check_service

        return check_service(args.name, settings, host=args.host, port=args.port)

    setup_logging(settings, to_file=True, filename=f"nom-{args.name}.log")
    from nom.services.runner import run_service

    return run_service(
        args.name,
        settings,
        config_path=args.config,
        host=args.host,
        port=args.port,
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(service_main())
