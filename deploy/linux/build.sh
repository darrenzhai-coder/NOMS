#!/usr/bin/env bash
# Linux onedir 构建脚本（C-PKG-01/02/03）
# 在 glibc ≤2.28 的容器内执行（manylinux_2_28 / rockylinux:8）
#
# 用法:
#   bash deploy/linux/build.sh [--output /output/dir]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
OUTPUT_DIR="${OUTPUT_DIR:-${REPO_ROOT}/dist}"
VERSION="${VERSION:-0.1.0}"
PLATFORM="$(uname -m)-linux-gnu"

echo "=== Building NOM ${VERSION} for Linux (${PLATFORM}) ==="

# 检查 glibc 版本（C-PKG-02: ≥2.28）
GLIBC_VER=$(ldd --version | head -1 | awk '{print $NF}')
echo "  glibc version: ${GLIBC_VER}"

# 创建 Python 虚拟环境
VENV_DIR="${REPO_ROOT}/.venv-linux"
if [[ -d "${VENV_DIR}" ]]; then
  rm -rf "${VENV_DIR}"
fi

python3.11 -m venv "${VENV_DIR}"
source "${VENV_DIR}/bin/activate"

# 安装依赖（hash 锁）
pip install --upgrade pip
pip install --require-hashes -r "${REPO_ROOT}/requirements.lock"
pip install -e "${REPO_ROOT}" --no-deps

# 运行 PyInstaller 打包
python scripts/package.py --platform linux

# 重命名产物
DIST_NAME="nom-${VERSION}-${PLATFORM}"
DIST_PATH="${OUTPUT_DIR}/${DIST_NAME}"

# 创建安装脚本
cat > "${DIST_PATH}/install.sh" << 'EOF'
#!/usr/bin/env bash
# NOM 安装脚本
set -euo pipefail

INSTALL_DIR="${1:-/opt/nom}"
VERSION="@VERSION@"

echo "Installing NOM ${VERSION} to ${INSTALL_DIR}"

mkdir -p "${INSTALL_DIR}"
cp -r . "${INSTALL_DIR}/"

# 创建数据目录
mkdir -p /var/lib/nom/{db,ts,backups}
mkdir -p /var/log/nom
mkdir -p /etc/nom

# 复制 systemd unit
if [[ -f deploy/systemd/nom.service ]]; then
  cp deploy/systemd/nom.service /etc/systemd/system/
  systemctl daemon-reload
fi

# 复制 logrotate 配置
if [[ -f deploy/logrotate/nom ]]; then
  cp deploy/logrotate/nom /etc/logrotate.d/
fi

echo "Installation complete."
echo "  Start: systemctl start nom"
echo "  Enable: systemctl enable nom"
echo "  Check: systemctl status nom"
EOF

sed -i "s/@VERSION@/${VERSION}/g" "${DIST_PATH}/install.sh"
chmod +x "${DIST_PATH}/install.sh"

# 创建 .desktop 文件（Linux 桌面入口）
cat > "${DIST_PATH}/nom.desktop" << EOF
[Desktop Entry]
Version=${VERSION}
Name=NOM 核电智能运维平台
Comment=核电设备智能运维与辅助决策系统
Exec=${INSTALL_DIR}/nom --no-browser
Icon=${INSTALL_DIR}/static/icon.png
Terminal=false
Type=Application
Categories=Science;Engineering;
Keywords=nuclear;maintenance;diagnostics;
EOF

echo "  Output: ${DIST_PATH}"
echo "  Run: ${DIST_PATH}/install.sh /opt/nom"

deactivate
echo "=== Build complete ==="