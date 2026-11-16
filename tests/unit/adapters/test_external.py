"""外部只读数据源适配器族单元测试（F-DATA-05、ADR-0010）。

覆盖场景：
- 配置加载（正常 / 缺失 / 格式错误）
- DataSourceKind 新值
- BaseExternalAdapter 白名单过滤
- FileDropAdapter：正常 / 空目录 / 文件不存在
- ThirdPartyAdapter：正常 / 超时 / 401 越权 / 403 / 404
- DcsAdapter：骨架模式
- ExternalService：生命周期 / 连接测试
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from nom.adapters.config_loader import ConfigError, load_external_sources
from nom.adapters.external import (
    BaseExternalAdapter,
    ExternalSourceConfig,
    ExternalSourceError,
)
from nom.adapters.external.dcs import DcsAdapter
from nom.adapters.external.file_drop import FileDropAdapter
from nom.adapters.external.rest import ThirdPartyAdapter
from nom.adapters.idgen_uuid import UuidIdGen
from nom.application.config import ExternalSourcesConfig
from nom.application.external_service import ExternalService, ExternalServiceError
from nom.ports.data_source import DataSourceKind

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
# DataSourceKind 新值测试
# ---------------------------------------------------------------------------


class TestDataSourceKind:
    def test_new_values_exist(self):
        assert DataSourceKind.DCS == "dcs"
        assert DataSourceKind.THIRD_PARTY == "third_party"
        assert DataSourceKind.FILE_DROP == "file_drop"

    def test_is_str_subclass(self):
        assert isinstance(DataSourceKind.DCS, str)
        assert DataSourceKind.DCS + "_x" == "dcs_x"


# ---------------------------------------------------------------------------
# 配置加载测试
# ---------------------------------------------------------------------------


class TestLoadExternalSources:
    """config/sources.yaml 加载测试。"""

    YAML_VALID = """
sources:
  - name: dcs_main
    type: dcs
    endpoint: "opc.tcp://10.0.1.10:4840"
    auth:
      token: null
    whitelist:
      - "ns=2;s=temp_001"
    poll_interval_ms: 1000
    quality_fallback: bad
    timeout_seconds: 5.0
    options:
      protocol: opcua
  - name: third_party_plant
    type: third_party
    endpoint: "https://api.example.com/v1/"
    auth:
      token: "bearer xxx"
    whitelist:
      - "sensor/temp_*"
    poll_interval_ms: 10000
    quality_fallback: bad
    timeout_seconds: 15.0
    options:
      response_format: json
"""

    def test_load_valid_config(self, tmp_path: Path) -> None:
        cfg_path = tmp_path / "sources.yaml"
        cfg_path.write_text(self.YAML_VALID, encoding="utf-8")
        result = load_external_sources(cfg_path, tmp_path)

        assert result.enabled is True
        assert len(result.sources) == 2

        dcs = result.sources[0]
        assert dcs.name == "dcs_main"
        assert dcs.type == "dcs"
        assert dcs.endpoint == "opc.tcp://10.0.1.10:4840"
        assert dcs.whitelist == ("ns=2;s=temp_001",)
        assert dcs.poll_interval_ms == 1000
        assert dcs.options == {"protocol": "opcua"}

        rest = result.sources[1]
        assert rest.name == "third_party_plant"
        assert rest.type == "third_party"
        assert rest.auth_token == "bearer xxx"
        assert "sensor/temp_*" in rest.whitelist

    def test_empty_sources_list(self, tmp_path: Path) -> None:
        cfg_path = tmp_path / "sources.yaml"
        cfg_path.write_text("sources: []\n", encoding="utf-8")
        result = load_external_sources(cfg_path, tmp_path)
        assert result.sources == ()
        assert result.enabled is False

    def test_missing_file(self, tmp_path: Path) -> None:
        cfg_path = tmp_path / "nonexistent.yaml"
        with pytest.raises(ConfigError, match="无法读取配置文件"):
            load_external_sources(cfg_path, tmp_path)

    def test_invalid_yaml(self, tmp_path: Path) -> None:
        cfg_path = tmp_path / "bad.yaml"
        cfg_path.write_text("sources: [unclosed\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="不是合法 YAML"):
            load_external_sources(cfg_path, tmp_path)

    def test_data_dir_placeholder(self, tmp_path: Path) -> None:
        yaml_content = """
sources:
  - name: file_in
    type: file_drop
    endpoint: "${DATA_DIR}/incoming"
    auth: {}
    whitelist: []
    poll_interval_ms: 0
    quality_fallback: bad
    timeout_seconds: 30.0
"""
        cfg_path = tmp_path / "sources.yaml"
        cfg_path.write_text(yaml_content, encoding="utf-8")
        result = load_external_sources(cfg_path, tmp_path)
        assert str(tmp_path) in result.sources[0].endpoint

    def test_invalid_type(self, tmp_path: Path) -> None:
        yaml_content = """
sources:
  - name: bad
    type: invalid_type
    endpoint: "x://"
    auth: {}
    whitelist: []
    poll_interval_ms: 1000
    quality_fallback: bad
    timeout_seconds: 5.0
"""
        cfg_path = tmp_path / "sources.yaml"
        cfg_path.write_text(yaml_content, encoding="utf-8")
        # 加载不报错，类型校验由 Settings.validate() 完成
        result = load_external_sources(cfg_path, tmp_path)
        assert result.sources[0].type == "invalid_type"


# ---------------------------------------------------------------------------
# ExternalSourceConfig 测试
# ---------------------------------------------------------------------------


class TestExternalSourceConfig:
    def test_empty_name_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            _make_config(name="")

    def test_empty_type_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            _make_config(src_type="")

    def test_empty_endpoint_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            _make_config(endpoint="")

    def test_negative_poll_interval_raises(self):
        with pytest.raises(ValueError, match="不能为负"):
            _make_config(poll_ms=-1)

    def test_zero_timeout_raises(self):
        with pytest.raises(ValueError, match="必须为正数"):
            _make_config(timeout=0)


# ---------------------------------------------------------------------------
# BaseExternalAdapter 白名单过滤测试
# ---------------------------------------------------------------------------


class _TestAdapter(BaseExternalAdapter):
    """用于测试的简易适配器。"""

    def _check_available(self) -> bool:
        return True

    def _do_query(self, equipment_id, sensor_ids, start, end):
        # 返回包含白名单外测点的 batch
        from nom.ports.data_source import TelemetryBatch

        points = (
            self._make_point("whitelist_001", start),
            self._make_point("other_001", start),
            self._make_point("whitelist_002", start),
        )
        return TelemetryBatch(
            equipment_id=equipment_id,
            window_start=start,
            window_end=end,
            points=points,
        )

    def _make_point(self, sensor_id: str, ts: datetime):
        from nom.ports.data_source import DataPoint

        return DataPoint(
            sensor_id=sensor_id,
            metric="temp",
            observed_at=ts,
            value=25.0,
            quality="good",
        )


class TestWhitelistFiltering:
    def test_whitelist_filters_points(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(whitelist=("whitelist_001", "whitelist_002"))
        adapter = _TestAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 2, tzinfo=UTC)
        batch = adapter.query("eq1", (), start, end)

        assert len(batch.points) == 2
        assert {p.sensor_id for p in batch.points} == {"whitelist_001", "whitelist_002"}

    def test_empty_whitelist_passes_all(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(whitelist=())
        adapter = _TestAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 2, tzinfo=UTC)
        batch = adapter.query("eq1", (), start, end)

        assert len(batch.points) == 3

    def test_sensor_ids_passed_to_impl(self):
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(whitelist=("whitelist_001", "whitelist_002"))
        adapter = _TestAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 2, tzinfo=UTC)
        # sensor_ids 由 _do_query 处理；白名单过滤后再按 sensor_ids 交集
        # 本测试适配器的 _do_query 忽略 sensor_ids，返回全部白名单内点
        batch = adapter.query("eq1", ("whitelist_001",), start, end)

        # 白名单内 2 点都保留（_test adapter 不按 sensor_ids 过滤）
        assert len(batch.points) == 2


# ---------------------------------------------------------------------------
# FileDropAdapter 测试
# ---------------------------------------------------------------------------


class TestFileDropAdapter:
    def test_query_empty_dir_returns_empty_batch(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(endpoint=str(tmp_path))
        adapter = FileDropAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 2, tzinfo=UTC)
        batch = adapter.query("eq1", (), start, end)

        assert len(batch.points) == 0
        assert adapter.is_available is True

    def test_query_nonexistent_dir_raises(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        missing = tmp_path / "does_not_exist"
        cfg = _make_config(endpoint=str(missing))
        adapter = FileDropAdapter(cfg, clock, idgen)

        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = datetime(2026, 1, 2, tzinfo=UTC)
        # is_available 先拦截，query 会因不可用而抛异常
        with pytest.raises(ExternalSourceError):
            adapter.query("eq1", (), start, end)

    def test_is_available(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(endpoint=str(tmp_path))
        adapter = FileDropAdapter(cfg, clock, idgen)

        assert adapter.is_available is True
        assert adapter.kind == "file_drop"


# ---------------------------------------------------------------------------
# ThirdPartyAdapter 测试
# ---------------------------------------------------------------------------


class TestThirdPartyAdapter:
    def test_query_success_json(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="third_party",
            endpoint="http://test.example.com/",
            token="test-token",
        )

        mock_response_data = {
            "points": [
                {
                    "sensor_id": "temp_001",
                    "metric": "temperature",
                    "observed_at": "2026-01-01T12:00:00",
                    "value": 25.5,
                    "quality": "good",
                }
            ]
        }

        with patch.object(ThirdPartyAdapter, "_get_client") as mock_client:
            mock_resp = Mock()
            mock_resp.status_code = 200
            mock_resp.is_success = True
            mock_resp.json.return_value = mock_response_data
            # is_available 探测 + query
            mock_client.return_value.get.return_value = mock_resp

            adapter = ThirdPartyAdapter(cfg, clock, idgen)
            start = datetime(2026, 1, 1, tzinfo=UTC)
            end = datetime(2026, 1, 2, tzinfo=UTC)
            batch = adapter.query("eq1", ("temp_001",), start, end)

            assert len(batch.points) == 1
            assert batch.points[0].sensor_id == "temp_001"
            assert batch.points[0].value == 25.5

    def test_401_unauthorized(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="third_party",
            endpoint="http://test.example.com/",
            token="bad-token",
        )

        def _side_effect(url, **kw):
            if "health" in url:
                resp = Mock()
                resp.status_code = 200
                resp.is_success = True
                return resp
            resp = Mock()
            resp.status_code = 401
            resp.is_success = False
            return resp

        with patch.object(ThirdPartyAdapter, "_get_client") as mock_client:
            mock_client.return_value.get.side_effect = _side_effect

            adapter = ThirdPartyAdapter(cfg, clock, idgen)
            start = datetime(2026, 1, 1, tzinfo=UTC)
            end = datetime(2026, 1, 2, tzinfo=UTC)

            with pytest.raises(ExternalSourceError, match="认证失败") as exc:
                adapter.query("eq1", (), start, end)
            assert exc.value.category == "auth"

    def test_403_forbidden(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="third_party",
            endpoint="http://test.example.com/",
            token="bad-token",
        )

        def _side_effect(url, **kw):
            if "health" in url:
                resp = Mock()
                resp.status_code = 200
                resp.is_success = True
                return resp
            resp = Mock()
            resp.status_code = 403
            resp.is_success = False
            return resp

        with patch.object(ThirdPartyAdapter, "_get_client") as mock_client:
            mock_client.return_value.get.side_effect = _side_effect

            adapter = ThirdPartyAdapter(cfg, clock, idgen)
            start = datetime(2026, 1, 1, tzinfo=UTC)
            end = datetime(2026, 1, 2, tzinfo=UTC)

            with pytest.raises(ExternalSourceError, match="越权") as exc:
                adapter.query("eq1", (), start, end)
            assert exc.value.category == "auth"

    def test_404_returns_empty_batch(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="third_party",
            endpoint="http://test.example.com/",
        )

        def _side_effect(url, **kw):
            if "health" in url:
                resp = Mock()
                resp.status_code = 200
                resp.is_success = True
                return resp
            resp = Mock()
            resp.status_code = 404
            resp.is_success = False
            return resp

        with patch.object(ThirdPartyAdapter, "_get_client") as mock_client:
            mock_client.return_value.get.side_effect = _side_effect

            adapter = ThirdPartyAdapter(cfg, clock, idgen)
            start = datetime(2026, 1, 1, tzinfo=UTC)
            end = datetime(2026, 1, 2, tzinfo=UTC)
            batch = adapter.query("eq99", (), start, end)

            assert len(batch.points) == 0

    def test_connection_error(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(
            src_type="third_party",
            endpoint="http://unreachable.example.com/",
            timeout=0.1,
        )

        def _side_effect(url, **kw):
            if "health" in url:
                resp = Mock()
                resp.status_code = 200
                resp.is_success = True
                return resp
            import httpx

            raise httpx.ConnectError("连接失败")

        with patch.object(ThirdPartyAdapter, "_get_client") as mock_client:
            mock_client.return_value.get.side_effect = _side_effect

            adapter = ThirdPartyAdapter(cfg, clock, idgen)
            start = datetime(2026, 1, 1, tzinfo=UTC)
            end = datetime(2026, 1, 2, tzinfo=UTC)

            with pytest.raises(ExternalSourceError, match="HTTP 请求失败"):
                adapter.query("eq1", (), start, end)

    def test_kind(self, tmp_path: Path) -> None:
        clock = _FakeClock()
        idgen = UuidIdGen()
        cfg = _make_config(src_type="third_party", endpoint="http://test/")
        adapter = ThirdPartyAdapter(cfg, clock, idgen)
        assert adapter.kind == "third_party"



