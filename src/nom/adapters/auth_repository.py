"""SQLite 用户仓储（实现 ``UserRepository``，只被 ``bootstrap`` 装配，C-ARCH-02）。

所有查询用参数化语句防注入；口令哈希与盐值以十六进制文本存储，
禁止明文口令落库（C-SEC-10）。

生命周期字段（``disabled`` / ``session_version`` / ``deleted_at``）由迁移
``0010_user_lifecycle`` 增加；会话版本在改密、改角色、禁用/启用、软删时递增，
使既存会话在下一次请求即失效（F-SYS-08、AC-SYS-06）。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from nom.db.engine import connect, connect_readonly
from nom.ports.auth_repository import UserAlreadyExistsError, UserRow

__all__ = ["AuthRepository"]

# 列顺序固定，避免凭列序泄露用户存在性。
_SELECT_COLUMNS = (
    "id, username, password_hash, password_salt, role, is_first_login, "
    "failed_attempts, locked_until, disabled, session_version, deleted_at, created_by"
)


def _parse_datetime(value: str | None) -> datetime | None:
    """把 ISO8601 文本还原为带时区的 datetime；``None`` 原样返回。"""
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _to_row(values: tuple[object, ...]) -> UserRow:
    """把行元组封装为 ``UserRow``。"""
    return UserRow(
        id=str(values[0]),
        username=str(values[1]),
        password_hash=str(values[2]),
        password_salt=str(values[3]),
        role=str(values[4]),
        is_first_login=bool(values[5]),
        failed_attempts=int(values[6]),
        locked_until=_parse_datetime(values[7]) if values[7] is not None else None,
        disabled=bool(values[8]),
        session_version=int(values[9]),
        deleted_at=_parse_datetime(values[10]) if values[10] is not None else None,
        created_by=str(values[11] or ""),
    )


class AuthRepository:
    """用户表读写（SQLite 实现）。"""

    __slots__ = ("_db_path", "_readonly")

    def __init__(self, db_path: Path, *, readonly: bool = False) -> None:
        self._db_path = db_path
        # 只读服务（D-03）必须以 mode=ro 打开，禁止持有可能写入的连接。
        self._readonly = readonly

    def _connect(self) -> sqlite3.Connection:
        if self._readonly:
            return connect_readonly(self._db_path)
        return connect(self._db_path)

    # -- 查询 ----------------------------------------------------------
    def count_users(self) -> int:
        """返回用户总数（首启判断用）。"""
        connection = self._connect()
        try:
            row = connection.execute("SELECT COUNT(*) FROM users").fetchone()
        finally:
            connection.close()
        return int(row[0]) if row else 0

    def get_user_by_username(self, username: str) -> UserRow | None:
        """按用户名查询（排除软删用户；参数化防注入）。"""
        sql = f"SELECT {_SELECT_COLUMNS} FROM users WHERE username = ? AND deleted_at IS NULL"
        connection = self._connect()
        try:
            row = connection.execute(sql, (username,)).fetchone()
        finally:
            connection.close()
        return _to_row(tuple(row)) if row else None

    def get_user_by_id(self, user_id: str) -> UserRow | None:
        """按 id 查询（包含软删用户，供会话失效判定）。"""
        sql = f"SELECT {_SELECT_COLUMNS} FROM users WHERE id = ?"
        connection = self._connect()
        try:
            row = connection.execute(sql, (user_id,)).fetchone()
        finally:
            connection.close()
        return _to_row(tuple(row)) if row else None

    def list_users(self, *, include_deleted: bool = False) -> Sequence[UserRow]:
        """按用户名升序返回用户列表。"""
        where = "" if include_deleted else " WHERE deleted_at IS NULL"
        connection = self._connect()
        try:
            rows = connection.execute(
                f"SELECT {_SELECT_COLUMNS} FROM users{where} ORDER BY username ASC"
            ).fetchall()
        finally:
            connection.close()
        return tuple(_to_row(tuple(row)) for row in rows)

    def count_active_admins(self, *, exclude_id: str | None = None) -> int:
        """统计未禁用、未删除的管理员数量。"""
        sql = (
            "SELECT COUNT(*) FROM users "
            "WHERE role = 'admin' AND disabled = 0 AND deleted_at IS NULL"
        )
        params: tuple[object, ...] = ()
        if exclude_id is not None:
            sql += " AND id <> ?"
            params = (exclude_id,)
        connection = self._connect()
        try:
            row = connection.execute(sql, params).fetchone()
        finally:
            connection.close()
        return int(row[0]) if row else 0

    # -- 写入 ----------------------------------------------------------
    def create_user(
        self,
        *,
        id: str,
        username: str,
        password_hash: str,
        salt: str,
        role: str,
        is_first_login: bool,
        now: datetime,
        created_by: str = "",
    ) -> None:
        """创建用户；用户名冲突时抛 ``UserAlreadyExistsError``。"""
        now_iso = now.isoformat()
        connection = self._connect()
        try:
            try:
                connection.execute(
                    "INSERT INTO users (id, username, password_hash, password_salt, "
                    "role, is_first_login, failed_attempts, locked_until, disabled, "
                    "session_version, deleted_at, created_by, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 0, NULL, 0, 0, NULL, ?, ?, ?)",
                    (
                        id,
                        username,
                        password_hash,
                        salt,
                        role,
                        1 if is_first_login else 0,
                        created_by,
                        now_iso,
                        now_iso,
                    ),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                raise UserAlreadyExistsError(username) from exc
        finally:
            connection.close()

    def update_password(
        self,
        user_id: str,
        password_hash: str,
        salt: str,
        *,
        is_first_login: bool = False,
        now: datetime,
    ) -> None:
        """更新口令哈希与盐值，并递增会话版本使旧会话失效。"""
        now_iso = now.isoformat()
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET password_hash = ?, password_salt = ?, "
                "is_first_login = ?, session_version = session_version + 1, "
                "updated_at = ? WHERE id = ?",
                (
                    password_hash,
                    salt,
                    1 if is_first_login else 0,
                    now_iso,
                    user_id,
                ),
            )
            connection.commit()
        finally:
            connection.close()

    def update_role(self, user_id: str, role: str, now: datetime) -> None:
        """更新角色并递增会话版本（权限变化立即生效）。"""
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET role = ?, session_version = session_version + 1, "
                "updated_at = ? WHERE id = ?",
                (role, now.isoformat(), user_id),
            )
            connection.commit()
        finally:
            connection.close()

    def set_disabled(self, user_id: str, disabled: bool, now: datetime) -> None:
        """禁用/启用账号并递增会话版本。"""
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET disabled = ?, session_version = session_version + 1, "
                "updated_at = ? WHERE id = ?",
                (1 if disabled else 0, now.isoformat(), user_id),
            )
            connection.commit()
        finally:
            connection.close()

    def soft_delete(self, user_id: str, now: datetime) -> None:
        """软删除账号：置禁用与删除时间，并递增会话版本。"""
        now_iso = now.isoformat()
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET disabled = 1, deleted_at = ?, "
                "session_version = session_version + 1, updated_at = ? WHERE id = ?",
                (now_iso, now_iso, user_id),
            )
            connection.commit()
        finally:
            connection.close()

    def bump_session_version(self, user_id: str, now: datetime) -> int:
        """递增会话版本并返回新版本号。"""
        connection = self._connect()
        try:
            row = connection.execute(
                "UPDATE users SET session_version = session_version + 1, updated_at = ? "
                "WHERE id = ? RETURNING session_version",
                (now.isoformat(), user_id),
            ).fetchone()
            connection.commit()
        finally:
            connection.close()
        return int(row[0]) if row else 0

    def increment_failed_attempts(self, user_id: str, now: datetime) -> int:
        """递增失败次数并返回当前失败次数。"""
        now_iso = now.isoformat()
        connection = self._connect()
        try:
            # RETURNING 需要 SQLite 3.35+（Python 3.11 自带版本满足）。
            row = connection.execute(
                "UPDATE users SET failed_attempts = failed_attempts + 1, updated_at = ? "
                "WHERE id = ? RETURNING failed_attempts",
                (now_iso, user_id),
            ).fetchone()
            connection.commit()
        finally:
            connection.close()
        return int(row[0]) if row else 0

    def reset_failed_attempts(self, user_id: str, now: datetime) -> None:
        """清零失败次数与锁定截止。"""
        now_iso = now.isoformat()
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = NULL, "
                "updated_at = ? WHERE id = ?",
                (now_iso, user_id),
            )
            connection.commit()
        finally:
            connection.close()

    def set_lockout(self, user_id: str, locked_until: datetime, now: datetime) -> None:
        """设置锁定截止时间。"""
        connection = self._connect()
        try:
            connection.execute(
                "UPDATE users SET locked_until = ?, updated_at = ? WHERE id = ?",
                (locked_until.isoformat(), now.isoformat(), user_id),
            )
            connection.commit()
        finally:
            connection.close()
