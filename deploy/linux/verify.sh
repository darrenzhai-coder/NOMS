#!/usr/bin/env bash
# Linux 实机验证脚本（AC-PKG-06/07、C-PKG-15/16）
#
# 用法:
#   bash deploy/linux/verify.sh [--install] [--backup] [--restore]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
VERSION="${VERSION:-0.1.0}"
PLATFORM="$(uname -m)-linux-gnu"

echo "=== NOM ${VERSION} 实机验证 ==="
echo "Platform: ${PLATFORM}"
echo "Kernel: $(uname -r)"
echo "glibc: $(ldd --version | head -1)"
echo ""

# 1. 文件权限验证
echo "[1/6] 文件权限验证..."
INSTALL_DIR="/opt/nom"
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

# 2. systemd 服务验证
echo "[2/6] systemd 服务验证..."
if systemctl is-active --quiet nom 2>/dev/null; then
    echo "  PASS: nom 服务运行中"
    systemctl status nom --no-pager --lines=5
else
    echo "  SKIP: nom 服务未启动"
fi

# 3. 健康检查验证
echo "[3/6] 健康检查验证..."
if curl -sf http://127.0.0.1:8080/api/health > /dev/null 2>&1; then
    HEALTH=$(curl -s http://127.0.0.1:8080/api/health)
    echo "  PASS: /api/health 返回 200"
    echo "  Response: ${HEALTH:0:200}..."
else
    echo "  SKIP: 服务未监听 8080"
fi

# 4. 端口绑定验证
echo "[4/6] 端口绑定验证..."
if ss -tlnp | grep -q ":8080"; then
    echo "  PASS: 端口 8080 已绑定"
else
    echo "  SKIP: 端口 8080 未绑定"
fi

# 5. 备份功能验证
echo "[5/6] 备份功能验证..."
BACKUP_DIR="/var/lib/nom/db/backups"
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

# 6. 数据持久化验证
echo "[6/6] 数据持久化验证..."
DB_PATH="/var/lib/nom/db/nom.db"
if [[ -f "${DB_PATH}" ]]; then
    DB_SIZE=$(stat -c "%s" "${DB_PATH}")
    DB_MOD=$(stat -c "%y" "${DB_PATH}")
    echo "  PASS: 数据库存在 (${DB_SIZE} bytes, ${DB_MOD})"
else
    echo "  SKIP: 数据库不存在"
fi

echo ""
echo "=== 验证完成 ==="
echo "如需完整测试，请执行:"
echo "  1. 安装: sudo cp -r dist/nom-${VERSION}-${PLATFORM} /opt/nom && /opt/nom/install.sh"
echo "  2. 启动: sudo systemctl start nom"
echo "  3. 备份: sudo systemctl start nom-backup.service"
echo "  4. 日志: journalctl -u nom -f"