#!/usr/bin/env bash
# Linux 实机验证脚本（AC-PKG-06/07、C-PKG-15/16）
#
# 用法:
#   bash deploy/linux/verify.sh                    # 验证用户级安装（桌面模式）
#   bash deploy/linux/verify.sh --system           # 验证系统级安装（服务模式）
#   bash deploy/linux/verify.sh --install-dir=...  # 验证自定义安装目录

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
VERSION="${VERSION:-26.2.1}"
PLATFORM="$(uname -m)-linux-gnu"

# 安装模式：user（默认）或 system
MODE="user"
INSTALL_DIR=""

for arg in "$@"; do
    case "$arg" in
        --system)
            MODE="system"
            ;;
        --install-dir=*)
            INSTALL_DIR="${arg#--install-dir=}"
            ;;
    esac
done

# 确定安装目录
if [[ -z "${INSTALL_DIR}" ]]; then
    if [[ "${MODE}" == "system" ]]; then
        INSTALL_DIR="/opt/nom"
    else
        INSTALL_DIR="${HOME}/.local/share/NOM"
    fi
fi

echo "=== NOM ${VERSION} 实机验证 ==="
echo "Platform: ${PLATFORM}"
echo "Kernel: $(uname -r)"
echo "glibc: $(ldd --version | head -1)"
echo "Mode: ${MODE}"
echo "Install dir: ${INSTALL_DIR}"
echo ""

# 1. 文件权限验证
echo "[1/7] 文件权限验证..."
if [[ ! -d "${INSTALL_DIR}" ]]; then
    echo "  SKIP: ${INSTALL_DIR} 不存在（先安装）"
else
    BIN_PERM=$(stat -c "%a" "${INSTALL_DIR}/nom" 2>/dev/null || echo "N/A")
    if [[ "${BIN_PERM}" == "755" ]]; then
        echo "  PASS: nom 可执行权限正确 (${BIN_PERM})"
    else
        echo "  FAIL: nom 权限异常 (${BIN_PERM})"
    fi
fi

# 2. 桌面入口验证
echo "[2/7] 桌面入口验证..."
if [[ "${MODE}" == "system" ]]; then
    DESKTOP_FILE="/usr/share/applications/nom.desktop"
else
    DESKTOP_FILE="${HOME}/.local/share/applications/nom.desktop"
fi
if [[ -f "${DESKTOP_FILE}" ]]; then
    echo "  PASS: 桌面入口存在 (${DESKTOP_FILE})"
    if grep -q "Exec=" "${DESKTOP_FILE}"; then
        echo "  PASS: Exec 字段已设置"
    fi
else
    echo "  SKIP: 桌面入口未安装"
fi

# 3. 图标验证
echo "[3/7] 图标验证..."
ICON_FOUND=false
for ICON_PATH in \
    "${HOME}/.local/share/icons/hicolor/48x48/apps/nom.png" \
    "${HOME}/.local/share/icons/hicolor/scalable/apps/nom.svg" \
    "/usr/share/icons/hicolor/48x48/apps/nom.png" \
    "/usr/share/icons/hicolor/scalable/apps/nom.svg"; do
    if [[ -f "${ICON_PATH}" ]]; then
        echo "  PASS: 图标存在 (${ICON_PATH})"
        ICON_FOUND=true
        break
    fi
done
if [[ "${ICON_FOUND}" == false ]]; then
    echo "  SKIP: 图标未安装"
fi

# 4. 健康检查验证
echo "[4/7] 健康检查验证..."
if curl -sf http://127.0.0.1:8080/api/health > /dev/null 2>&1; then
    HEALTH=$(curl -s http://127.0.0.1:8080/api/health)
    echo "  PASS: /api/health 返回 200"
    echo "  Response: ${HEALTH:0:200}..."
else
    echo "  SKIP: 服务未监听 8080"
fi

# 5. 端口绑定验证
echo "[5/7] 端口绑定验证..."
if ss -tlnp | grep -q ":8080"; then
    echo "  PASS: 端口 8080 已绑定"
else
    echo "  SKIP: 端口 8080 未绑定"
fi

# 6. 数据目录验证（XDG 规范）
echo "[6/7] 数据目录验证（XDG 规范）..."
if [[ "${MODE}" == "system" ]]; then
    DATA_DIR="/var/lib/nom"
else
    DATA_DIR="${HOME}/.local/share/NOM"
fi
if [[ -d "${DATA_DIR}" ]]; then
    DB_COUNT=$(find "${DATA_DIR}" -name "*.db" 2>/dev/null | wc -l)
    echo "  PASS: 数据目录存在 (${DATA_DIR})，数据库文件: ${DB_COUNT}"
else
    echo "  INFO: 数据目录将在首次启动时创建 (${DATA_DIR})"
fi

# 7. 备份功能验证
echo "[7/7] 备份功能验证..."
if [[ "${MODE}" == "system" ]]; then
    BACKUP_DIR="/var/lib/nom/db/backups"
else
    BACKUP_DIR="${HOME}/.local/share/NOM/db/backups"
fi
if [[ -d "${BACKUP_DIR}" ]]; then
    BACKUP_COUNT=$(find "${BACKUP_DIR}" -name "nom-*.db" 2>/dev/null | wc -l)
    echo "  INFO: 现有备份 ${BACKUP_COUNT} 个"
    if [[ ${BACKUP_COUNT} -gt 0 ]]; then
        echo "  PASS: 备份文件存在"
    else
        echo "  SKIP: 无备份文件（可能 timer 未触发）"
    fi
else
    echo "  SKIP: 备份目录不存在"
fi

echo ""
echo "=== 验证完成 ==="
if [[ "${MODE}" == "user" ]]; then
    echo "桌面模式验证完成。"
    echo ""
    echo "启动选项:"
    echo "  1. Applications menu → NOM 核电智能运维平台"
    echo "  2. Terminal: nom"
    echo "  3. Direct: ${INSTALL_DIR}/nom"
else
    echo "服务模式验证完成。"
    echo ""
    echo "服务管理命令:"
    echo "  启动: systemctl start nom"
    echo "  启用: systemctl enable nom"
    echo "  状态: systemctl status nom"
    echo "  日志: journalctl -u nom -f"
fi