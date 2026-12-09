"""运维知识库演示数据与模板化问答（主文档 §6.3 契约接口）。

约束：
- 本模块只做检索与模板拼装，**不接入 LLM**，不参与故障判定与健康评分；
- 无命中时明确返回 ``no_evidence``，不编造依据；
- 文案为通用运维参考，涉及安全/保护/联锁时必须由运行人员按正式规程确认。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "ChatAnswer",
    "KbEntry",
    "all_entries",
    "answer_question",
    "search_entries",
]

_MAX_PAGE_SIZE = 200
_SNIPPET_RADIUS = 40


@dataclass(frozen=True, slots=True)
class KbEntry:
    """知识库条目。"""

    id: str
    title: str
    category: str
    content: str
    updated_at: str
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ChatAnswer:
    """模板化问答结果（``status`` ∈ template / no_evidence）。"""

    answer: str
    references: tuple[str, ...]
    status: str


_ENTRIES: tuple[KbEntry, ...] = (
    KbEntry(
        id="KB-001",
        title="反应堆冷却剂泵振动异常处置指引",
        category="设备诊断",
        content=(
            "驱动轴振动持续上升时，应先核对测点质量位与基线漂移，再结合轴承温度、"
            "密封泄漏量与转速趋势综合判断。建议加密监测频次并安排振动频谱分析；"
            "涉及保护动作或降功率操作时，必须由值长按正式运行规程决策。"
        ),
        updated_at="2026-10-28T09:00:00+00:00",
        keywords=("振动", "冷却剂泵", "轴承"),
    ),
    KbEntry(
        id="KB-002",
        title="蒸汽发生器传热管结垢与泄漏识别",
        category="设备诊断",
        content=(
            "管束压差上升、传热效率下降与二次侧水质异常可能指向结垢或微小泄漏。"
            "建议在停堆换料期间执行涡流检测（ECT），重点检查 U 弯区域管壁减薄。"
            "运行期间以监测为主，不得据此直接变更运行参数。"
        ),
        updated_at="2026-10-26T11:30:00+00:00",
        keywords=("蒸汽发生器", "传热管", "结垢", "泄漏", "压差"),
    ),
    KbEntry(
        id="KB-003",
        title="预警分级与响应时限",
        category="预警管理",
        content=(
            "预警按严重性分为 critical / major / minor / info 四级。"
            "critical 与 major 应立即通知值班人员并按规程核实；minor 与 info "
            "纳入日常跟踪。静默操作需记录原因与时限，不得用于掩盖未处理的设备异常。"
        ),
        updated_at="2026-10-30T08:15:00+00:00",
        keywords=("预警", "分级", "响应", "静默", "严重性"),
    ),
    KbEntry(
        id="KB-004",
        title="数据质量位与传感器漂移判别",
        category="数据治理",
        content=(
            "质量位取值为 good / suspect / bad / missing / unknown，质量位不参与特征计算。"
            "出现 flatline 或 jump_rate 超限时应先排查传感器与采集链路，"
            "在质量恢复前不得把该测点用于健康评分结论。"
        ),
        updated_at="2026-11-01T10:05:00+00:00",
        keywords=("质量位", "传感器", "漂移", "flatline", "数据"),
    ),
    KbEntry(
        id="KB-005",
        title="工单与检修记录追溯要求",
        category="运维管理",
        content=(
            "工单应关联设备编码、预警编号与处置结论，并保留操作人、时间与依据。"
            "涉及受控文件或安全级设备的变更，须走人工复核与审批流程；"
            "平台记录只作辅助，不替代正式质保记录。"
        ),
        updated_at="2026-11-02T14:40:00+00:00",
        keywords=("工单", "检修", "追溯", "审批", "记录"),
    ),
)


def _matched(entry: KbEntry, keyword: str) -> bool:
    """标题、分类、正文或关键词命中任一即视为匹配。"""
    needle = keyword.casefold()
    if needle in entry.title.casefold() or needle in entry.category.casefold():
        return True
    if needle in entry.content.casefold():
        return True
    return any(needle in word.casefold() for word in entry.keywords)


def _snippet(entry: KbEntry, keyword: str) -> str:
    """截取命中位置附近的片段，未命中时取正文开头。"""
    position = entry.content.casefold().find(keyword.casefold())
    if position < 0:
        return entry.content[: _SNIPPET_RADIUS * 2]
    start = max(0, position - _SNIPPET_RADIUS)
    end = min(len(entry.content), position + len(keyword) + _SNIPPET_RADIUS)
    return entry.content[start:end]


def search_entries(
    keyword: str,
    *,
    category: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[tuple[tuple[KbEntry, str], ...], int]:
    """检索条目，返回 ``((条目, 片段), ...)`` 与命中总数。"""
    normalized_page_size = min(max(1, page_size), _MAX_PAGE_SIZE)
    matched = [
        entry
        for entry in _ENTRIES
        if (category is None or entry.category == category) and _matched(entry, keyword)
    ]
    total = len(matched)
    start = max(0, (max(1, page) - 1) * normalized_page_size)
    page_items = matched[start : start + normalized_page_size]
    return tuple((entry, _snippet(entry, keyword)) for entry in page_items), total


def all_entries(category: str | None = None) -> tuple[KbEntry, ...]:
    """返回全部（或指定分类）条目。"""
    if category is None:
        return _ENTRIES
    return tuple(entry for entry in _ENTRIES if entry.category == category)


def _question_hits(question: str) -> list[KbEntry]:
    """按条目关键词判断问题是否命中（整句不会出现在正文中）。"""
    normalized = question.casefold()
    return [
        entry for entry in _ENTRIES if any(word.casefold() in normalized for word in entry.keywords)
    ]


def answer_question(question: str) -> ChatAnswer:
    """模板化回答：命中即引用条目，无命中返回 ``no_evidence``。

    不使用 LLM，不输出故障判定结论；建议部分以正式规程与人工确认为准。
    """
    hits = _question_hits(question)
    if not hits:
        return ChatAnswer(
            answer=(
                "未检索到可引用的知识库依据。请补充设备编号或现象关键词，"
                "并查阅正式运行规程；本回答不构成故障判定。"
            ),
            references=(),
            status="no_evidence",
        )
    primary = hits[0]
    references = tuple(entry.title for entry in hits)
    answer = (
        f"依据知识库《{primary.title}》：{primary.content}"
        " 以上为模板化检索结果，仅作辅助参考，不构成故障判定；"
        "涉及保护、联锁或运行操作时，请由值长/运行人员按正式规程确认。"
    )
    return ChatAnswer(answer=answer, references=references, status="template")
