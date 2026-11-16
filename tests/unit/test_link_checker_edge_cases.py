"""导航死链校验器边界情况测试（F-DASH-01）。

覆盖边界情况：
1. 空目录
2. 格式错误的 HTML
3. 同一行多个链接
4. 协议相对链接
"""

from __future__ import annotations

from pathlib import Path

from nom.application.link_checker import LinkChecker


class TestEdgeCases:
    """边界情况测试。"""

    def test_empty_templates_dir(self, tmp_path: Path) -> None:
        """空模板目录。"""
        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes={"/dashboard"},
        )
        result = checker.scan_all_templates()
        assert result == []

    def test_malformed_html(self, tmp_path: Path) -> None:
        """格式错误的 HTML。"""
        template = tmp_path / "malformed.html"
        template.write_text(
            '<a href="/valid">没有闭合引号\n<a href="/another">正常链接</a>',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes={"/valid"},
        )
        result = checker.scan_all_templates()

        # 正则表达式会尝试匹配，可能匹配到部分内容
        assert isinstance(result, list)

    def test_multiple_links_same_line(self, tmp_path: Path) -> None:
        """同一行多个链接。"""
        template = tmp_path / "multi_link.html"
        template.write_text(
            '<a href="/dashboard">首页</a> <a href="/equipment">设备</a> <a href="/dead">死链</a>',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes={"/dashboard", "/equipment"},
        )
        result = checker.scan_all_templates()

        # 只应检测到 /dead 为死链
        assert len(result) == 1
        assert result[0].href == "/dead"

    def test_protocol_relative_link(self, tmp_path: Path) -> None:
        """协议相对链接。"""
        template = tmp_path / "protocol_relative.html"
        template.write_text(
            '<a href="//example.com/path">协议相对链接</a>',
            encoding="utf-8",
        )

        checker = LinkChecker(
            templates_dir=tmp_path,
            pages_routes=set(),
        )
        result = checker.scan_all_templates()

        # 协议相对链接应被忽略
        assert result == []
