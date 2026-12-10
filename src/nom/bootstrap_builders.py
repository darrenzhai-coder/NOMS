"""服务装配构建器（从 ``bootstrap`` 下沉，C-ARCH-02/05）。

本模块只依赖端口与适配器，不导入 ``bootstrap``，避免循环依赖；
``bootstrap`` 负责 re-export 这些函数以保持既有公共 API。
"""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path

from nom.adapters.cleaning_rules_loader import load_cleaning_rules
from nom.adapters.fmea_yaml import load_fmea_entries
from nom.adapters.kb_sqlite import KbSqliteRepository
from nom.adapters.rules_loader import load_rules
from nom.application.causal_service import CausalService  # noqa: F401 - re-export 兼容
from nom.application.config import Settings
from nom.application.external_service import ExternalService
from nom.application.feature_service import FeatureService
from nom.application.fmea_service import FmeaService
from nom.application.kb_service import KbService
from nom.application.operations_service import OperationsService  # noqa: F401
from nom.application.perf_service import PerfService
from nom.application.quality_service import QualityService
from nom.application.rtm_service import RtmService
from nom.application.rul_service import RulService
from nom.application.rule_service import RuleService
from nom.domain.cleaning_rules import CleaningRules
from nom.domain.dataset import GeneratedDataset
from nom.domain.rule_registry import RuleRegistry
from nom.ports.clock import Clock
from nom.ports.data_catalog import DataCatalogProbe
from nom.ports.dataset_publisher import DatasetPublisher
from nom.ports.dataset_writer import DatasetWriter
from nom.ports.idgen import IdGen
from nom.ports.platform import Platform

__all__ = [
    "build_assistant_service",
    "build_cleaning_rules",
    "build_data_catalog_probe",
    "build_dataset_generation",
    "build_dataset_publisher",
    "build_dataset_writer",
    "build_external_service",
    "build_feature_service",
    "build_fmea_service",
    "build_perf_service",
    "build_quality_service",
    "build_rule_service",
    "build_rules",
    "build_rtm_service",
    "build_rul_service",
    "resource_dir",
]

_LOGGER = logging.getLogger("nom.bootstrap_builders")


def resource_dir() -> Path:
    """返回静态资源根目录（开发态为仓库根；PyInstaller 打包态为解包目录）。

    onedir 产物把 datas（``config/``、``templates/``、``alembic/`` 等）放进
    ``_internal``，由 ``sys._MEIPASS`` 指向；此时按源码相对路径推导会得到
    系统临时目录，导致"分类规则配置不存在"而拒绝启动（M4-01-BUG 同类缺陷）。
    """
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parents[2]


def build_dataset_writer(schema_version: str = "1.0.0") -> DatasetWriter:
    """装配数据集写入器（F-DATA-03）。"""
    from nom.adapters.parquet_dataset_writer import ParquetDatasetWriter

    return ParquetDatasetWriter(schema_version=schema_version)


def build_dataset_generation() -> Callable[..., GeneratedDataset]:
    """返回数据集生成函数（application 层纯内存实现）。"""
    from nom.application.dataset_generation import generate_dataset

    return generate_dataset


def build_dataset_publisher() -> DatasetPublisher:
    """装配数据集发布器（D-08、ADR-0007 §6）。"""
    from nom.adapters.dataset_publisher import FilesystemDatasetPublisher

    return FilesystemDatasetPublisher()


def _resolve_rules_dir(settings: Settings, data_dir: Path) -> Path:
    """解析规则目录：优先数据目录覆盖，缺失时回退到随包配置目录。"""
    rules_dir = settings.rules.dir
    if rules_dir.is_absolute():
        return rules_dir
    candidate = data_dir / rules_dir
    if candidate.is_dir():
        return candidate
    return resource_dir() / rules_dir


def build_rules(settings: Settings, *, data_dir: Path) -> RuleRegistry:
    """装配预警规则集（F-SYS-01、C-DOM-03/05/09）。"""
    return load_rules(_resolve_rules_dir(settings, data_dir))


def build_cleaning_rules(settings: Settings, *, data_dir: Path) -> CleaningRules:
    """装配清洗规则（F-EQ-03、C-DOM-03/05/09）。"""
    cleaning_path = _resolve_rules_dir(settings, data_dir) / "cleaning.yaml"
    return load_cleaning_rules(cleaning_path)


def build_rule_service(settings: Settings, *, data_dir: Path) -> RuleService:
    """装配规则服务（F-SYS-01、C-DOM-03/05/09）。"""
    from nom.adapters.rule_registry import RuleRegistryConfigError, YamlRuleRegistry

    rules_dir = _resolve_rules_dir(settings, data_dir)

    try:
        registry = YamlRuleRegistry(rules_dir)
    except RuleRegistryConfigError as exc:
        _LOGGER.exception("规则注册表加载失败，拒绝启动：%s", exc)
        raise

    return RuleService(registry)


def build_quality_service(
    settings: Settings,
    *,
    cleaning_rules: CleaningRules,
    data_dir: Path,
    clock: Clock,
    idgen: IdGen,
    write_queue: object | None = None,
) -> QualityService:
    """装配质量门自检服务（F-EQ-03、GB/T 46129—2025 6.1.3.1）。"""
    from nom.adapters.quality_gate import QualityRepository

    db_path = settings.data.db_path
    if not db_path.is_absolute():
        db_path = data_dir / db_path

    quality_repo = QualityRepository(
        db_path=str(db_path),
        clock=clock,
        write_queue=write_queue,
    )
    return QualityService(
        cleaning_rules=cleaning_rules,
        thresholds=settings.data.quality_gate,
        quality_repo=quality_repo,
        clock=clock,
        idgen=idgen,
    )


def build_rul_service(
    settings: Settings,
    *,
    data_dir: Path,
    clock: Clock,
) -> RulService | None:
    """装配 RUL 预测服务（F-RUL-01、GB/T 46129—2025 6.4.4）。"""
    from nom.adapters.rul_predictor import RulRepository

    db_path = settings.data.db_path
    if not db_path.is_absolute():
        db_path = data_dir / db_path

    try:
        rul_repo = RulRepository(db_path, clock)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("RUL 仓储初始化失败：%r（降级为无仓储模式）", exc)
        rul_repo = None

    return RulService(clock=clock, rul_repository=rul_repo)


def build_perf_service(
    settings: Settings,
    *,
    data_dir: Path,
    clock: Clock,
    process_started: float,
) -> PerfService:
    """装配性能基准服务（F-SYS-13、GB/T 46129—2025 7.4.2.7/9.1.3）。"""
    db_path = settings.data.db_path
    if not db_path.is_absolute():
        db_path = data_dir / db_path

    thresholds = settings.performance if settings.performance is not None else None
    service = PerfService(clock=clock, db_path=db_path, thresholds=thresholds)
    service.measure_stage(process_started)
    return service


def build_data_catalog_probe(settings: Settings, *, data_dir: Path) -> DataCatalogProbe:
    """装配数据分类核验端口（只读探测文件系统与 SQLite）。"""
    from nom.adapters.data_catalog_probe import FilesystemSqliteCatalogProbe

    ts_dir = settings.data.ts_dir
    if not ts_dir.is_absolute():
        ts_dir = data_dir / ts_dir
    return FilesystemSqliteCatalogProbe(
        data_dir=data_dir,
        db_path=settings.data.db_path,
        ts_dir=ts_dir,
    )


def build_fmea_service(resource_dir_path: Path) -> FmeaService | None:
    """装配 FMEA 查询服务（F-FMEA-01、GB/T 46129 6.1.1.1）。"""
    fmea_dir = resource_dir_path / "config" / "fmea"
    if not fmea_dir.is_dir():
        return None
    repo = load_fmea_entries(fmea_dir)
    if repo.size() == 0:
        return None
    return FmeaService(repo)


def build_rtm_service(
    settings: Settings, *, clock: Clock, data_dir: Path, platform: Platform | None = None
) -> RtmService:
    """装配 RTM 服务（F-SYS-12、GB/T 46129—2025 9.1.1）。"""
    spec_path = resource_dir() / "# NOM 文档 v1.md"
    tests_dir = resource_dir() / "tests"
    reports_dir = data_dir / "reports"
    return RtmService(
        clock=clock,
        spec_path=spec_path,
        tests_dir=tests_dir,
        reports_dir=reports_dir,
        platform=platform,
    )


def build_external_service(
    settings: Settings, *, clock: Clock, idgen: IdGen, data_dir: Path
) -> ExternalService | None:
    """装配外部只读数据源服务（F-DATA-05、ADR-0010、GB/T 46129 6.1.2.4）。"""
    from nom.adapters.config_loader import ConfigError, load_external_sources

    sources_path = resource_dir() / "config" / "sources.yaml"
    if not sources_path.is_file():
        _LOGGER.info("外部数据源配置文件不存在：%s（跳过加载）", sources_path)
        return None

    try:
        cfg = load_external_sources(sources_path, data_dir)
    except ConfigError as exc:
        _LOGGER.exception("外部数据源配置读取失败，拒绝启动：%s", exc)
        return None

    if not cfg.sources:
        _LOGGER.info("外部数据源配置为空（跳过加载）")
        return None

    return ExternalService(_config=cfg, _clock=clock, _idgen=idgen)


def build_feature_service(settings: Settings, *, data_dir: Path) -> FeatureService | None:
    """装配特征计算服务（F-FEAT-01、GB/T 46129—2025 6.1.3.2/6.2.4/7.3.2/3）。"""
    from nom.adapters.feature_loader import FeatureRulesConfigError, load_feature_rules

    feature_path = _resolve_rules_dir(settings, data_dir) / "feature.yaml"

    if not feature_path.is_file():
        _LOGGER.info("特征规则配置不存在：%s（跳过加载）", feature_path)
        return None

    try:
        rules = load_feature_rules(feature_path)
    except FeatureRulesConfigError as exc:
        _LOGGER.exception("特征规则加载失败，拒绝启动：%s", exc)
        raise

    return FeatureService(rules)


def build_kb_service(settings: Settings, *, service_mode: bool) -> KbService:
    """装配知识库服务（F-KB-01、AC-KB-01）。

    真实 FTS5 索引位于 ``datasets/kb``；服务化只读进程禁用索引重建（D-03）。
    """
    repository = KbSqliteRepository.from_config(settings.kb, data_dir=settings.platform.data_dir)
    return KbService(
        repository=repository,
        include_demo=settings.kb.include_demo,
        dev_mode=settings.kb.dev_mode,
        rebuild_enabled=not service_mode,
    )


def build_assistant_service(
    settings: Settings,
    *,
    clock: Clock,
    audit=None,
):
    """装配 AI 运维助手（F-KB-02、ADR-0021、C-AI-12）。

    ``enabled=false``、缺少密钥或客户端构造失败时 ``llm=None``，
    服务以本地模板模式运行，不产生网络调用。
    """
    from nom.adapters.llm_deepseek import DeepSeekLlmClient
    from nom.application.assistant_service import AssistantService
    from nom.ports.llm import LlmError

    cfg = settings.llm
    llm = None
    if cfg.enabled:
        api_key = os.environ.get(cfg.api_key_env) or cfg.api_key
        if not api_key:
            _LOGGER.warning(
                "LLM 已启用但未配置密钥（环境变量 %s 或 local.yaml），降级为模板",
                cfg.api_key_env,
            )
        else:
            try:
                llm = DeepSeekLlmClient(
                    endpoint=cfg.endpoint,
                    model=cfg.model,
                    api_key=api_key,
                    timeout_ms=cfg.timeout_ms,
                    max_tokens=cfg.max_tokens,
                    temperature=cfg.temperature,
                )
            except LlmError:
                _LOGGER.warning("LLM 客户端构造失败，降级为模板", exc_info=True)
    return AssistantService(config=cfg, clock=clock, llm=llm, audit=audit)
