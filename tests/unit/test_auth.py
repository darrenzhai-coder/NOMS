"""认证子系统单元测试（F-SEC-01/10/11/12，C-SEC-10/11/12）。

覆盖口令哈希、会话签名、锁定、首启改密、登录/登出/改密/会话端点与 CSRF。
使用 ``TestClient`` 直接驱动 ASGI，不占用回环端口，沙箱无网络亦可运行。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nom.adapters.auth_repository import AuthRepository
from nom.adapters.clock_system import SystemClock
from nom.adapters.idgen_uuid import UuidIdGen
from nom.adapters.platform_fake import FakePlatform
from nom.adapters.rng_system import SystemRng
from nom.api.app import create_app
from nom.application.config import AppConfig, AuthConfig, DataConfig, PlatformConfig, Settings
from nom.bootstrap import initialize_users
from nom.db.schema import upgrade_to_head
from nom.domain.auth import (
    PBKDF2_ITERATIONS,
    PasswordPolicyError,
    SessionClaims,
    derive_session_secret,
    hash_password,
    is_locked,
    parse_session_cookie,
    sign_session_cookie,
    validate_password_strength,
    verify_password,
)

pytestmark = pytest.mark.unit

_PRESET_USER = "admin"
_PRESET_PASSWORD = "Nom@2026admin"


def _make_app(
    tmp_path: Path,
    *,
    csrf_enabled: bool = False,
    bootstrap_admin: str = "disabled",
    probe_token: str | None = None,
) -> tuple[TestClient, Settings, AuthRepository]:
    """构造已迁移、已首启用户的测试应用与仓储。"""
    db_path = tmp_path / "nom.db"
    upgrade_to_head(db_path)
    settings = Settings(
        app=AppConfig(probe_token=probe_token),
        data=DataConfig(db_path=db_path),
        platform=PlatformConfig(data_dir=tmp_path, forbid_network_fs=False),
        auth=AuthConfig(csrf_enabled=csrf_enabled, bootstrap_admin=bootstrap_admin),
    )
    repo = AuthRepository(db_path)
    initialize_users(
        settings,
        repository=repo,
        rng=SystemRng(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
    )
    app = create_app(
        settings=settings,
        platform=FakePlatform(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
        rng=SystemRng(),
        auth_repository=repo,
    )
    return TestClient(app), settings, repo


# ---------------------------------------------------------------------------
# 领域层：口令哈希、强度、锁定、会话签名
# ---------------------------------------------------------------------------


def test_password_hash_and_verify() -> None:
    """PBKDF2 哈希可验证，且不存明文。"""
    salt = b"\x01" * 32
    digest = hash_password("Secret123", salt)
    assert verify_password("Secret123", digest, salt)
    assert not verify_password("WrongPass", digest, salt)
    assert "Secret123" not in digest
    assert PBKDF2_ITERATIONS == 100_000


def test_password_strength_rules() -> None:
    """口令强度：≥8 字符且含大小写 + 数字。"""
    validate_password_strength("Abcdef12")  # 合法
    with pytest.raises(PasswordPolicyError):
        validate_password_strength("short")
    with pytest.raises(PasswordPolicyError):
        validate_password_strength("alllowercase")
    with pytest.raises(PasswordPolicyError):
        validate_password_strength("ALLUPPERCASE")
    with pytest.raises(PasswordPolicyError):
        validate_password_strength("NoDigitsHere")


def test_is_locked_window() -> None:
    """锁定窗口判断。"""
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert not is_locked(None, now)
    assert not is_locked(now - timedelta(minutes=1), now)
    assert is_locked(now + timedelta(minutes=5), now)


def test_session_cookie_sign_parse_and_tamper() -> None:
    """会话签名 Cookie 可解析，过期/篡改/错密钥返回 None。"""
    secret = derive_session_secret("test-seed")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    claims = SessionClaims(user_id="abc", expires_at=int(now.timestamp()) + 3600)
    cookie = sign_session_cookie(claims, secret)

    parsed = parse_session_cookie(cookie, secret, now)
    assert parsed is not None and parsed.user_id == "abc"

    expired = sign_session_cookie(
        SessionClaims(user_id="abc", expires_at=int(now.timestamp()) - 10), secret
    )
    assert parse_session_cookie(expired, secret, now) is None
    assert parse_session_cookie(cookie + "x", secret, now) is None
    assert parse_session_cookie(cookie, derive_session_secret("other"), now) is None
    assert parse_session_cookie("malformed", secret, now) is None


# ---------------------------------------------------------------------------
# 首启用户初始化
# ---------------------------------------------------------------------------


def test_preset_admin_created(tmp_path: Path) -> None:
    """首启创建预置 admin，口令可验证、无需改密。"""
    _, _, repo = _make_app(tmp_path)
    row = repo.get_user_by_username(_PRESET_USER)
    assert row is not None
    assert row.role == "admin"
    assert row.is_first_login is False
    assert verify_password(_PRESET_PASSWORD, row.password_hash, row.salt_bytes)


def test_initialize_users_idempotent(tmp_path: Path) -> None:
    """已有用户时再次初始化不重复创建。"""
    _, settings, repo = _make_app(tmp_path)
    initialize_users(
        settings,
        repository=repo,
        rng=SystemRng(),
        idgen=UuidIdGen(),
        clock=SystemClock(),
    )
    assert repo.count_users() == 1


def test_bootstrap_token_written_when_random(tmp_path: Path) -> None:
    """bootstrap_admin=random 时写入 bootstrap-token 文件。"""
    _, settings, _ = _make_app(tmp_path, bootstrap_admin="random")
    token_file = settings.data.db_path.parent / "bootstrap-token"
    assert token_file.is_file()
    assert token_file.read_text(encoding="utf-8")  # 非空


# ---------------------------------------------------------------------------
# 登录端点
# ---------------------------------------------------------------------------


def test_login_success(tmp_path: Path) -> None:
    """预置用户登录成功，返回用户信息并下发会话 Cookie。"""
    client, settings, _ = _make_app(tmp_path)
    with client:
        resp = client.post(
            "/api/auth/login", json={"username": _PRESET_USER, "password": _PRESET_PASSWORD}
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 200
    assert body["data"]["user"]["username"] == _PRESET_USER
    assert body["data"]["user"]["mustChangePassword"] is False
    assert settings.auth.cookie_name in resp.cookies


def test_login_wrong_password(tmp_path: Path) -> None:
    """口令错误返回 401，消息不泄露用户存在性。"""
    client, _, _ = _make_app(tmp_path)
    with client:
        resp = client.post("/api/auth/login", json={"username": _PRESET_USER, "password": "wrong"})
    assert resp.status_code == 401
    assert resp.json()["message"] == "用户名或密码错误"


def test_login_unknown_user(tmp_path: Path) -> None:
    """未知用户返回相同 401 消息，避免枚举。"""
    client, _, _ = _make_app(tmp_path)
    with client:
        resp = client.post("/api/auth/login", json={"username": "nobody", "password": "x"})
    assert resp.status_code == 401
    assert resp.json()["message"] == "用户名或密码错误"


def test_account_lockout_after_max_attempts(tmp_path: Path) -> None:
    """连续失败达上限后账户锁定，正确口令也返回 403。"""
    client, settings, _ = _make_app(tmp_path)
    with client:
        for _ in range(settings.auth.max_failed_attempts):
            resp = client.post(
                "/api/auth/login", json={"username": _PRESET_USER, "password": "bad"}
            )
            assert resp.status_code == 401
        locked = client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
    assert locked.status_code == 403
    assert "锁定" in locked.json()["message"]


def test_first_login_flow(tmp_path: Path) -> None:
    """首登用户未带 new_password 提示改密；带 new_password 完成改密并登录。"""
    client, _, repo = _make_app(tmp_path)
    salt = b"\x02" * 32
    repo.create_user(
        id="first-user",
        username="first",
        password_hash=hash_password("OldPass12", salt),
        salt=salt.hex(),
        role="admin",
        is_first_login=True,
        now=SystemClock().now_utc(),
    )
    with client:
        prompt = client.post("/api/auth/login", json={"username": "first", "password": "OldPass12"})
        assert prompt.status_code == 200
        assert prompt.json()["data"]["user"]["mustChangePassword"] is True

        changed = client.post(
            "/api/auth/login",
            json={"username": "first", "password": "OldPass12", "new_password": "NewPass34"},
        )
        assert changed.status_code == 200
        assert changed.json()["data"]["user"]["mustChangePassword"] is False

    # 新口令可直接登录
    with TestClient(client.app) as fresh:
        again = fresh.post("/api/auth/login", json={"username": "first", "password": "NewPass34"})
    assert again.status_code == 200


def test_first_login_rejects_weak_new_password(tmp_path: Path) -> None:
    """首启改密时新口令不达标返回 400。"""
    client, _, repo = _make_app(tmp_path)
    salt = b"\x03" * 32
    repo.create_user(
        id="weak-user",
        username="weak",
        password_hash=hash_password("OldPass12", salt),
        salt=salt.hex(),
        role="admin",
        is_first_login=True,
        now=SystemClock().now_utc(),
    )
    with client:
        resp = client.post(
            "/api/auth/login",
            json={"username": "weak", "password": "OldPass12", "new_password": "short"},
        )
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# 会话、登出、改密端点
# ---------------------------------------------------------------------------


def test_session_check_without_and_with_login(tmp_path: Path) -> None:
    """未登录返回 401；登录后返回用户信息。"""
    client, _, _ = _make_app(tmp_path)
    with client:
        assert client.get("/api/auth/session").status_code == 401
        client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        ok = client.get("/api/auth/session")
    assert ok.status_code == 200
    assert ok.json()["data"]["user"]["username"] == _PRESET_USER


def test_logout_clears_session(tmp_path: Path) -> None:
    """登出后会话失效。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=False)
    with client:
        client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/session").status_code == 401


def test_change_password_endpoint(tmp_path: Path) -> None:
    """改密后新口令可登录、旧口令不可。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=False)
    with client:
        client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        resp = client.put(
            "/api/auth/password",
            json={"old_password": _PRESET_PASSWORD, "new_password": "NewPass34"},
        )
        assert resp.status_code == 200

    with TestClient(client.app) as fresh:
        new_ok = fresh.post(
            "/api/auth/login", json={"username": _PRESET_USER, "password": "NewPass34"}
        )
        old_bad = fresh.post(
            "/api/auth/login", json={"username": _PRESET_USER, "password": _PRESET_PASSWORD}
        )
    assert new_ok.status_code == 200
    assert old_bad.status_code == 401


def test_change_password_wrong_old(tmp_path: Path) -> None:
    """原口令错误返回 401。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=False)
    with client:
        client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        resp = client.put(
            "/api/auth/password",
            json={"old_password": "wrong", "new_password": "NewPass34"},
        )
    assert resp.status_code == 401


def test_change_password_requires_session(tmp_path: Path) -> None:
    """未登录改密返回 401。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=False)
    with client:
        resp = client.put(
            "/api/auth/password",
            json={"old_password": _PRESET_PASSWORD, "new_password": "NewPass34"},
        )
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------


def test_csrf_blocks_change_password_without_header(tmp_path: Path) -> None:
    """开启 CSRF 时改密缺头返回 403，带头返回 200。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=True)
    with client:
        login = client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        csrf = login.cookies.get("csrf_token")
        assert csrf is not None

        blocked = client.put(
            "/api/auth/password",
            json={"old_password": _PRESET_PASSWORD, "new_password": "NewPass34"},
        )
        assert blocked.status_code == 403

        ok = client.put(
            "/api/auth/password",
            json={"old_password": _PRESET_PASSWORD, "new_password": "NewPass34"},
            headers={"X-CSRF-Token": csrf},
        )
        assert ok.status_code == 200


def test_csrf_blocks_logout_without_header(tmp_path: Path) -> None:
    """开启 CSRF 时登出缺头返回 403，带头返回 200。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=True)
    with client:
        login = client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        csrf = login.cookies.get("csrf_token")
        assert client.post("/api/auth/logout").status_code == 403
        assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200


def test_csrf_mismatch_rejected(tmp_path: Path) -> None:
    """CSRF 头与 Cookie 不匹配返回 403。"""
    client, _, _ = _make_app(tmp_path, csrf_enabled=True)
    with client:
        client.post(
            "/api/auth/login",
            json={"username": _PRESET_USER, "password": _PRESET_PASSWORD},
        )
        resp = client.put(
            "/api/auth/password",
            json={"old_password": _PRESET_PASSWORD, "new_password": "NewPass34"},
            headers={"X-CSRF-Token": "wrong-token"},
        )
    assert resp.status_code == 403
