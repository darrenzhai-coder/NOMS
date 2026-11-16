"""用户管理接口的请求与响应模型（G04、F-SYS-08）。

字段名沿用前端契约的驼峰风格，与 ``UserPayload`` 保持一致。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "CreateUserRequest",
    "CreatedUserData",
    "ResetPasswordData",
    "UpdateUserRequest",
    "UserAdminPayload",
    "UserListData",
]


class CreateUserRequest(BaseModel):
    """创建用户请求；``password`` 为空时由系统生成一次性临时口令。"""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    role: str = Field(min_length=1, max_length=16)
    password: str | None = Field(default=None, max_length=128)


class UpdateUserRequest(BaseModel):
    """更新角色和/或禁用状态；未提供的字段保持不变。"""

    model_config = ConfigDict(extra="forbid")

    role: str | None = Field(default=None, max_length=16)
    disabled: bool | None = None


class UserAdminPayload(BaseModel):
    """用户管理视图（不含凭证字段）。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    username: str
    role: str
    disabled: bool
    mustChangePassword: bool  # noqa: N815 - 前端契约要求驼峰字段名
    createdBy: str = ""  # noqa: N815 - 前端契约要求驼峰字段名


class UserListData(BaseModel):
    """用户列表数据。"""

    model_config = ConfigDict(extra="forbid")

    items: list[UserAdminPayload] = Field(default_factory=list)
    total: int = 0


class CreatedUserData(BaseModel):
    """创建用户结果；``temporaryPassword`` 仅在系统生成时返回一次。"""

    model_config = ConfigDict(extra="forbid")

    user: UserAdminPayload
    temporaryPassword: str | None = None  # noqa: N815


class ResetPasswordData(BaseModel):
    """管理员重置口令结果。"""

    model_config = ConfigDict(extra="forbid")

    temporaryPassword: str  # noqa: N815
