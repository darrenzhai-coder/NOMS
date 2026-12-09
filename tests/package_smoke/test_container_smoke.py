"""容器产物冒烟（AC-01、C-TEST-06）。

仅在 Docker 可用时运行；镜像标签见 ``conftest.py``。

测试项：
1. 启动容器并等待 /api/health 就绪
2. 10 个页面返回 200
3. /static/** 资源返回 200
4. 核心 API 返回 200
5. --check 只读自检返回 0（容器内执行）
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# 容器镜像标签
IMAGE_NAME = "nom:0.2.0"
CONTAINER_NAME = "nom-smoke-test"

# 11 个页面
PAGES = [
    "/login",
    "/dashboard",
    "/equipment",
    "/equipment/1",
    "/warnings",
    "/diagnosis/1",
    "/analysis",
    "/knowledge",
    "/reports",
    "/settings",
    "/self-check",
]

# 核心 API
CORE_APIS = [
    "/api/health",
    "/api/dashboard/overview",
    "/api/equipment",
    "/api/warnings",
]

# 测试账号
DEFAULT_USERNAME = "admin"
DEFAULT_PASSWORD = "Nom@2026admin"


def docker_available() -> bool:
    """检查 Docker 是否可用。"""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def image_exists() -> bool:
    """检查镜像是否存在。"""
    try:
        result = subprocess.run(
            ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}", IMAGE_NAME],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return IMAGE_NAME in result.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def start_container(port: int) -> str:
    """启动容器并返回容器 ID。"""
    result = subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            CONTAINER_NAME,
            "-p",
            f"127.0.0.1:{port}:8080",
            "--read-only",
            "--tmpfs",
            "/tmp:size=100M,mode=777",
            "--tmpfs",
            "/var/log:size=50M,mode=777",
            IMAGE_NAME,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"启动容器失败: {result.stderr}")
    return result.stdout.strip()


def stop_container() -> None:
    """停止并删除容器。"""
    subprocess.run(
        ["docker", "rm", "-f", CONTAINER_NAME],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def wait_for_health(base_url: str, timeout: float = 60.0) -> bool:
    """等待服务就绪。"""
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{base_url}/api/health", timeout=3)
            if resp.status_code == 200:
                return True
        except httpx.RequestError:
            pass
        time.sleep(1)
    return False


def login(client: httpx.Client, username: str, password: str) -> bool:
    """登录并保留会话 Cookie。"""
    try:
        resp = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        if resp.status_code != 200:
            return False
        body = resp.json()
        return body.get("code") == 200
    except httpx.RequestError:
        return False


def test_container_smoke(free_port: int) -> None:
    """对容器产物执行完整冒烟并断言返回 0。"""
    # 前置检查
    if not docker_available():
        pytest.skip("Docker 不可用，跳过容器冒烟测试")
    if not image_exists():
        pytest.skip(f"镜像 {IMAGE_NAME} 不存在，请先构建镜像")

    base_url = f"http://127.0.0.1:{free_port}"

    # 启动容器
    container_id = start_container(free_port)
    print(f"  容器已启动: {container_id[:12]}")

    try:
        # 等待服务就绪
        assert wait_for_health(base_url, timeout=60.0), "服务未在 60s 内就绪"
        print("  PASS: /api/health 就绪")

        # 测试页面和 API
        with httpx.Client(
            base_url=base_url,
            follow_redirects=True,
            timeout=10,
        ) as client:
            # 登录
            assert login(client, DEFAULT_USERNAME, DEFAULT_PASSWORD), "登录失败"
            print("  PASS: 登录成功")

            # 测试 10 个页面
            print("\n[1/4] 10 个页面 200...")
            for path in PAGES:
                resp = client.get(path)
                assert resp.status_code == 200, f"{path} -> {resp.status_code}"
            print("  PASS: 10 个页面全部 200")

            # 测试核心 API
            print("\n[2/4] 核心 API 200...")
            for path in CORE_APIS:
                resp = client.get(path)
                assert resp.status_code == 200, f"{path} -> {resp.status_code}"
            print("  PASS: 核心 API 全部 200")

            # 测试静态资源
            print("\n[3/4] 静态资源 200...")
            static_paths = [
                "/static/css/tokens.css",
                "/static/css/base.css",
                "/static/css/layout.css",
                "/static/css/components.css",
                "/static/css/pages.css",
                "/static/js/app.js",
                "/static/js/request.js",
                "/static/js/components.js",
                "/static/js/runtime.js",
                "/static/js/auth.js",
                "/static/js/csrf.js",
                "/static/js/vendor/chart.js",
            ]
            for path in static_paths:
                resp = client.get(path)
                assert resp.status_code == 200, f"{path} -> {resp.status_code}"
            print("  PASS: 静态资源全部 200")

        # 测试 --check（容器内执行）
        print("\n[4/4] --check 只读自检...")
        result = subprocess.run(
            [
                "docker",
                "exec",
                CONTAINER_NAME,
                "python",
                "-m",
                "nom",
                "--check",
                "--data-dir",
                "/data",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, f"--check 失败: {result.stderr}"
        print("  PASS: --check 返回 0")

    finally:
        # 清理容器
        stop_container()
        print("\n  容器已停止")
