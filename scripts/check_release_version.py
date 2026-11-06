#!/usr/bin/env python
"""发布版本一致性校验（C-DOC-03）。

Windows 与 Linux 两个发布作业都要执行同一项检查，因此用 Python 实现，
避免依赖某个平台特有的 shell 语法。

用法::

    python scripts/check_release_version.py --tag v0.1.0
    python scripts/check_release_version.py            # 回退读取 GITHUB_REF

退出码：0 一致；1 不一致；2 无法读取 tag 或已安装包版本。
"""

from __future__ import annotations

import argparse
import os
import sys
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version

__all__ = ["check_version", "main", "normalize_tag"]

TAG_PREFIX = "refs/tags/"


def normalize_tag(tag: str) -> str:
    """去掉 ``refs/tags/`` 与 ``v`` 前缀，返回纯版本号。"""
    value = tag.strip()
    if value.startswith(TAG_PREFIX):
        value = value[len(TAG_PREFIX) :]
    if value.startswith("v"):
        value = value[1:]
    return value


def check_version(tag: str, distribution: str = "nom") -> tuple[bool, str]:
    """比较 tag 与已安装包版本，返回 ``(是否一致, 说明)``。"""
    tag_version = normalize_tag(tag)
    if not tag_version:
        return False, "tag 为空，无法校验版本一致性"
    pkg_version = package_version(distribution)
    if tag_version != pkg_version:
        return False, f"版本不一致: tag={tag_version} package={pkg_version}"
    return True, f"版本一致: {tag_version}"


def main(argv: list[str] | None = None) -> int:
    """执行校验并返回退出码。"""
    parser = argparse.ArgumentParser(description="发布版本一致性校验")
    parser.add_argument(
        "--tag",
        default=os.environ.get("GITHUB_REF", ""),
        help="git tag 或 ref（默认取 GITHUB_REF）",
    )
    parser.add_argument("--distribution", default="nom", help="已安装的分发包名")
    args = parser.parse_args(argv)

    try:
        ok, message = check_version(args.tag, args.distribution)
    except PackageNotFoundError:
        print(f"::error::未安装分发包 {args.distribution}，无法校验版本", file=sys.stderr)
        return 2

    if not ok:
        print(f"::error::{message}", file=sys.stderr)
        return 1

    print(message)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
