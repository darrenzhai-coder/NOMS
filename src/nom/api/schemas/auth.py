"""认证接口的请求与响应模型（C-API-01：禁止裸 dict 跨层传递）。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "LoginRequest",
    "ChangePasswordRequest",
    "UserPayload",
    "LoginData",
]


class LoginRequest(BaseModel):
    """登录请求。"""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64, description="用户名")
    password: str = Field(min_length=1, max_length=128, description="口令")
    new_password: str | None = Field(
        default=None,
        max_length=128,
        description="首启改密时的新口令",
    )


class ChangePasswordRequest(BaseModel):
    """修改口令请求。"""

    model_config = ConfigDict(extra="forbid")

    old_password: str = Field(min_length=1, max_length=128, description="原口令")
    new_password: str = Field(min_length=1, max_length=128, description="新口令")


class UserPayload(BaseModel):
    """用户公开信息（前端契约，字段名驼峰）。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    username: str
    role: str
    mustChangePassword: bool  # noqa: N815 - 前端契约要求驼峰字段名


class LoginData(BaseModel):
    """登录成功返回的业务数据。"""

    model_config = ConfigDict(extra="forbid")

    user: UserPayload
