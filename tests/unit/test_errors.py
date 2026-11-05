"""错误码与业务异常的单元测试（C-API-02）。"""

from __future__ import annotations

import pytest

from nom.application.errors import AppError, ErrorCode

pytestmark = pytest.mark.unit


def test_error_codes_match_http_status() -> None:
    assert int(ErrorCode.OK) == 200
    assert int(ErrorCode.TOO_MANY_REQUESTS) == 429
    assert int(ErrorCode.STORAGE_EXHAUSTED) == 507


def test_default_message_is_chinese() -> None:
    error = AppError(ErrorCode.NOT_FOUND)
    assert error.message == "不存在"
    assert error.http_status == 404
    assert str(error) == "不存在"


def test_custom_message_overrides_default() -> None:
    error = AppError(ErrorCode.CONFLICT, "设备编码并发冲突")
    assert error.message == "设备编码并发冲突"


def test_repr_hides_detail() -> None:
    error = AppError(ErrorCode.BAD_REQUEST, detail={"raw": "敏感"})
    assert "敏感" not in repr(error)
    assert error.detail == {"raw": "敏感"}
