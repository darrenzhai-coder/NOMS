#!/usr/bin/env bash
# NOM 安装脚本（Linux 桌面模式）
# 由 deploy/linux/build.sh 在打包后复制到产物根目录，并替换 @VERSION@ / @INSTALL_DIR@
#
# 用法:
#   ./install.sh                          # 安装到默认目录 ~/.local/share/NOM
#   ./install.sh /custom/install/path     # 安装到自定义目录
#
# 约束:
#   - C-ARCH-18: 不使用 root 运行，安装与运行均无需特权
#   - C-DATA-15: 数据按 XDG 规范，写入用户主目录
#   - C-PKG-02: 提供桌面入口文件
#
# 系统级安装（需要 sudo）:
#   如需安装 systemd 系统服务、logrotate 配置或全局 .desktop 文件，
#   请使用 deploy/systemd/nom.service 与 deploy/linux/nom.desktop 手动部署，
#   或参见 M4-04 任务中的系统级安装说明。
set -euo pipefail

INSTALL_DIR="${1:-@INSTALL_DIR@}"
VERSION="@VERSION@"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Installing NOM ${VERSION} (desktop mode) to ${INSTALL_DIR}"

# 创建安装目录（C-ARCH-18: 无需 root 权限）
if [[ "${SCRIPT_DIR}" != "${INSTALL_DIR}" ]]; then
  mkdir -p "${INSTALL_DIR}"
  cp -a "${SCRIPT_DIR}/." "${INSTALL_DIR}/"
fi

# 数据目录按 XDG 规范（C-DATA-15）
# 实际路径由 Platform.data_dir() 在运行时确定，此处仅创建占位目录
# 用户级安装：~/.local/share/NOM
# 数据目录：~/.local/share/NOM/{db,ts,backups}
# 配置目录：~/.config/NOM
# 日志目录：~/.local/state/NOM/logs
echo "Data directories will be created on first run per XDG spec."
echo "  Data:   ~/.local/share/NOM/"
echo "  Config: ~/.config/NOM/"
echo "  Logs:   ~/.local/state/NOM/logs/"

# 桌面入口（C-PKG-02、C-FE-09）
# 用户级安装：复制到 ~/.local/share/applications/
DESKTOP_DIR="${HOME}/.local/share/applications"
if [[ -f "${INSTALL_DIR}/nom.desktop" ]]; then
  mkdir -p "${DESKTOP_DIR}"
  # 替换 Exec 路径为实际安装目录
  sed "s|@INSTALL_DIR@|${INSTALL_DIR}|g" "${INSTALL_DIR}/nom.desktop" \
    > "${DESKTOP_DIR}/nom.desktop"
  chmod 644 "${DESKTOP_DIR}/nom.desktop"
  echo "Desktop entry installed: ${DESKTOP_DIR}/nom.desktop"
  # 更新桌面数据库（可选）
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "${DESKTOP_DIR}" 2>/dev/null || true
  fi
fi

# 图标安装（C-FE-09）
# 安装到 hicolor 图标主题，供桌面入口使用
ICON_DIR="${HOME}/.local/share/icons/hicolor/48x48/apps"
if [[ -f "${INSTALL_DIR}/nom.png" ]]; then
  mkdir -p "${ICON_DIR}"
  cp "${INSTALL_DIR}/nom.png" "${ICON_DIR}/nom.png"
  echo "Icon installed: ${ICON_DIR}/nom.png"
elif [[ -f "${INSTALL_DIR}/nom.svg" ]]; then
  # SVG 图标：安装到 scalable 目录
  ICON_SCALABLE="${HOME}/.local/share/icons/hicolor/scalable/apps"
  mkdir -p "${ICON_SCALABLE}"
  cp "${INSTALL_DIR}/nom.svg" "${ICON_SCALABLE}/nom.svg"
  echo "Icon installed: ${ICON_SCALABLE}/nom.svg"
fi

# 创建启动脚本（可选）
BIN_DIR="${HOME}/.local/bin"
if [[ -d "${BIN_DIR}" ]] || mkdir -p "${BIN_DIR}" 2>/dev/null; then
  cat > "${BIN_DIR}/nom" << EOF
#!/usr/bin/env bash
# NOM 启动器
exec "${INSTALL_DIR}/nom" "\$@"
EOF
  chmod +x "${BIN_DIR}/nom"
  echo "Launcher installed: ${BIN_DIR}/nom"
fi

echo ""
echo "Installation complete."
echo ""
echo "Launch options:"
echo "  1. Desktop entry:  Applications menu → NOM 核电智能运维平台"
echo "  2. Terminal:       nom"
echo "  3. Direct:         ${INSTALL_DIR}/nom"
echo ""
echo "First launch will create data directories and initialize the admin user."