"""外部只读数据源：DCS 骨架与服务生命周期测试（F-DATA-05、ADR-0010）。

从 ``test_external.py`` 拆出以满足单文件 ≤400 行红线。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from nom.adapters.external import ExternalSourceConfig, ExternalSourceError
from nom.adapters.external.dcs import DcsAdapter
from nom.adapters.idgen_uuid import UuidIdGen
from nom.application.config import ExternalSourcesConfig
from nom.application.external_service import ExternalService, ExternalServiceError

pytestmark = pytest.mark.unit

# ---------------------------------------------------------------------------
# 测试辅助
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _FakeClock:
    """确定性时钟。"""

    def now_utc(self) -> datetime:
        return datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def _make_config(
    *,
    name: str = "test_src",
    src_type: str = "file_drop",
    endpoint: str = "/tmp/test_incoming",
    token: str | None = None,
    whitelist: tuple[str, ...] = (),
    poll_ms: int = 1000,
    quality: str = "bad",
    timeout: float = 5.0,
    options: dict[str, str] | None = None,
) -> ExternalSourceConfig:
    return ExternalSourceConfig(
        name=name,
        type=src_type,
        endpoint=endpoint,
        auth_token=token,
        whitelist=whitelist,
        poll_interval_ms=poll_ms,
        quality_fallback=quality,
        timeout_seconds=timeout,
        options=options or {},
    )


# ---------------------------------------------------------------------------
# DcsAdapter 骨架测试
# ---------------------------------------------------------------------------


class TestDcsAdapter:
    def test_stub_mode_generates_data(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="dcs",
            endpoint="opc.tcp://test:4840",
            whitelist=("ns=2;s=temp_001", "ns=2;s=pressure_002"),
            options={"protocol": "opcua", "stub_mode": "true"},
        )
        adapter = DcsAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 1, 1, tzinfo=UTC)  # 1 小时
        batch = adapter.query("eq1", ("ns=2;s=temp_001",), start, end)

        # 骨架模式应生成确定性数据
        assert len(batch.points) > 0
        assert batch.points[0].sensor_id == "ns=2;s=temp_001"

    def test_real_protocol_not_implemented(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="dcs",
            endpoint="opc.tcp://test:4840",
            options={"protocol": "opcua", "stub_mode": "false"},
        )
        adapter = DcsAdapter(cfg, clock, idgen)

        # stub_mode=false 应被正确解析为非骨架模式
        assert adapter._stub_mode is False
        # 真实协议栈未实现，is_available 为 False
        assert adapter.is_available is False

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 1, 1, tzinfo=UTC)

        with pytest.raises(ExternalSourceError, match="数据源不可用"):
            adapter.query("eq1", (), start, end)

    def test_kind(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(src_type="dcs", endpoint="opc.tcp://test")
        adapter = DcsAdapter(cfg, clock, idgen)
        assert adapter.kind == "dcs"


# ---------------------------------------------------------------------------
# ExternalService 测试
# ---------------------------------------------------------------------------


class TestExternalService:
    def _make_service(self, *sources: ExternalSourceConfig) -> ExternalService:
        cfg = ExternalSourcesConfig(sources=sources, enabled=bool(sources))
        return ExternalService(
            _config=cfg,
            _clock=_FakeClock(),
            _idgen=UuidIdGen(),
        )

    def test_start_stop_lifecycle(self):
        dcs_cfg = _make_config(
            name="dcs1",
            src_type="dcs",
            endpoint="opc.tcp://test",
            options={"stub_mode": "true"},
        )
        service = self._make_service(dcs_cfg)

        service.start_all()
        assert service.get_adapter("dcs1") is not None
        assert service.get_adapter("nonexistent") is None

        statuses = service.list_sources()
        assert len(statuses) == 1
        assert statuses[0].name == "dcs1"
        assert statuses[0].available is True

        service.stop_all()
        assert service.get_adapter("dcs1") is None

    def test_empty_config_no_start(self):
        service = self._make_service()
        service.start_all()
        assert len(service.list_sources()) == 0

    def test_test_connection(self):
        dcs_cfg = _make_config(
            name="dcs1",
            src_type="dcs",
            endpoint="opc.tcp://test",
            options={"stub_mode": "true"},
        )
        service = self._make_service(dcs_cfg)
        service.start_all()

        ok, msg = service.test_connection("dcs1")
        assert ok is True
        assert msg == "ok"

        ok, msg = service.test_connection("nonexistent")
        assert ok is False
        assert "未找到" in msg

    def test_query_delegates_to_adapter(self):
        dcs_cfg = _make_config(
            name="dcs1",
            src_type="dcs",
            endpoint="opc.tcp://test",
            whitelist=("ns=2;s=temp_001",),
            options={"stub_mode": "true"},
        )
        service = self._make_service(dcs_cfg)
        service.start_all()

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 1, 1, tzinfo=UTC)
        batch = service.query("dcs1", "eq1", ("ns=2;s=temp_001",), start, end)

        assert len(batch.points) > 0

    def test_query_unknown_source_raises(self):
        service = self._make_service()
        service.start_all()

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 1, 1, tzinfo=UTC)

        with pytest.raises(ExternalServiceError, match="未找到数据源"):
            service.query("unknown", "eq1", (), start, end)


# ---------------------------------------------------------------------------
# ExternalSourceError 测试
# ---------------------------------------------------------------------------


class TestExternalSourceError:
    def test_error_has_category(self):
        err = ExternalSourceError("src", "msg", category="auth")
        assert err.category == "auth"
        assert "[src] msg" in str(err)

    def test_default_category(self):
        err = ExternalSourceError("src", "msg")
        assert err.category == "runtime"
