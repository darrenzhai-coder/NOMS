"""领域层：设备编码序列与枚举值对象（C-DATA-03/04）。

本模块定义 OSA-CBM 设备台账所需的枚举与编码值对象。编码由 ``IdGen`` 端口
生成永不复用的序号（业务规则 C-DATA-03/04），持久化由 application 层仓储负责。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from nom.ports.idgen import IdGen

__all__ = [
    "EquipmentStatus",
    "SensorStatus",
    "SystemKind",
    "EquipmentCode",
    "SiteCode",
    "SystemCode",
    "EquipmentCodeGenerator",
]


# ---------------------------------------------------------------------------
# 枚举值对象
# ---------------------------------------------------------------------------


class EquipmentStatus(StrEnum):
    """设备运行状态。"""

    ONLINE = "online"
    MAINTENANCE = "maintenance"
    RETIRED = "retired"
    DECOMMISSIONED = "decommissioned"


class SensorStatus(StrEnum):
    """测点状态。"""

    ACTIVE = "active"
    DISABLED = "disabled"
    FAULTY = "faulty"


class SystemKind(StrEnum):
    """系统分类（核电厂典型工艺系统）。"""

    PUMP = "pump"
    VALVE = "valve"
    MOTOR = "motor"
    HEAT_EXCHANGER = "heat_exchanger"
    TANK = "tank"
    PIPE = "pipe"
    OTHER = "other"


# ---------------------------------------------------------------------------
# 编码值对象（不可变）
# ---------------------------------------------------------------------------

_ASCII_RE = re.compile(r"^[A-Z][A-Z0-9]{0,5}-\d{1,10}$")


@dataclass(frozen=True, slots=True)
class SiteCode:
    """厂区编码：前缀 + 序号。"""

    prefix: str
    seq: int
    raw: str

    def __str__(self) -> str:
        return self.raw

    @classmethod
    def from_raw(cls, raw: str) -> SiteCode:
        """解析并校验 ASCII 编码。"""
        if not _ASCII_RE.match(raw):
            raise ValueError(f"非法编码格式: {raw!r}")
        prefix, num = raw.split("-", 1)
        seq = int(num, 10)
        if seq <= 0:
            raise ValueError(f"编码序号必须为正整数: {raw!r}")
        return cls(prefix=prefix, seq=seq, raw=raw)


@dataclass(frozen=True, slots=True)
class SystemCode:
    """系统编码：前缀 + 序号。"""

    prefix: str
    seq: int
    raw: str

    def __str__(self) -> str:
        return self.raw

    @classmethod
    def from_raw(cls, raw: str) -> SystemCode:
        if not _ASCII_RE.match(raw):
            raise ValueError(f"非法编码格式: {raw!r}")
        prefix, num = raw.split("-", 1)
        seq = int(num, 10)
        if seq <= 0:
            raise ValueError(f"编码序号必须为正整数: {raw!r}")
        return cls(prefix=prefix, seq=seq, raw=raw)


@dataclass(frozen=True, slots=True)
class EquipmentCode:
    """设备编码：前缀 + 4 位零填充序号（如 ``SP-0001``）。

    编码永不复用是业务规则（C-DATA-03/04），由 application 层仓储保证。
    """

    prefix: str
    seq: int
    raw: str

    def __str__(self) -> str:
        return self.raw

    @classmethod
    def from_raw(cls, raw: str) -> EquipmentCode:
        """解析并校验 ASCII 编码。"""
        if not _ASCII_RE.match(raw):
            raise ValueError(f"非法编码格式: {raw!r}")
        prefix, num = raw.split("-", 1)
        seq = int(num, 10)
        if seq <= 0:
            raise ValueError(f"编码序号必须为正整数: {raw!r}")
        return cls(prefix=prefix, seq=seq, raw=raw)

    @classmethod
    def compose(cls, prefix: str, seq: int) -> EquipmentCode:
        """由前缀与序号构造（序号自动零填充为 4 位）。"""
        if not (1 <= len(prefix) <= 6 and prefix.isascii() and prefix[0].isalpha()):
            raise ValueError(f"非法编码前缀: {prefix!r}")
        if seq <= 0:
            raise ValueError(f"编码序号必须为正整数: {seq!r}")
        raw = f"{prefix}-{seq:04d}"
        return cls(prefix=prefix, seq=seq, raw=raw)


# ---------------------------------------------------------------------------
# 编码生成器（依赖注入 IdGen）
# ---------------------------------------------------------------------------


class EquipmentCodeGenerator:
    """设备编码生成器（C-ARCH-04：外部不确定性经端口注入）。

    每次 ``next_code(prefix)`` 调用 ``IdGen.new_id()`` 取前 4 位十进制数字
    作为序号。不依赖任何持久化层，测试时可用 ``FakeIdGen`` 注入确定性序列。
    编码永不复用由 application 层仓储保证（C-DATA-03/04）。
    """

    __slots__ = ("_idgen",)

    def __init__(self, idgen: IdGen) -> None:
        self._idgen = idgen

    def next_code(self, prefix: str = "SP") -> EquipmentCode:
        """生成下一个设备编码，默认前缀 ``SP``。"""
        uid = self._idgen.new_id()
        digits = "".join(ch for ch in uid if ch.isdigit())[:4]
        seq = int(digits, 10) if digits else 0
        return EquipmentCode.compose(prefix, seq + 1)
