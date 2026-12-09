"""角色、权限矩阵与路由级授权策略（F-SYS-07、ADR-0014）。

纯函数，不做 I/O，不依赖 Web 框架。权限矩阵固化在代码中，
修改必须经 ADR-0014 评审（C-GEN-02）。

默认拒绝（fail-closed）：未显式映射的写路由返回 ``Permission.DENIED``，
任何角色都不拥有该权限，因此始终 403。
"""

from __future__ import annotations

import re
from enum import StrEnum

__all__ = [
    "Permission",
    "Role",
    "ROLE_PERMISSIONS",
    "has_permission",
    "parse_role",
    "required_permission",
]


class Role(StrEnum):
    """系统角色。未知值不自动升级为低权角色，而是 ``UNKNOWN``。"""

    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    UNKNOWN = "unknown"


class Permission(StrEnum):
    """权限项。``DENIED`` 不授予任何角色，用于未映射的写路由。"""

    AUTHENTICATED = "authenticated"
    PAGE_VIEW = "page_view"
    DATA_READ = "data_read"
    SELF_CHECK_READ = "self_check_read"
    EXPORT = "export"
    WARNING_WRITE = "warning_write"
    OPERATIONS_WRITE = "operations_write"
    CONFIG_WRITE = "config_write"
    USER_MANAGE = "user_manage"
    BACKUP_RESTORE = "backup_restore"
    AUDIT_READ = "audit_read"
    DENIED = "denied"


_ALL_PERMISSIONS = frozenset(
    {
        Permission.AUTHENTICATED,
        Permission.PAGE_VIEW,
        Permission.DATA_READ,
        Permission.SELF_CHECK_READ,
        Permission.EXPORT,
        Permission.WARNING_WRITE,
        Permission.OPERATIONS_WRITE,
        Permission.CONFIG_WRITE,
        Permission.USER_MANAGE,
        Permission.BACKUP_RESTORE,
        Permission.AUDIT_READ,
    }
)

#: 角色权限矩阵（ADR-0014）。Q-10 采用最小权限默认：operator 可只读自检。
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: _ALL_PERMISSIONS,
    Role.OPERATOR: frozenset(
        {
            Permission.AUTHENTICATED,
            Permission.PAGE_VIEW,
            Permission.DATA_READ,
            Permission.SELF_CHECK_READ,
            Permission.EXPORT,
            Permission.WARNING_WRITE,
            Permission.OPERATIONS_WRITE,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.AUTHENTICATED,
            Permission.PAGE_VIEW,
            Permission.DATA_READ,
            # G16：viewer 可导出只读报告（最小权限，不含任何写权）。
            Permission.EXPORT,
        }
    ),
    Role.UNKNOWN: frozenset({Permission.AUTHENTICATED}),
}

# 页面路由：前缀匹配，顺序即优先级（具体项在前）。
_PAGE_RULES: tuple[tuple[str, Permission], ...] = (
    ("/self-check", Permission.SELF_CHECK_READ),
    ("/settings", Permission.PAGE_VIEW),
    ("/dashboard", Permission.PAGE_VIEW),
    ("/equipment", Permission.PAGE_VIEW),
    ("/warnings", Permission.PAGE_VIEW),
    ("/diagnosis", Permission.PAGE_VIEW),
    ("/analysis", Permission.PAGE_VIEW),
    ("/knowledge", Permission.PAGE_VIEW),
    ("/reports", Permission.PAGE_VIEW),
    ("/wallboard", Permission.PAGE_VIEW),
)

#: 无需登录即可访问（ADR-0002：健康探针；登录页是建立会话入口）。
_EXEMPT_EXACT = frozenset({"/login", "/api/health", "/api/auth/login"})
#: 静态资源与监控探针豁免。
_EXEMPT_PREFIXES = ("/static/",)
_EXEMPT_EXACT_MONITORING = frozenset({"/metrics"})

#: 会话自服务接口：只要求已认证，不要求具体角色。
_SELF_SERVICE = frozenset({"/api/auth/session", "/api/auth/logout", "/api/auth/password"})

#: 只读计算类 POST（因需请求体而使用 POST，语义为查询/校验）。
_READ_ONLY_POST = frozenset(
    {
        "/api/causal/infer",
        "/api/diagnostic/localize",
        "/api/capacity/validate",
        "/api/quality/check",
        "/api/external/test-connection",
        "/api/external/query",
        "/api/kb/search",
        "/api/chat",
        "/api/assistant/chat",
    }
)

#: 诊断运行属写操作：无独立 DIAGNOSIS 权限项，按 WARNING_WRITE 同等映射。
_DIAGNOSIS_WRITE = frozenset({"/api/diagnosis/run"})

#: 导出类 POST（生成证据包/报告文件）。
_EXPORT_POST = frozenset({"/api/rtm/evidence-package", "/api/rtm/evidence-package/all"})

#: 仅管理员可执行的写操作。
_ADMIN_WRITE = frozenset(
    {
        "/api/rules/reload",
        "/api/perf/freeze",
        "/api/backup",
        "/api/restore",
    }
)

#: 用户管理（所有方法）：仅管理员，F-SYS-08。
_USER_MANAGE_PREFIX = "/api/users"
#: 审计查询与导出（所有方法）：仅管理员，F-SYS-09/G06。
_AUDIT_PREFIX = "/api/audit"
#: 平台配置读写：仅管理员，F-SYS-01/G17。
_SETTINGS_PATH = "/api/settings"

_WARNING_WRITE_PATTERN = re.compile(
    r"^/api/warnings/[^/]+/(ack|silence|resolve|reactivate|feedback|handle)$"
)

#: 仅管理员可读的管理接口（§6.3 表内管理项）。
_ADMIN_READ = frozenset({"/api/system/platform", "/api/data-sources"})

#: 文档接口不属于运维业务，仅管理员可访问。
_DOCS_PATHS = frozenset({"/docs", "/redoc", "/openapi.json"})


def parse_role(value: str | None) -> Role:
    """把数据库中的角色文本归一化；未知值映射为 ``UNKNOWN``。"""
    if value is None:
        return Role.UNKNOWN
    normalized = value.strip().lower()
    for role in (Role.ADMIN, Role.OPERATOR, Role.VIEWER):
        if normalized == role.value:
            return role
    return Role.UNKNOWN


def has_permission(role: Role | str | None, permission: Permission) -> bool:
    """判断角色是否拥有权限；未知角色只拥有 ``AUTHENTICATED``。"""
    resolved = role if isinstance(role, Role) else parse_role(role)
    return permission in ROLE_PERMISSIONS.get(resolved, frozenset())


def _page_permission(path: str) -> Permission | None:
    """返回页面所需权限；未登记的路径返回 ``None``（交给路由 404）。"""
    if path == "/":
        return Permission.PAGE_VIEW
    for prefix, permission in _PAGE_RULES:
        if path == prefix or path.startswith(f"{prefix}/"):
            return permission
    return None


def _api_permission(method: str, path: str) -> Permission | None:
    """返回 API 所需权限；``None`` 表示豁免。"""
    if path in _SELF_SERVICE or path.startswith("/api/auth/"):
        return Permission.AUTHENTICATED
    # 用户管理、审计查询/导出、平台配置均为管理员专属，读写一致。
    if path == _USER_MANAGE_PREFIX or path.startswith(f"{_USER_MANAGE_PREFIX}/"):
        return Permission.USER_MANAGE
    if path == _AUDIT_PREFIX or path.startswith(f"{_AUDIT_PREFIX}/"):
        return Permission.AUDIT_READ
    if path == _SETTINGS_PATH:
        return Permission.CONFIG_WRITE
    if path in _ADMIN_READ:
        return Permission.CONFIG_WRITE
    if method in {"GET", "HEAD"}:
        if path == "/api/self-check" or path.startswith("/api/links/"):
            return Permission.SELF_CHECK_READ
        return Permission.DATA_READ
    if _WARNING_WRITE_PATTERN.match(path):
        return Permission.WARNING_WRITE
    if path == "/api/operations":
        return Permission.OPERATIONS_WRITE
    if path in _ADMIN_WRITE:
        return Permission.CONFIG_WRITE
    if path in _DIAGNOSIS_WRITE:
        return Permission.WARNING_WRITE
    if path in _READ_ONLY_POST:
        return Permission.DATA_READ
    if path in _EXPORT_POST:
        return Permission.EXPORT
    # G16 报告导出：/api/reports/export 与 /api/reports/{id}/export。
    if path == "/api/reports/export" or (
        path.startswith("/api/reports/") and path.endswith("/export")
    ):
        return Permission.EXPORT
    # 默认拒绝：新增写路由必须显式映射后才能被任何角色调用。
    return Permission.DENIED


def required_permission(method: str, path: str) -> Permission | None:
    """返回请求所需权限；``None`` 表示无需校验（豁免或非受保护页面）。

    参数:
        method: HTTP 方法（大写）。
        path: 仅路径部分，不含查询串。

    返回:
        所需 ``Permission``；无需校验时为 ``None``。
    """
    if path in _EXEMPT_EXACT or path in _EXEMPT_EXACT_MONITORING:
        return None
    if any(path.startswith(prefix) for prefix in _EXEMPT_PREFIXES):
        return None
    if path in _DOCS_PATHS:
        return Permission.CONFIG_WRITE
    if path.startswith("/api/"):
        return _api_permission(method.upper(), path)
    return _page_permission(path)
