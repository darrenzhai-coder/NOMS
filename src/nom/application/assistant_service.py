"""AI 运维助手服务（F-KB-02、ADR-0021、C-AI-12）。

职责边界（不可协商）：
- 只做**表述与建议**：不参与故障判定、健康评分、RUL、预警分级；
- 无密钥 / 未启用 / 调用失败时必须返回本地模板结果（``status=degraded``）；
- 审计只记录摘要哈希与降级原因，不记录完整问答正文。

本模块不 import ``fusion`` / ``health_scorer`` / ``rul_predictor``，
以保证 LLM 输出无法进入判定链路（C-AI-12）。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from nom.application.assistant_context import OperationsContext, build_operations_context
from nom.application.audit_service import AuditService
from nom.application.config import LlmConfig
from nom.domain.audit import AuditAction, AuditResult
from nom.ports.clock import Clock
from nom.ports.llm import LlmError, LlmMessage, LlmPort

__all__ = ["AssistantReply", "AssistantService"]

_LOGGER = logging.getLogger("nom.application.assistant")

_SYSTEM_PROMPT = (
    "你是核电智能运维平台的辅助助手。规则：\n"
    "1. 只能依据输入的 JSON 运维上下文回答，禁止编造设备、数值、规程或结论；\n"
    "2. 数据源为 simulated 时必须明确说明这是仿真数据；\n"
    "3. 只输出分析与建议，不得输出生产控制指令、保护定值、联锁投退或运行操作步骤；\n"
    "4. 涉及安全级系统、保护、联锁、运行操作时，必须提示按正式规程由值长/运行人员确认；\n"
    "5. 结论不确定或数据不足时直接说明，不要猜测；\n"
    "6. 回答使用简体中文，按“现状—风险—建议—待确认”四段输出，控制在 400 字内。"
)


@dataclass(frozen=True, slots=True)
class AssistantReply:
    """一次问答结果。"""

    answer: str
    mode: str  # llm | template
    status: str  # ok | degraded | disabled
    model: str
    decision_scope: str
    requires_human_approval: bool
    latency_ms: float
    references: tuple[str, ...]
    context_digest: str
    data_source: str
    generated_at: str
    degrade_reason: str = ""


class AssistantService:
    """AI 助手应用服务。"""

    __slots__ = ("_audit", "_clock", "_config", "_llm")

    def __init__(
        self,
        *,
        config: LlmConfig,
        clock: Clock,
        llm: LlmPort | None = None,
        audit: AuditService | None = None,
    ) -> None:
        self._config = config
        self._clock = clock
        self._llm = llm
        self._audit = audit

    # ------------------------------------------------------------------
    # 状态与上下文
    # ------------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self._config.enabled and self._llm is not None

    @property
    def model(self) -> str:
        return self._config.model

    def context(self) -> OperationsContext:
        """采集当前只读上下文。"""
        return build_operations_context(clock=self._clock)

    def status(self) -> dict[str, object]:
        """返回侧边栏所需的运行状态。"""
        if not self._config.enabled:
            state = "disabled"
            reason = "LLM 未启用（离线模板模式）"
        elif self._llm is None:
            state = "degraded"
            reason = "未配置 API Key，已降级为模板"
        else:
            state = "ok"
            reason = ""
        return {
            "enabled": self._config.enabled,
            "available": self._llm is not None,
            "state": state,
            "reason": reason,
            "model": self._config.model,
            "endpoint": self._config.endpoint,
            "decisionScope": self._config.decision_mode,
            "dataSource": "simulated",
        }

    # ------------------------------------------------------------------
    # 问答
    # ------------------------------------------------------------------
    async def ask(
        self,
        question: str,
        *,
        actor: str = "anonymous",
        role: str = "viewer",
        request_id: str | None = None,
    ) -> AssistantReply:
        """回答问题；任何失败都降级为本地模板。"""
        ctx = self.context()
        payload = ctx.to_payload()
        digest = ctx.digest_text()

        if not self._config.enabled or self._llm is None:
            if self._config.enabled:
                status, reason = "degraded", "未配置 API Key，已降级为模板"
            else:
                status, reason = "disabled", "LLM 未启用（离线模板模式）"
            reply = self._template_reply(ctx, status=status, reason=reason)
            self._write_audit(actor, role, request_id, AuditAction.LLM_QUERY, status, ctx)
            return reply

        messages = (
            LlmMessage(role="system", content=_SYSTEM_PROMPT),
            LlmMessage(
                role="user",
                content=(
                    f"运维上下文（JSON，dataSource=simulated 表示仿真数据）：\n"
                    f"{json.dumps(payload, ensure_ascii=False)}\n\n"
                    f"运维问题：{question.strip()}"
                ),
            ),
        )
        try:
            assert self._llm is not None
            result = await self._llm.complete(
                messages,
                max_tokens=self._config.max_tokens,
                timeout_ms=self._config.timeout_ms,
            )
        except LlmError as exc:
            self._write_audit(
                actor, role, request_id, AuditAction.LLM_FALLBACK, f"fallback:{exc.kind}", ctx
            )
            _LOGGER.warning("LLM 调用失败，降级为模板：kind=%s", exc.kind)
            return self._template_reply(
                ctx,
                status="degraded",
                reason=f"LLM 不可用（{exc.kind}），已降级为模板",
            )

        self._write_audit(
            actor,
            role,
            request_id,
            AuditAction.LLM_QUERY,
            f"ok:{result.response_sha256[:12]}",
            ctx,
        )
        return AssistantReply(
            answer=result.text,
            mode="llm",
            status="ok",
            model=result.model,
            decision_scope=self._config.decision_mode,
            requires_human_approval=True,
            latency_ms=result.latency_ms,
            references=(
                f"context:{ctx.data_source}",
                f"prompt_sha256:{result.prompt_sha256[:12]}",
            ),
            context_digest=digest,
            data_source=ctx.data_source,
            generated_at=ctx.generated_at.isoformat(),
        )

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    def _template_reply(
        self,
        ctx: OperationsContext,
        *,
        status: str,
        reason: str,
    ) -> AssistantReply:
        """本地模板：基于上下文事实做确定性摘要，不编造。"""
        risk = sorted(ctx.devices, key=lambda d: d.health_score)[:3]
        risk_lines = "\n".join(
            f"- {d.code}（{d.equipment_type}）：健康分 {d.health_score}/{d.health_level}，"
            f"未关闭预警 {d.open_warnings} 条"
            for d in risk
        )
        warning_lines = "\n".join(
            f"- [{w.level}] {w.warning_id} {w.title}（{w.equipment_code}，{w.status}）"
            for w in ctx.warnings
            if w.status not in {"已解决", "已关闭"}
        )
        warning_block = f" 未关闭预警：\n{warning_lines}" if warning_lines else ""
        answer = (
            f"【现状】{ctx.digest_text()}\n"
            f"【风险】健康分最低设备：\n{risk_lines or '- 无设备数据'}\n"
            f"【建议】\n"
            f"1. 先核对健康分最低设备的测点趋势与预警状态；\n"
            f"2. 对未关闭预警按规程逐条确认，保留处置记录；\n"
            f"3. 涉及保护/联锁/运行操作时，由值长按正式规程确认。\n"
            f"【待确认】{reason}；当前数据源为 {ctx.data_source}，不能作为生产决策依据。"
            f"{warning_block}"
        )
        return AssistantReply(
            answer=answer,
            mode="template",
            status=status,
            model="template",
            decision_scope=self._config.decision_mode,
            requires_human_approval=True,
            latency_ms=0.0,
            references=(f"context:{ctx.data_source}", "template:rule_based"),
            context_digest=ctx.digest_text(),
            data_source=ctx.data_source,
            generated_at=ctx.generated_at.isoformat(),
            degrade_reason=reason,
        )

    def _write_audit(
        self,
        actor: str,
        role: str,
        request_id: str | None,
        action: AuditAction,
        result_detail: str,
        ctx: OperationsContext,
    ) -> None:
        """写审计；无审计服务时静默跳过（最小测试模式）。"""
        if self._audit is None:
            return
        try:
            self._audit.record(
                action=action,
                actor=actor,
                role=role,
                target_type="llm_assistant",
                target_id="assistant",
                result=AuditResult.SUCCESS,
                detail_json=json.dumps(
                    {
                        "model": self._config.model,
                        "decision_scope": self._config.decision_mode,
                        "data_source": ctx.data_source,
                        "result": result_detail,
                        "context_generated_at": ctx.generated_at.isoformat(),
                    },
                    ensure_ascii=False,
                ),
                request_id=request_id,
            )
        except Exception:  # pragma: no cover - 审计失败不阻塞问答
            _LOGGER.exception("助手审计写入失败")
