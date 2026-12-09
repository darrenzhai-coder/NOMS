"""应用配置模型与校验（不执行任何 I/O）。

配置文件读取、环境变量解析、``${DATA_DIR}`` 展开均在
``nom.adapters.config_loader`` 完成；本模块只定义不可变数据模型与纯校验逻辑。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from nom import __version__
from nom.domain.config_schema import ThresholdConfig
from nom.domain.retention import RetentionPolicy

__all__ = [
    "AnalysisConfig",
    "AppConfig",
    "AuthConfig",
    "ConcurrencyConfig",
    "ConfigIssue",
    "DataConfig",
    "DiagnosisConfig",
    "ExternalSourceConfig",
    "ExternalSourcesConfig",
    "KbConfig",
    "LoggingConfig",
    "PlatformConfig",
    "QualityGateConfig",
    "RetentionConfig",
    "RulesConfig",
    "Settings",
    "StorageConfig",
    "ThresholdConfig",
    "TimeSourceConfig",
]


@dataclass(frozen=True, slots=True)
class ConfigIssue:
    """一条配置校验问题。"""

    field: str
    message: str


@dataclass(frozen=True, slots=True)
class AppConfig:
    """``app`` 段。"""

    name: str = "NOMS"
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
class RetentionConfig:
    """分级保留策略（ADR-0018）；``audit_days=0`` 表示审计数据永久保留。"""

    time_series_days: int = 540
    structured_days: int = 540
    unstructured_days: int = 540
    audit_days: int = 0


@dataclass(frozen=True, slots=True)
class KbConfig:
    """``kb`` 段：知识库检索来源与访问开关（AC-KB-01）。

    ``include_demo`` 为真时合并内置演示条目（保证最小应用可用）；
    ``dev_mode`` 为真时返回 ``ingest_mode=dev`` 的未验收文档。
    """

    include_demo: bool = True
    dev_mode: bool = True
    manifest: Path = Path("datasets/kb/manifest.csv")
    index: Path = Path("datasets/kb/index/kb.sqlite")


@dataclass(frozen=True, slots=True)
class LlmConfig:
    """``llm`` 段：LLM 表述层配置（F-KB-02、ADR-0021、C-AI-12）。

    默认关闭，离线形态不产生任何网络连接。``api_key`` 只允许来自
    环境变量或 ``local.yaml``，不得写入 ``default.yaml``；``repr=False``
    防止异常日志泄漏。

    ``decision_mode`` 只允许：
    - ``advisory``：仅表述与建议，需人工确认（默认）；
    - ``advisory_with_vote``：额外把建议作为诊断详情的参考判据展示，
      仍不改变三态结论、健康分、RUL 与预警等级。
    """

    enabled: bool = False
    endpoint: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    api_key_env: str = "NOM_LLM_API_KEY"
    api_key: str | None = field(default=None, repr=False)
    timeout_ms: int = 5000
    max_tokens: int = 512
    temperature: float = 0.2
    decision_mode: str = "advisory"


@dataclass(frozen=True, slots=True)
class TimeSourceConfig:
    """时间源配置（F-SYS-10、ADR-0017）。"""

    enabled: bool = True
    servers: tuple[str, ...] = ()
    max_offset_ms: float = 100.0
    timeout_ms: int = 500


@dataclass(frozen=True, slots=True)
class DataConfig:
    """``data`` 段。"""

    db_path: Path = Path("db/nom.db")
    ts_dir: Path = Path("ts")
    retention_days: int = 540
    refueling_cycle_days: int = 540
    retention: RetentionConfig = RetentionConfig()
    backup_dir: Path = Path("db/backups")
    backup_keep: int = 7
    quality_gate: QualityGateConfig = QualityGateConfig()

    def to_retention_policy(self) -> RetentionPolicy:
        """构造分级保留策略（ADR-0018）。"""
        return RetentionPolicy(
            time_series_days=self.retention.time_series_days,
            structured_days=self.retention.structured_days,
            unstructured_days=self.retention.unstructured_days,
            audit_days=self.retention.audit_days,
        )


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
class StorageConfig:
    """``storage`` 段（F-DATA-07、ADR-0012）。"""

    max_bytes: int | None = None  # None = 无限制


@dataclass(frozen=True, slots=True)
class ExternalSourceConfig:
    """单个外部数据源配置（F-DATA-05、ADR-0010）。"""

    name: str = ""
    type: str = ""  # dcs / third_party / file_drop
    endpoint: str = ""
    auth_token: str | None = None
    whitelist: tuple[str, ...] = ()
    poll_interval_ms: int = 5000
    quality_fallback: str = "bad"
    timeout_seconds: float = 10.0
    options: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ExternalSourcesConfig:
    """sources 段：外部只读数据源族配置。"""

    sources: tuple[ExternalSourceConfig, ...] = ()
    enabled: bool = False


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
    storage: StorageConfig = StorageConfig()
    external_sources: ExternalSourcesConfig = ExternalSourcesConfig()
    time_source: TimeSourceConfig = TimeSourceConfig()
    performance: ThresholdConfig | None = None
    kb: KbConfig = KbConfig()
    llm: LlmConfig = LlmConfig()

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
        if data.refueling_cycle_days <= 0:
            issues.append(ConfigIssue("data.refueling_cycle_days", "必须为正整数"))
        elif data.retention_days < data.refueling_cycle_days:
            issues.append(
                ConfigIssue(
                    "data.retention_days",
                    f"({data.retention_days} 天) 低于换料周期折算值 "
                    f"({data.refueling_cycle_days} 天)，拒绝启动",
                )
            )
        if data.retention.time_series_days <= 0:
            issues.append(ConfigIssue("data.retention.time_series_days", "必须为正整数"))
        if data.retention.structured_days <= 0:
            issues.append(ConfigIssue("data.retention.structured_days", "必须为正整数"))
        if data.retention.unstructured_days <= 0:
            issues.append(ConfigIssue("data.retention.unstructured_days", "必须为正整数"))
        if data.retention.audit_days < 0:
            issues.append(ConfigIssue("data.retention.audit_days", "不能为负"))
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

        sto = self.storage
        if sto.max_bytes is not None and sto.max_bytes <= 0:
            issues.append(ConfigIssue("storage.max_bytes", "必须为正整数或 null"))

        ts_conf = self.time_source
        if ts_conf.max_offset_ms <= 0:
            issues.append(ConfigIssue("time_source.max_offset_ms", "必须为正数"))
        if ts_conf.timeout_ms <= 0:
            issues.append(ConfigIssue("time_source.timeout_ms", "必须为正整数"))
        if any(not server.strip() for server in ts_conf.servers):
            issues.append(ConfigIssue("time_source.servers", "不能包含空服务器名"))

        # 外部数据源校验
        for idx, src in enumerate(self.external_sources.sources):
            prefix = f"external_sources.sources[{idx}]"
            if not src.name:
                issues.append(ConfigIssue(f"{prefix}.name", "不能为空"))
            if src.type not in {"dcs", "third_party", "file_drop"}:
                issues.append(ConfigIssue(f"{prefix}.type", "必须是 dcs/third_party/file_drop"))
            if not src.endpoint:
                issues.append(ConfigIssue(f"{prefix}.endpoint", "不能为空"))
            if src.poll_interval_ms < 0:
                issues.append(ConfigIssue(f"{prefix}.poll_interval_ms", "不能为负"))
            if src.timeout_seconds <= 0:
                issues.append(ConfigIssue(f"{prefix}.timeout_seconds", "必须为正数"))
            if src.quality_fallback not in {"good", "suspect", "bad", "missing", "unknown"}:
                issues.append(ConfigIssue(f"{prefix}.quality_fallback", "非法质量位"))

        # LLM 表述层（F-KB-02、ADR-0021）：不参与判定，默认离线。
        llm = self.llm
        if not llm.endpoint.startswith(("http://", "https://")):
            issues.append(ConfigIssue("llm.endpoint", "必须是 http(s) 地址"))
        if not 0 < llm.timeout_ms <= 60_000:
            issues.append(ConfigIssue("llm.timeout_ms", "必须在 1..60000 毫秒"))
        if not 1 <= llm.max_tokens <= 8192:
            issues.append(ConfigIssue("llm.max_tokens", "必须在 1..8192"))
        if not 0.0 <= llm.temperature <= 2.0:
            issues.append(ConfigIssue("llm.temperature", "必须在 0..2"))
        if llm.decision_mode not in {"advisory", "advisory_with_vote"}:
            issues.append(
                ConfigIssue(
                    "llm.decision_mode",
                    "只能是 advisory/advisory_with_vote；autonomous 需 E-06 联网豁免会签后另行评审",
                )
            )
        return issues
