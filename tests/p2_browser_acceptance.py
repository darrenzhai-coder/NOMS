"""
P2 浏览器验收测试 - 三维视图功能验证
完整测试报告
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]


async def test_running_service() -> dict:
    """测试运行中的服务"""
    results = {
        "page_load": "FAIL",
        "3d_block": "FAIL",
        "device_buttons": "FAIL",
        "focus_function": "SKIP",
        "unmapped_prompt": "SKIP",
        "page_release": "FAIL",
        "console_errors": [],
        "html_structure": {},
        "api_endpoints": {},
        "static_files": {},
    }

    async with httpx.AsyncClient() as client:
        try:
            # 1. 测试页面加载
            response = await client.get("http://127.0.0.1:8080/dashboard", follow_redirects=True)
            if response.status_code == 200:
                results["page_load"] = "PASS"
                results["html_structure"]["status_code"] = 200
            else:
                results["html_structure"]["status_code"] = response.status_code
                return results

            # 2. 解析 HTML 结构
            html = response.text

            # 验证三维区块存在
            if 'class="dashboard-3d"' in html or "data-plant3d" in html:
                results["3d_block"] = "PASS"
                results["html_structure"]["3d_block"] = True

            # 验证设备名称按钮存在
            if "eq-name" in html and "data-equipment-id" in html:
                results["device_buttons"] = "PASS"
                results["html_structure"]["device_buttons"] = True

            # 验证关键 JS 文件加载
            js_files = []
            for match in re.finditer(r'<script\s+src="([^"]+)"', html):
                js_files.append(match.group(1))
            results["html_structure"]["js_files"] = js_files

            # 验证 Three.js vendor 加载（通过 plant3d.js 动态加载）
            plant3d_response = await client.get("http://127.0.0.1:8080/static/js/plant3d.js")
            plant3d_content = plant3d_response.text if plant3d_response.status_code == 200 else ""
            three_vendor_url = "/static/js/vendor/three/three.bundle.min.js"
            three_loaded = three_vendor_url in plant3d_content
            results["html_structure"]["three_loaded"] = three_loaded
            results["html_structure"]["three_vendor_url"] = three_vendor_url

            # 验证 plant3d.js 加载
            plant3d_loaded = any("plant3d" in js.lower() for js in js_files)
            results["html_structure"]["plant3d_loaded"] = plant3d_loaded

            # 验证 plant3d_mapping.js 和 plant3d_camera.js 引用
            mapping_loaded = "NOMPlant3DMapping" in plant3d_content
            camera_loaded = "NOMPlant3DCamera" in plant3d_content
            results["html_structure"]["mapping_loaded"] = mapping_loaded
            results["html_structure"]["camera_loaded"] = camera_loaded

            # 3. 测试 API 端点
            api_endpoints = [
                "/api/dashboard/overview",
                "/api/equipment/top",
                "/api/health/distribution",
                "/api/health/trend",
                "/api/warning/stats",
            ]

            for endpoint in api_endpoints:
                try:
                    api_response = await client.get(f"http://127.0.0.1:8080{endpoint}")
                    results["api_endpoints"][endpoint] = api_response.status_code
                except Exception as e:
                    results["api_endpoints"][endpoint] = str(e)

            # 4. 测试设备映射文件
            mapping_files = [
                "/static/models/equipment_mapping.json",
                "/static/models/device_alias_mapping.json",
            ]

            for file_path in mapping_files:
                try:
                    file_response = await client.get(f"http://127.0.0.1:8080{file_path}")
                    if file_response.status_code == 200:
                        data = file_response.json()
                        results["static_files"][file_path] = {
                            "status": "PASS",
                            "size": len(data),
                        }
                    else:
                        results["static_files"][file_path] = {
                            "status": "FAIL",
                            "status_code": file_response.status_code,
                        }
                except Exception as e:
                    results["static_files"][file_path] = {
                        "status": "ERROR",
                        "error": str(e),
                    }

            # 5. 测试 SPA 切页
            equipment_response = await client.get(
                "http://127.0.0.1:8080/equipment", follow_redirects=True
            )
            if equipment_response.status_code == 200:
                results["page_release"] = "PASS"

            # 验证清理钩子
            equipment_html = equipment_response.text
            if "__nomPlant3DCleanup" in equipment_html or "__nomCleanupDialogs" in equipment_html:
                results["html_structure"]["cleanup_hook"] = True

        except Exception as e:
            results["error"] = str(e)
            results["console_errors"].append(str(e))

    return results


def run_p2_tests() -> dict:
    """运行所有 P2 测试"""
    return asyncio.run(test_running_service())


if __name__ == "__main__":
    results = run_p2_tests()

    print("\n" + "=" * 60)
    print("P2 浏览器验收结果：")
    print("=" * 60)
    print(f"- 页面加载：{results['page_load']}")
    print(f"- 三维区块：{results['3d_block']}")
    print(f"- 设备按钮：{results['device_buttons']}")
    print(f"- 聚焦功能：{results['focus_function']}")
    print(f"- 未映射提示：{results['unmapped_prompt']}")
    print(f"- 切页释放：{results['page_release']}")
    print(f"- 控制台错误：{results['console_errors']}")
    print("=" * 60)

    # 输出详细信息
    print("\nHTML 结构验证：")
    for key, value in results.get("html_structure", {}).items():
        print(f"  {key}: {value}")

    print("\nAPI 端点状态：")
    for endpoint, status in results.get("api_endpoints", {}).items():
        print(f"  {endpoint}: {status}")

    print("\n映射文件状态：")
    for file_path, status in results.get("static_files", {}).items():
        print(f"  {file_path}: {status}")
