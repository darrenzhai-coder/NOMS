#!/usr/bin/env bash
# NOM 安装脚本
# 由 deploy/linux/build.sh 在打包后复制到产物根目录，并替换 @VERSION@ / @INSTALL_DIR@
set -euo pipefail

INSTALL_DIR="${1:-@INSTALL_DIR@}"
VERSION="@VERSION@"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing NOM ${VERSION} to ${INSTALL_DIR}"

if [[ "${SCRIPT_DIR}" != "${INSTALL_DIR}" ]]; then
  mkdir -p "${INSTALL_DIR}"
  cp -a "${SCRIPT_DIR}/." "${INSTALL_DIR}/"
fi

# 数据目录与配置目录（C-ARCH-14）
mkdir -p /var/lib/nom/db /var/lib/nom/ts /var/lib/nom/backups
mkdir -p /var/log/nom
mkdir -p /etc/nom

# systemd unit（需要 nom 系统用户，C-ARCH-14）
UNIT_DIR="${INSTALL_DIR}/deploy/systemd"
if [[ -f "${UNIT_DIR}/nom.service" ]]; then
  if ! id nom >/dev/null 2>&1; then
    echo "错误：systemd unit 需要 nom 系统用户，但当前不存在。" >&2
    echo "请先执行：sudo useradd -r -s /usr/sbin/nologin -d /var/lib/nom nom" >&2
    exit 1
  fi
  cp "${UNIT_DIR}/nom.service" /etc/systemd/system/
  if command -v systemctl >/dev/null 2>&1; then
    systemctl daemon-reload
  fi
fi

# logrotate 配置
if [[ -f "${INSTALL_DIR}/deploy/logrotate/nom" ]]; then
  cp "${INSTALL_DIR}/deploy/logrotate/nom" /etc/logrotate.d/
fi

# 桌面入口（C-FE-09）
if [[ -f "${INSTALL_DIR}/nom.desktop" ]]; then
  install -m 644 "${INSTALL_DIR}/nom.desktop" /usr/share/applications/nom.desktop
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q
  fi
fi

echo "Installation complete."
echo "  Start: systemctl start nom"
echo "  Enable: systemctl enable nom"
echo "  Check: systemctl status nom"