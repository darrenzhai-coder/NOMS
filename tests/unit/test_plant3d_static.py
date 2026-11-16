"""厂区三维视图静态断言（F-DASH-06 / AC-DASH-06）。

只读文本/JSON/文件名校验，不启动服务、不访问数据库、不加载模型。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "static"
MODELS = STATIC / "models"
TEMPLATES = ROOT / "templates"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_json(path: Path) -> object:
    return json.loads(_read(path))


# ---------------------------------------------------------------------------
# 1. 文件存在性与命名
# ---------------------------------------------------------------------------


def test_vendor_bundle_exists() -> None:
    p = STATIC / "js" / "vendor" / "three" / "three.bundle.min.js"
    assert p.exists(), f"vendor bundle 缺失: {p}"
    assert p.stat().st_size > 500_000, "bundle 体积异常小"


def test_vendor_bundle_contains_required_symbols() -> None:
    content = _read(STATIC / "js" / "vendor" / "three" / "three.bundle.min.js")
    # 新版 bundle 以 IIFE + --global-name=NOM3D 导出，
    # 避免顶层 var THREE 在浏览器全局覆盖 window.THREE
    assert "var NOM3D=" in content[:200], "bundle 应以 NOM3D 全局导出"
    assert "GLTFLoader" in content, "bundle 缺少 GLTFLoader"
    assert "OrbitControls" in content, "bundle 缺少 OrbitControls"
    assert "REVISION" in content, "bundle 缺少 REVISION"


def test_vendor_bundle_no_esm_syntax() -> None:
    content = _read(STATIC / "js" / "vendor" / "three" / "three.bundle.min.js")
    # IIFE bundle 不应含顶层 import/export
    assert "import " not in content[:1000], "bundle 不应含 import"
    assert "export " not in content[:1000], "bundle 不应含 export"


def test_vendor_license_exists() -> None:
    p = STATIC / "js" / "vendor" / "three" / "LICENSE"
    assert p.exists(), "MIT 许可文件缺失"
    assert "MIT" in _read(p)[:200], "LICENSE 不含 MIT 标识"


def test_model_files_exist() -> None:
    for name in [
        "nuclear_plant.glb",
        "collision_proxies.glb",
        "equipment_mapping.json",
        "views.json",
    ]:
        p = MODELS / name
        assert p.exists(), f"模型资产缺失: {p}"


def test_model_filenames_ascii() -> None:
    for p in MODELS.iterdir():
        assert p.name.isascii(), f"文件名含非 ASCII: {p.name}"
        assert " " not in p.name, f"文件名含空格: {p.name}"


# ---------------------------------------------------------------------------
# 2. plant3d 模块无 ESM 语法
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "module",
    [
        "plant3d.js",
        "plant3d_mapping.js",
        "plant3d_camera.js",
    ],
)
def test_plant3d_modules_no_esm(module: str) -> None:
    content = _read(STATIC / "js" / module)
    # 顶层 import/export 在 SPA 切页后会按经典脚本执行，必须禁止
    lines = content.splitlines()
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if (
            (stripped.startswith("import ") or stripped.startswith("export "))
            and not stripped.startswith("//")
            and not stripped.startswith("*")
        ):
            raise AssertionError(f"{module}:{i} 含 ESM 语法: {stripped[:60]}")


# ---------------------------------------------------------------------------
# 3. 模板引用校验
# ---------------------------------------------------------------------------


def test_dashboard_uses_plant3d_script() -> None:
    content = _read(TEMPLATES / "dashboard.html")
    assert 'src="/static/js/plant3d.js' in content, "dashboard 未引用 plant3d.js"
    assert "{{ asset_version }}" in content, "plant3d.js 未带版本号"


def test_dashboard_has_plant3d_container() -> None:
    content = _read(TEMPLATES / "dashboard.html")
    assert "data-plant3d" in content, "缺少 data-plant3d 容器"
    assert 'class="plant3d-viewport"' in content, "缺少 viewport"
    assert 'role="status"' in content, "缺少状态区 role"


def test_dashboard_eq_name_is_button() -> None:
    content = _read(TEMPLATES / "dashboard.html")
    # 设备名称列应改为 button
    assert "<button" in content, "设备名称未改为 button"
    assert "data-equipment-id" in content, "缺少 data-equipment-id"


def test_dashboard_no_module_type() -> None:
    content = _read(TEMPLATES / "dashboard.html")
    assert 'type="module"' not in content, "模板不应含 type=module"


# ---------------------------------------------------------------------------
# 4. 设备映射 JSON 校验
# ---------------------------------------------------------------------------


def test_equipment_mapping_schema() -> None:
    data = _read_json(MODELS / "equipment_mapping.json")
    assert isinstance(data, dict), "mapping 应为对象"
    # v1.2 升级为 2.1（新增 device_alias_mapping 分离）
    assert data.get("schemaVersion") in ("2.0", "2.1"), (
        f"schemaVersion 错误: {data.get('schemaVersion')}"
    )
    equipment = data.get("equipment", [])
    assert isinstance(equipment, list), "equipment 应为数组"
    assert len(equipment) >= 180, f"设备数不足: {len(equipment)}"

    ids = set()
    for eq in equipment:
        eid = eq.get("equipmentId", "")
        assert eid, f"设备缺少 equipmentId: {eq}"
        assert eid not in ids, f"重复 equipmentId: {eid}"
        ids.add(eid)
        assert "modelObjectName" in eq, f"设备 {eid} 缺 modelObjectName"


def test_device_alias_mapping_schema() -> None:
    data = _read_json(MODELS / "device_alias_mapping.json")
    assert isinstance(data, dict), "alias mapping 应为对象"
    assert data.get("schemaVersion") == "1.0", f"schemaVersion 错误: {data.get('schemaVersion')}"
    homepage = data.get("homepageFocus", [])
    assert len(homepage) == 5, f"首页关注设备数错误: {len(homepage)}"

    expected_codes = {"RCP-001", "RCP-002", "PZR-001", "RHR-001", "SIP-001"}
    codes = {e["deviceCode"] for e in homepage}
    assert codes == expected_codes, f"首页设备码不匹配: {codes}"

    # 验证映射一致性
    for e in homepage:
        code = e["deviceCode"]
        eq_id = e["equipmentId"]
        obj_name = e["modelObjectName"]
        assert code and eq_id and obj_name, f"{code} 字段缺失"


def test_views_json_schema() -> None:
    data = _read_json(MODELS / "views.json")
    assert isinstance(data, dict), "views 应为对象"
    assert data.get("schemaVersion") == "2.0", f"schemaVersion 错误: {data.get('schemaVersion')}"
    views = data.get("views", [])
    assert isinstance(views, list), "views.views 应为数组"
    assert len(views) == 14, f"视图数错误: {len(views)}"
    for v in views:
        assert "name" in v, "视图缺 name"
        assert "positionGlb" in v, f"{v.get('name')} 缺 positionGlb"
        assert len(v["positionGlb"]) == 3, f"{v.get('name')} positionGlb 长度非 3"
        assert len(v["targetGlb"]) == 3, f"{v.get('name')} targetGlb 长度非 3"


# ---------------------------------------------------------------------------
# 5. 安全断言：无控制/下发类文案
# ---------------------------------------------------------------------------


def test_no_control_keywords_in_templates() -> None:
    forbidden = ["控制指令", "下发", "执行操作", "启动设备", "停机"]
    content = _read(TEMPLATES / "dashboard.html")
    for kw in forbidden:
        assert kw not in content, f"模板含禁止词: {kw}"


def test_no_status_color_in_3d_css() -> None:
    content = _read(STATIC / "css" / "pages.css")
    # 三维高亮应使用中性色，不得复用 fault/risk 色板
    assert (
        "--color-danger" not in content.split(".plant3d")[1:2][0]
        if len(content.split(".plant3d")) > 2
        else True
    )


# ---------------------------------------------------------------------------
# 6. app.js 清理钩子
# ---------------------------------------------------------------------------


def test_appjs_has_plant3d_cleanup() -> None:
    content = _read(STATIC / "js" / "app.js")
    assert "__nomPlant3DCleanup" in content, "app.js 缺 __nomPlant3DCleanup"
    assert "_cleanupPageState" in content, "app.js 缺 _cleanupPageState"


# ---------------------------------------------------------------------------
# 7. 设置页 display 分组
# ---------------------------------------------------------------------------


def test_settings_has_display_section() -> None:
    content = _read(TEMPLATES / "settings.html")
    assert 'id="display"' in content, "设置页缺 display 分组"
    assert "首页自动加载厂区三维模型" in content, "display 分组缺三维开关"


def test_settings_display_before_about() -> None:
    content = _read(TEMPLATES / "settings.html")
    display_idx = content.find('id="display"')
    about_idx = content.find('id="about"')
    assert display_idx > 0, "display 分组不存在"
    assert about_idx > 0, "about 分组不存在"
    assert display_idx < about_idx, "display 应在 about 之前"
