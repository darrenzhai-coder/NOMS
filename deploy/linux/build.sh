#!/usr/bin/env bash
# Linux onedir 构建脚本（C-PKG-01/02/03）
# 在 glibc ≤2.28 的容器内执行（manylinux_2_28 / rockylinux:8）
#
# 用法:
#   bash deploy/linux/build.sh
#
# 可选环境变量:
#   PYTHON_BIN         Python 3.11 解释器（默认 python3.11；manylinux 镜像内
#                      需显式指向 /opt/python/cp311-cp311/bin/python3.11）
#   BUILDER_IMAGE      构建镜像名（默认 rockylinux:8）
#   BUILDER_DIGEST     构建镜像 digest，必填（C-DEP-09）
#   OUTPUT_DIR         产物输出目录（默认 <repo>/dist）
#
# 产物:
#   dist/nom-{version}-x86_64-linux-gnu/
#   dist/nom-{version}-x86_64-linux-gnu.tar.gz

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
OUTPUT_DIR="${OUTPUT_DIR:-${REPO_ROOT}/dist}"
PLATFORM="$(uname -m)-linux-gnu"
# C-ARCH-18: 不使用 root 运行，默认安装到用户目录
# C-DATA-15: 数据按 XDG 规范
INSTALL_DIR_DEFAULT="${INSTALL_DIR_DEFAULT:-${HOME}/.local/share/NOM}"

cd "${REPO_ROOT}"

echo "=== Building NOM for Linux (${PLATFORM}) ==="

# 打印构建环境 glibc；package.py 会做 ≤2.28 的强制校验
GLIBC_VER="$(ldd --version | head -1 | awk '{print $NF}')"
echo "  glibc version: ${GLIBC_VER}"

# 构建镜像信息（C-DEP-09 / A-02）：必须提供真实 digest，否则 BUILD-INFO 无法生成
BUILDER_IMAGE="${BUILDER_IMAGE:-rockylinux:8}"
BUILDER_DIGEST="${BUILDER_DIGEST:-}"
export BUILDER_IMAGE BUILDER_DIGEST
if [[ -z "${BUILDER_DIGEST}" ]]; then
  echo "错误：必须设置 BUILDER_DIGEST（C-DEP-09）" >&2
  echo "  示例：BUILDER_DIGEST=\$(docker inspect --format='{{index .RepoDigests 0}}' rockylinux:8) bash deploy/linux/build.sh" >&2
  exit 1
fi

# 干净虚拟环境，保证一条命令可复现
PYTHON_BIN="${PYTHON_BIN:-python3.11}"
if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "错误：找不到 Python 解释器 ${PYTHON_BIN}（需 3.11.x，可用 PYTHON_BIN 指定）" >&2
  exit 1
fi
echo "  python: $("${PYTHON_BIN}" -V 2>&1)"

VENV_DIR="${REPO_ROOT}/.venv-linux"
rm -rf "${VENV_DIR}"
"${PYTHON_BIN}" -m venv "${VENV_DIR}"
# shellcheck disable=SC1091
source "${VENV_DIR}/bin/activate"
trap 'deactivate 2>/dev/null || true' EXIT

pip install --upgrade pip
pip install --require-hashes -r "${REPO_ROOT}/requirements.lock"
pip install --require-hashes -r "${REPO_ROOT}/requirements-build.txt"
pip install -e "${REPO_ROOT}" --no-deps

python scripts/package.py --platform linux

# 定位产物目录（版本号以 package.py 的实际元数据为准，不在此处硬编码）
shopt -s nullglob
candidates=("${OUTPUT_DIR}"/nom-*-"${PLATFORM}")
if (( ${#candidates[@]} == 0 )); then
  echo "错误：未找到产物目录 ${OUTPUT_DIR}/nom-*-${PLATFORM}" >&2
  exit 1
fi
DIST_PATH="${candidates[0]}"
DIST_BASENAME="$(basename "${DIST_PATH}")"
VERSION="${DIST_BASENAME#nom-}"
VERSION="${VERSION%-${PLATFORM}}"

# 安装脚本与部署产物必须在归档前放入产物目录
cp -a "${REPO_ROOT}/deploy" "${DIST_PATH}/deploy"
cp "${SCRIPT_DIR}/install.sh" "${DIST_PATH}/install.sh"
cp "${SCRIPT_DIR}/nom.desktop" "${DIST_PATH}/nom.desktop"

# 图标文件（C-FE-09）
# 为桌面入口提供 48x48 PNG 图标
if command -v convert >/dev/null 2>&1; then
  # 使用 ImageMagick 从 SVG 生成 PNG
  convert -background none -resize 48x48 "${REPO_ROOT}/static/icon.svg" "${DIST_PATH}/nom.png" 2>/dev/null || true
elif command -v rsvg-convert >/dev/null 2>&1; then
  rsvg-convert -w 48 -h 48 -o "${DIST_PATH}/nom.png" "${REPO_ROOT}/static/icon.svg" 2>/dev/null || true
fi
# 如果没有转换工具，复制 SVG 作为备用
if [[ ! -f "${DIST_PATH}/nom.png" ]]; then
  cp "${REPO_ROOT}/static/icon.svg" "${DIST_PATH}/nom.svg"
fi

sed -i "s|@VERSION@|${VERSION}|g; s|@INSTALL_DIR@|\${HOME}/.local/share/NOM|g" \
  "${DIST_PATH}/install.sh"
sed -i "s|@VERSION@|${VERSION}|g" \
  "${DIST_PATH}/nom.desktop"
chmod +x "${DIST_PATH}/install.sh"

# 重新生成归档，确保包含 install.sh 与 deploy/（覆盖 package.py 的初次归档）
TAR_PATH="${OUTPUT_DIR}/nom-${VERSION}-${PLATFORM}.tar.gz"
tar -czf "${TAR_PATH}" -C "${OUTPUT_DIR}" "${DIST_BASENAME}"

echo "  Output: ${DIST_PATH}"
echo "  Archive: ${TAR_PATH}"
echo "  Install: ${DIST_PATH}/install.sh \${HOME}/.local/share/NOM"
echo "=== Build complete ==="