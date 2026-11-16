"""结构化日志初始化（C-OBS-01/04/06）。

- 每条记录都带 ``request_id``（来自 ``application.context``）。
- 支持 JSON 行格式与轮转文件；不注册任何网络 handler，离线环境零外发。
- ``--check`` 只读模式下调用方必须传 ``to_file=False``（C-ARCH-16）。
"""

from __future__ import annotations

import json
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from nom.application.config import Settings
from nom.application.context import current_request_id
from nom.ports.platform import Platform

__all__ = ["JsonFormatter", "RequestIdFilter", "setup_logging"]

_RESERVED = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelmod",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
    "taskName",
    "request_id",
}


class RequestIdFilter(logging.Filter):
    """为缺少 ``request_id`` 的记录补上当前请求标识。"""

    def filter(self, record: logging.LogRecord) -> bool:
        """补齐字段后放行（永不丢弃记录）。"""
        if not getattr(record, "request_id", ""):
            record.request_id = current_request_id()
        return True


def _iso_utc(created: float) -> str:
    """把 ``time.time()`` 时间戳格式化为 ISO 8601 UTC（不调用 ``datetime.now``）。"""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(created)) + "Z"


class JsonFormatter(logging.Formatter):
    """单行 JSON 格式化器，便于日志采集与审计追溯。"""

    def format(self, record: logging.LogRecord) -> str:
        """把日志记录序列化为一行 JSON。"""
        payload: dict[str, Any] = {
            "time": _iso_utc(record.created),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", ""),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class PlainFormatter(logging.Formatter):
    """人类可读格式，调试与终端场景使用。"""

    def format(self, record: logging.LogRecord) -> str:
        """在标准格式后追加 request_id。"""
        base = super().format(record)
        request_id = getattr(record, "request_id", "")
        return f"{base} request_id={request_id}" if request_id else base


def _resolve_log_dir(settings: Settings, platform: Platform) -> Path:
    """确定日志目录：配置优先，否则用平台默认目录。"""
    return settings.platform.log_dir or platform.log_dir()


def setup_logging(
    settings: Settings,
    platform: Platform,
    *,
    to_file: bool = True,
    stream: Any = None,
    filename: str = "nom.log",
) -> Path | None:
    """初始化根日志器，返回实际使用的日志文件路径（未落文件则为 ``None``）。

    ``filename`` 用于服务化形态下按服务隔离日志文件（ADR-0006 §4）；
    默认 ``nom.log`` 保持单进程行为不变。
    """
    config = settings.logging
    level = getattr(logging, config.level.upper(), logging.INFO)
    if config.json:
        formatter: logging.Formatter = JsonFormatter()
    else:
        formatter = PlainFormatter("%(asctime)s %(levelname)s %(name)s %(message)s")

    handlers: list[logging.Handler] = [logging.StreamHandler(stream)]
    log_path: Path | None = None
    if to_file and config.target == "file":
        log_dir = _resolve_log_dir(settings, platform)
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / filename
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=config.max_bytes,
            backupCount=config.backup_count,
            encoding="utf-8",
        )
        handlers.append(file_handler)

    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(RequestIdFilter())

    logging.basicConfig(level=level, handlers=handlers, force=True)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    return log_path
