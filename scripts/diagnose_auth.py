"""诊断认证状态：检查数据库表、预置用户、口令验证。

用法：
    .venv/Scripts/python.exe scripts/diagnose_auth.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DB_PATH = ROOT / "nom-review-data" / "db" / "nom.db"


def main() -> int:
    print("=" * 60)
    print("认证状态诊断")
    print("=" * 60)

    # 1. 数据库文件
    print(f"\n[1] 数据库文件: {DB_PATH}")
    if not DB_PATH.exists():
        print("  ✗ 数据库文件不存在！服务可能从未成功启动过。")
        return 1
    print("  ✓ 存在")

    # 2. 表列表
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    tables = [
        r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    ]
    print(f"\n[2] 数据库表: {tables}")

    if "users" not in tables:
        print("  ✗ users 表不存在！迁移 0002_users 未执行。")
        print("  → 需要重启服务让 Alembic 执行迁移。")
        conn.close()
        return 1
    print("  ✓ users 表存在")

    # 3. users 表结构
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    print(f"\n[3] users 表字段: {cols}")

    # 4. 用户列表
    rows = conn.execute(
        "SELECT id, username, role, is_first_login, failed_attempts FROM users"
    ).fetchall()
    print(f"\n[4] 用户列表 ({len(rows)} 个):")
    for row in rows:
        print(
            f"    username={row['username']}, role={row['role']}, "
            f"is_first_login={row['is_first_login']}, failed_attempts={row['failed_attempts']}"
        )

    if not rows:
        print("  ✗ 无用户！initialize_users 可能未执行或失败。")
        conn.close()
        return 1

    # 5. 检查 admin 用户
    admin = conn.execute("SELECT * FROM users WHERE username = ?", ("admin",)).fetchone()
    print("\n[5] admin 用户:")
    if admin is None:
        print("  ✗ admin 用户不存在！")
        conn.close()
        return 1
    print(f"  ✓ 存在: id={admin['id']}, role={admin['role']}")

    # 6. 口令验证
    from nom.domain.auth import verify_password

    stored_hash = admin["password_hash"]
    stored_salt_hex = admin["password_salt"]
    salt_bytes = bytes.fromhex(stored_salt_hex)

    print("\n[6] 口令验证:")
    print(f"    stored_hash (前16字符): {stored_hash[:16]}...")
    print(f"    salt (hex, 前16字符): {stored_salt_hex[:16]}...")

    ok = verify_password("Nom@2026admin", stored_hash, salt_bytes)
    if ok:
        print("    ✓ 口令 'Nom@2026admin' 验证通过")
    else:
        print("    ✗ 口令 'Nom@2026admin' 验证失败！")
        # 尝试其他可能的口令
        for alt in ["admin", "admin123", "nom@2026", "Nom@2026admin"]:
            if verify_password(alt, stored_hash, salt_bytes):
                print(f"    ! 实际口令可能是: {alt}")
                break

    conn.close()

    # 7. 检查 alembic 版本
    conn2 = sqlite3.connect(str(DB_PATH))
    try:
        ver = conn2.execute("SELECT version_num FROM alembic_version").fetchone()
        print(f"\n[7] Alembic 版本: {ver[0] if ver else '无'}")
        if ver and ver[0] == "0002_users":
            print("  ✓ 迁移已到 0002_users")
        elif ver:
            print(f"  ⚠ 迁移版本为 {ver[0]}，可能需要升级到 0002_users")
    except Exception as e:
        print(f"  ✗ 查询 alembic_version 失败: {e}")
    conn2.close()

    print("\n" + "=" * 60)
    if ok:
        print("结论: 数据库认证状态正常。")
        print("→ 如果登录仍不跳转，请检查:")
        print("  1. 服务是否已重启（旧进程可能无 auth 路由）")
        print("  2. 浏览器 F12 → Network → 查看 /api/auth/login 响应码")
        print("  3. 清除 __pycache__ 后重启: find src -name __pycache__ -exec rm -rf {} +")
        return 0
    print("结论: 口令验证失败，需要重新初始化用户。")
    print("→ 删除 nom-review-data/db/nom.db 后重启服务会重新迁移+创建用户。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
