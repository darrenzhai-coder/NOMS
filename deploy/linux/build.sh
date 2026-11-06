#!/usr/bin/env bash
# Linux onedir 构建脚本（C-PKG-01/02/03）
# 在 glibc ≤2.28 的容器内执行（manylinux_2_28 / rockylinux:8）
#
# 用法:
#   bash deploy/linux/build.sh
#
# 产物:
#   dist/nom-{version}-x86_64-linux-gnu/
#   dist/nom-{version}-x86_64-linux-gnu.tar.gz

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
OUTPUT_DIR="${OUTPUT_DIR:-${REPO_ROOT}/dist}"
PLATFORM="$(uname -m)-linux-gnu"
INSTALL_DIR_DEFAULT="${INSTALL_DIR_DEFAULT:-/opt/nom}"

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
VENV_DIR="${REPO_ROOT}/.venv-linux"
rm -rf "${VENV_DIR}"
python3.11 -m venv "${VENV_DIR}"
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

sed -i "s|@VERSION@|${VERSION}|g; s|@INSTALL_DIR@|${INSTALL_DIR_DEFAULT}|g" \
  "${DIST_PATH}/install.sh" "${DIST_PATH}/nom.desktop"
chmod +x "${DIST_PATH}/install.sh"

# 重新生成归档，确保包含 install.sh 与 deploy/（覆盖 package.py 的初次归档）
TAR_PATH="${OUTPUT_DIR}/nom-${VERSION}-${PLATFORM}.tar.gz"
tar -czf "${TAR_PATH}" -C "${OUTPUT_DIR}" "${DIST_BASENAME}"

echo "  Output: ${DIST_PATH}"
echo "  Archive: ${TAR_PATH}"
echo "  Install: ${DIST_PATH}/install.sh ${INSTALL_DIR_DEFAULT}"
echo "=== Build complete ==="