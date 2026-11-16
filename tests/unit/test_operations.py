"""F-DATA-06 运维数据模型与生命周期元数据单元测试。

覆盖：创建 / 查询 / 关联缺失 / 时间窗口边界 / 生命周期更新。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nom.adapters.operations_sqlite import SqliteOperationsRepository
from nom.application.operations_service import OperationsService, RecordQuery
from nom.domain.operations import (
    Lifecycle,
    OperationsStatus,
)
from nom.ports.clock import Clock
from nom.ports.idgen import IdGen

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# 固定桩
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FixedClock(Clock):
    value: datetime

    def now_utc(self) -> datetime:
        return self.value


class SeqIdGen(IdGen):
    """确定性 ID 生成器：id-N，每次调用递增。"""

    def __init__(self) -> None:
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"id-{self._counter}"


_NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=UTC)


def _make_repo(db_path: Path) -> SqliteOperationsRepository:
    return SqliteOperationsRepository(db_path)


def _make_service(repo: SqliteOperationsRepository) -> OperationsService:
    return OperationsService(repo, idgen=SeqIdGen(), clock=FixedClock(_NOW))


def _init_db(db_path: Path) -> None:
    """初始化表结构（与迁移脚本一致），并预置 E001 设备行供 lifecycle 测试使用。"""
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS equipment (
                id TEXT PRIMARY KEY,
                system_id TEXT NOT NULL,
                code TEXT NOT NULL,
                name TEXT NOT NULL,
                lifecycle_json TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            INSERT OR IGNORE INTO equipment (id, system_id, code, name, created_at, updated_at)
            VALUES ('E001', 'S1', 'EQ001', '测试设备', '', '');
            CREATE TABLE IF NOT EXISTS maintenance_records (
                id TEXT PRIMARY KEY,
                equipment_id TEXT NOT NULL,
                type TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                content TEXT NOT NULL,
                attachments TEXT,
                status TEXT NOT NULL DEFAULT 'confirmed',
                source TEXT NOT NULL DEFAULT 'manual',
                content_sha256 TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS inspection_records (
                id TEXT PRIMARY KEY,
                equipment_id TEXT NOT NULL,
                type TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                content TEXT NOT NULL,
                attachments TEXT,
                status TEXT NOT NULL DEFAULT 'confirmed',
                source TEXT NOT NULL DEFAULT 'manual',
                content_sha256 TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS spare_parts (
                id TEXT PRIMARY KEY,
                equipment_id TEXT NOT NULL,
                type TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                content TEXT NOT NULL,
                attachments TEXT,
                status TEXT NOT NULL DEFAULT 'confirmed',
                source TEXT NOT NULL DEFAULT 'manual',
                content_sha256 TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS lubrication_records (
                id TEXT PRIMARY KEY,
                equipment_id TEXT NOT NULL,
                type TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                content TEXT NOT NULL,
                attachments TEXT,
                status TEXT NOT NULL DEFAULT 'confirmed',
                source TEXT NOT NULL DEFAULT 'manual',
                content_sha256 TEXT,
                created_at TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 维修工单
# ---------------------------------------------------------------------------


class TestMaintenanceRecord:
    def test_create_and_get(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=_NOW,
            operator_id="OP001",
            content={
                "work_order_id": "WO-001",
                "description": "更换润滑油",
                "parts_used": ["oil-filter"],
                "duration_minutes": 120,
            },
        )

        assert record.equipment_id == "E001"
        assert record.type.value == "preventive"
        assert record.content.work_order_id == "WO-001"
        assert record.content.duration_minutes == 120
        assert record.status == OperationsStatus.CONFIRMED
        assert record.content_sha256 != ""

        fetched = svc.get_maintenance(record.id)
        assert fetched is not None
        assert fetched.id == record.id
        assert fetched.content.parts_used == ["oil-filter"]

    def test_list_empty_for_missing_equipment(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        records = svc.list_maintenance(RecordQuery("NONEXISTENT"))
        assert records == []

    def test_time_window_query(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        t0 = datetime(2026, 1, 1, tzinfo=UTC)
        t1 = datetime(2026, 6, 1, tzinfo=UTC)
        t2 = datetime(2026, 12, 1, tzinfo=UTC)

        svc.create_maintenance(
            equipment_id="E001",
            type="corrective",
            recorded_at=t0,
            operator_id="OP001",
            content={"description": "t0"},
        )
        svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=t2,
            operator_id="OP001",
            content={"description": "t2"},
        )

        # 只查 t1 附近（无匹配）
        records = svc.list_maintenance(RecordQuery("E001", from_time=t1, to_time=t1))
        assert len(records) == 0

        # 全窗口
        all_records = svc.list_maintenance(RecordQuery("E001"))
        assert len(all_records) == 2

    def test_attachments_preserved(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_maintenance(
            equipment_id="E001",
            type="emergency",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "紧急维修"},
            attachments=["/path/to/photo.jpg", "/path/to/report.pdf"],
        )
        fetched = svc.get_maintenance(record.id)
        assert fetched is not None
        assert fetched.attachments == ["/path/to/photo.jpg", "/path/to/report.pdf"]


# ---------------------------------------------------------------------------
# 巡检记录
# ---------------------------------------------------------------------------


class TestInspectionRecord:
    def test_create_and_get(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_inspection(
            equipment_id="E002",
            type="daily",
            recorded_at=_NOW,
            operator_id="OP002",
            content={
                "checklist_id": "CL-001",
                "findings": "温度正常",
                "passed": True,
                "notes": "",
            },
        )

        assert record.type.value == "daily"
        assert record.content.passed is True
        assert record.content.checklist_id == "CL-001"

        fetched = svc.get_inspection(record.id)
        assert fetched is not None
        assert fetched.content.findings == "温度正常"


# ---------------------------------------------------------------------------
# 备件台账
# ---------------------------------------------------------------------------


class TestSparePart:
    def test_create_and_get(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_spare_part(
            equipment_id="E003",
            type="in_stock",
            recorded_at=_NOW,
            operator_id="OP003",
            content={
                "part_number": "PN-001",
                "part_name": "密封圈",
                "specification": "DN50",
                "quantity": 10,
                "unit": "个",
                "supplier": "供应商A",
            },
        )

        assert record.type.value == "in_stock"
        assert record.content.quantity == 10
        assert record.content.unit == "个"


# ---------------------------------------------------------------------------
# 润滑记录
# ---------------------------------------------------------------------------


class TestLubricationRecord:
    def test_create_and_get(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_lubrication(
            equipment_id="E004",
            type="routine",
            recorded_at=_NOW,
            operator_id="OP004",
            content={
                "lubricant_type": "锂基脂",
                "amount_liters": 2.5,
                "method": "手动加注",
                "point": "轴承A",
            },
        )

        assert record.type.value == "routine"
        assert record.content.amount_liters == 2.5
        assert record.content.point == "轴承A"


# ---------------------------------------------------------------------------
# 生命周期
# ---------------------------------------------------------------------------


class TestLifecycle:
    def test_initial_lifecycle_is_none(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        lifecycle = svc.get_lifecycle("E999")
        assert lifecycle is None

    def test_maintenance_updates_operating_hours(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        # 首次写入
        svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "维保1", "duration_minutes": 90},
        )
        lifecycle = svc.get_lifecycle("E001")
        assert lifecycle is not None
        assert lifecycle.operating_hours == 1  # 90 // 60 = 1

        # 累加
        svc.create_maintenance(
            equipment_id="E001",
            type="corrective",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "维保2", "duration_minutes": 150},
        )
        lifecycle = svc.get_lifecycle("E001")
        assert lifecycle is not None
        assert lifecycle.operating_hours == 3  # 1 + 2

    def test_zero_duration_no_hours_added(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "短时维保", "duration_minutes": 0},
        )
        lifecycle = svc.get_lifecycle("E001")
        assert lifecycle is not None
        assert lifecycle.operating_hours == 0

    def test_lifecycle_serialization(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)

        lc = Lifecycle(
            installed_at=datetime(2024, 1, 1, tzinfo=UTC),
            commissioned_at=datetime(2024, 1, 2, tzinfo=UTC),
            operating_hours=1234,
        )
        repo.save_lifecycle("E001", lc)

        fetched = repo.get_lifecycle("E001")
        assert fetched is not None
        assert fetched.operating_hours == 1234
        assert fetched.installed_at is not None
        assert fetched.installed_at.year == 2024


# ---------------------------------------------------------------------------
# 关联缺失场景
# ---------------------------------------------------------------------------


class TestAssociationMissing:
    def test_query_nonexistent_equipment_returns_empty(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        query = RecordQuery("NONEXISTENT")
        assert svc.list_maintenance(query) == []
        assert svc.list_inspection(query) == []
        assert svc.list_spare_part(query) == []
        assert svc.list_lubrication(query) == []

    def test_get_nonexistent_record_returns_none(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        assert svc.get_maintenance("missing-id") is None
        assert svc.get_inspection("missing-id") is None
        assert svc.get_spare_part("missing-id") is None
        assert svc.get_lubrication("missing-id") is None


# ---------------------------------------------------------------------------
# 内容 SHA256 校验
# ---------------------------------------------------------------------------


class TestContentIntegrity:
    def test_sha256_computed(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        _init_db(db_path)
        repo = _make_repo(db_path)
        svc = _make_service(repo)

        record = svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "test", "duration_minutes": 60},
        )
        assert len(record.content_sha256) == 64
        # 确定性：相同 content 产生相同 sha256
        record2 = svc.create_maintenance(
            equipment_id="E001",
            type="preventive",
            recorded_at=_NOW,
            operator_id="OP001",
            content={"description": "test", "duration_minutes": 60},
        )
        assert record2.content_sha256 == record.content_sha256
