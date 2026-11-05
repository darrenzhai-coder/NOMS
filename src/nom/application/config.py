"""应用配置模型与校验（不执行任何 I/O）。

配置文件读取、环境变量解析、``${DATA_DIR}`` 展开均在
``nom.adapters.config_loader`` 完成；本模块只定义不可变数据模型与纯校验逻辑。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from nom import __version__

__all__ = [
    "AnalysisConfig",
    "AppConfig",
    "AuthConfig",
    "ConcurrencyConfig",
    "ConfigIssue",
    "DataConfig",
    "DiagnosisConfig",
    "LoggingConfig",
    "PlatformConfig",
    "QualityGateConfig",
    "RulesConfig",
    "Settings",
]


@dataclass(frozen=True, slots=True)
class ConfigIssue:
    """一条配置校验问题。"""

    field: str
    message: str


@dataclass(frozen=True, slots=True)
class AppConfig:
    """``app`` 段。"""

    name: str = "NOM"
    # 版本号唯一来源是包元数据（pyproject.toml），配置不再单独维护一份。
    version: str = __version__
    listen_host: str = "127.0.0.1"
    listen_port: int = 8080
    strict_port: bool = False
    open_browser: str = "auto"
    trust_forwarded_headers: bool = False
    # 只读探针令牌：持有者可通过 /api/health 获取完整明细（Q-01 决策）。
    probe_token: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class PlatformConfig:
    """``platform`` 段；``None`` 表示由 ``Platform`` 端口给默认值。"""

    data_dir: Path | None = None
    config_dir: Path | None = None
    log_dir: Path | None = None
    forbid_network_fs: bool = True


@dataclass(frozen=True, slots=True)
class QualityGateConfig:
    """数据质量门限。"""

    range_check: bool = True
    jump_rate_limit: float = 0.25
    flatline_points: int = 10


@dataclass(frozen=True, slots=True)
class DataConfig:
    """``data`` 段。"""

    db_path: Path = Path("db/nom.db")
    ts_dir: Path = Path("ts")
    retention_days: int = 90
    backup_dir: Path = Path("db/backups")
    backup_keep: int = 7
    quality_gate: QualityGateConfig = QualityGateConfig()


@dataclass(frozen=True, slots=True)
class DiagnosisConfig:
    """``diagnosis`` 段。"""

    confidence_high: float = 0.75
    confidence_low: float = 0.45
    min_valid_sensors: int = 4
    health_weights: tuple[int, int, int, int] = (30, 25, 25, 20)


@dataclass(frozen=True, slots=True)
class RulesConfig:
    """``rules`` 段。"""

    dir: Path = Path("config/rules")
    default_cooldown: str = "30m"
    default_sustain_points: int = 3


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    """``analysis`` 段（能效与碳排参数）。"""

    target_efficiency: float = 0.92
    annual_hours: int = 8760
    electricity_price: float = 0.65
    carbon_factor: float = 0.785


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    """``logging`` 段。"""

    level: str = "INFO"
    json: bool = True
    max_bytes: int = 52_428_800
    backup_count: int = 14
    target: str = "file"


@dataclass(frozen=True, slots=True)
class AuthConfig:
    """``auth`` 段。"""

    enabled: bool = True
    session_timeout_minutes: int = 60
    cookie_name: str = "nom_session"
    cookie_secure: str = "auto"
    csrf_enabled: bool = True
    max_failed_attempts: int = 5
    lockout_minutes: int = 15
    bootstrap_admin: str = "random"


@dataclass(frozen=True, slots=True)
class ConcurrencyConfig:
    """``concurrency`` 段（C-ARCH-19 写队列与背压）。"""

    write_queue_max: int = 1000
    write_queue_timeout_ms: int = 2000
    diagnosis_parallel: int = 2


@dataclass(frozen=True, slots=True)
class Settings:
    """合并后的完整配置。"""

    app: AppConfig = AppConfig()
    platform: PlatformConfig = PlatformConfig()
    data: DataConfig = DataConfig()
    diagnosis: DiagnosisConfig = DiagnosisConfig()
    rules: RulesConfig = RulesConfig()
    analysis: AnalysisConfig = AnalysisConfig()
    logging: LoggingConfig = LoggingConfig()
    auth: AuthConfig = AuthConfig()
    concurrency: ConcurrencyConfig = ConcurrencyConfig()

    def with_app(self, **changes: object) -> Settings:
        """返回替换 ``app`` 段字段后的新配置。"""
        return replace(self, app=replace(self.app, **changes))  # type: ignore[arg-type]

    def validate(self) -> list[ConfigIssue]:
        """校验取值范围，返回问题列表（空列表表示通过）。"""
        issues: list[ConfigIssue] = []
        app = self.app
        if not 1 <= app.listen_port <= 65535:
            issues.append(ConfigIssue("app.listen_port", "端口必须在 1..65535"))
        if app.open_browser not in {"auto", "always", "never"}:
            issues.append(ConfigIssue("app.open_browser", "只能是 auto/always/never"))
        if not app.listen_host:
            issues.append(ConfigIssue("app.listen_host", "监听地址不能为空"))

        data = self.data
        if data.retention_days <= 0:
            issues.append(ConfigIssue("data.retention_days", "必须为正整数"))
        if data.backup_keep <= 0:
            issues.append(ConfigIssue("data.backup_keep", "必须为正整数"))
        if not 0 <= data.quality_gate.jump_rate_limit <= 1:
            issues.append(ConfigIssue("data.quality_gate.jump_rate_limit", "必须在 0..1"))
        if data.quality_gate.flatline_points <= 1:
            issues.append(ConfigIssue("data.quality_gate.flatline_points", "必须大于 1"))

        diag = self.diagnosis
        if not 0 <= diag.confidence_low < diag.confidence_high <= 1:
            issues.append(ConfigIssue("diagnosis.confidence", "必须满足 0 ≤ low < high ≤ 1"))
        if diag.min_valid_sensors <= 0:
            issues.append(ConfigIssue("diagnosis.min_valid_sensors", "必须为正整数"))
        if any(weight < 0 for weight in diag.health_weights):
            issues.append(ConfigIssue("diagnosis.health_weights", "权重不能为负"))

        if self.logging.level.upper() not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            issues.append(ConfigIssue("logging.level", "不是合法的日志级别"))
        if self.logging.target not in {"file", "journal", "stdout"}:
            issues.append(ConfigIssue("logging.target", "只能是 file/journal/stdout"))

        auth = self.auth
        if auth.session_timeout_minutes <= 0:
            issues.append(ConfigIssue("auth.session_timeout_minutes", "必须为正整数"))
        if auth.max_failed_attempts <= 0:
            issues.append(ConfigIssue("auth.max_failed_attempts", "必须为正整数"))
        if auth.lockout_minutes < 0:
            issues.append(ConfigIssue("auth.lockout_minutes", "不能为负"))

        conc = self.concurrency
        if conc.write_queue_max <= 0:
            issues.append(ConfigIssue("concurrency.write_queue_max", "必须为正整数"))
        if conc.write_queue_timeout_ms <= 0:
            issues.append(ConfigIssue("concurrency.write_queue_timeout_ms", "必须为正整数"))
        if conc.diagnosis_parallel <= 0:
            issues.append(ConfigIssue("concurrency.diagnosis_parallel", "必须为正整数"))
        return issues
