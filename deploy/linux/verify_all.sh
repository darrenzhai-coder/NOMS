#!/usr/bin/env bash
# NOM 部署验收一键校验（G20 / GB/T 46129—2025 8.1.1、8.1.2）
#
# 在已安装并启动服务的 Linux 实机上串联以下检查：
#   1. 安装校验（复用 deploy/linux/verify.sh）
#   2. nom --check 只读自检
#   3. 11 个页面可访问（200，或未登录时 302 到登录页）
#   4. 静态资源 200
#   5. 核心 API 200
#   6. 备份 timer 与 systemd 单元静态检查（systemd-analyze verify 若可用）
#
# 输出：带时间戳的 JSON 报告；全部通过退出 0，任一失败非 0。
#
# 用法:
#   bash deploy/linux/verify_all.sh
#   bash deploy/linux/verify_all.sh --report=/tmp/verify.json
#   bash deploy/linux/verify_all.sh --host=127.0.0.1 --port=8080
#
# 注意：本脚本必须在目标 Linux 实机执行；在 Windows 上只能做 `bash -n` 语法检查。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

HOST="${NOM_HOST:-127.0.0.1}"
PORT="${NOM_PORT:-8080}"
NOM_BIN="${NOM_BIN:-nom}"
REPORT=""
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FAILURES=0
RESULTS=()

PAGES=(
    "/login"
    "/dashboard"
    "/equipment"
    "/equipment/1"
    "/warnings"
    "/diagnosis/1"
    "/analysis"
    "/reports"
    "/settings"
    "/self-check"
    "/wallboard"
)

STATIC_ASSETS=(
    "/static/css/tokens.css"
    "/static/css/base.css"
    "/static/css/layout.css"
    "/static/css/components.css"
    "/static/css/pages.css"
    "/static/js/app.js"
    "/static/js/request.js"
    "/static/js/components.js"
    "/static/js/runtime.js"
)

CORE_APIS=(
    "/api/health"
    "/api/data-sources"
)

for arg in "$@"; do
    case "${arg}" in
        --report=*)
            REPORT="${arg#--report=}"
            ;;
        --host=*)
            HOST="${arg#--host=}"
            ;;
        --port=*)
            PORT="${arg#--port=}"
            ;;
        --nom-bin=*)
            NOM_BIN="${arg#--nom-bin=}"
            ;;
        *)
            echo "未知参数: ${arg}" >&2
            exit 2
            ;;
    esac
done

BASE_URL="http://${HOST}:${PORT}"

if [[ -z "${REPORT}" ]]; then
    REPORT="${PWD}/verify-report-${TIMESTAMP}.json"
fi

json_escape() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//\"/\\\"}"
    value="${value//$'\n'/ }"
    printf '%s' "${value}"
}

record() {
    local name="$1"
    local status="$2"
    local detail="$3"
    RESULTS+=("${name}|${status}|${detail}")
    if [[ "${status}" == "fail" ]]; then
        FAILURES=$((FAILURES + 1))
    fi
    echo "  [${status^^}] ${name}${detail:+：${detail}}"
}

# 1. 安装校验
echo "[1/6] 安装校验（verify.sh）"
if [[ -f "${SCRIPT_DIR}/verify.sh" ]]; then
    if bash "${SCRIPT_DIR}/verify.sh" >/dev/null 2>&1; then
        record "install" "pass" "verify.sh 返回 0"
    else
        record "install" "fail" "verify.sh 返回非 0"
    fi
else
    record "install" "fail" "缺少 deploy/linux/verify.sh"
fi

# 2. nom --check 只读自检
echo "[2/6] nom --check"
if command -v "${NOM_BIN}" >/dev/null 2>&1; then
    if "${NOM_BIN}" --check >/dev/null 2>&1; then
        record "self_check" "pass" "nom --check 返回 0"
    else
        record "self_check" "fail" "nom --check 返回非 0"
    fi
else
    record "self_check" "skip" "PATH 中未找到 ${NOM_BIN}"
fi

if ! command -v curl >/dev/null 2>&1; then
    record "http" "fail" "curl 不可用，无法执行页面/静态资源/API 检查"
else
    # 3. 页面可访问
    echo "[3/6] 页面可访问性"
    page_failures=0
    for page in "${PAGES[@]}"; do
        code="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}${page}" || true)"
        if [[ "${code}" != "200" && "${code}" != "302" ]]; then
            page_failures=$((page_failures + 1))
            echo "    ${page} -> ${code}"
        fi
    done
    if [[ "${page_failures}" -eq 0 ]]; then
        record "pages" "pass" "${#PAGES[@]} 个页面均返回 200/302"
    else
        record "pages" "fail" "${page_failures}/${#PAGES[@]} 个页面异常"
    fi

    # 4. 静态资源
    echo "[4/6] 静态资源"
    static_failures=0
    for asset in "${STATIC_ASSETS[@]}"; do
        code="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}${asset}" || true)"
        if [[ "${code}" != "200" ]]; then
            static_failures=$((static_failures + 1))
            echo "    ${asset} -> ${code}"
        fi
    done
    if [[ "${static_failures}" -eq 0 ]]; then
        record "static" "pass" "${#STATIC_ASSETS[@]} 个静态资源均返回 200"
    else
        record "static" "fail" "${static_failures}/${#STATIC_ASSETS[@]} 个静态资源异常"
    fi

    # 5. 核心 API
    echo "[5/6] 核心 API"
    api_failures=0
    for api in "${CORE_APIS[@]}"; do
        code="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}${api}" || true)"
        if [[ "${code}" != "200" ]]; then
            api_failures=$((api_failures + 1))
            echo "    ${api} -> ${code}"
        fi
    done
    if [[ "${api_failures}" -eq 0 ]]; then
        record "core_api" "pass" "${#CORE_APIS[@]} 个核心 API 均返回 200"
    else
        record "core_api" "fail" "${api_failures}/${#CORE_APIS[@]} 个核心 API 异常"
    fi
fi

# 6. 备份 timer 与 systemd 单元静态检查
echo "[6/6] systemd 单元与备份 timer"
UNIT_DIR="${REPO_ROOT}/deploy/systemd"
unit_missing=0
for unit in "nom.service" "nom-backup.service" "nom-backup.timer"; do
    if [[ ! -f "${UNIT_DIR}/${unit}" ]]; then
        unit_missing=$((unit_missing + 1))
        echo "    缺少 ${unit}"
    fi
done
if [[ "${unit_missing}" -gt 0 ]]; then
    record "systemd_files" "fail" "缺少 ${unit_missing} 个单元文件"
elif command -v systemd-analyze >/dev/null 2>&1; then
    if systemd-analyze verify "${UNIT_DIR}/nom.service" "${UNIT_DIR}/nom-backup.service" \
        "${UNIT_DIR}/nom-backup.timer" >/dev/null 2>&1; then
        record "systemd_verify" "pass" "systemd-analyze verify 通过"
    else
        record "systemd_verify" "fail" "systemd-analyze verify 失败"
    fi
else
    record "systemd_verify" "skip" "systemd-analyze 不可用（非 systemd 环境）"
fi

# 输出 JSON 报告
REPORT_DIR="$(dirname "${REPORT}")"
mkdir -p "${REPORT_DIR}" 2>/dev/null || true

{
    printf '{\n'
    printf '  "generated_at": "%s",\n' "$(json_escape "${TIMESTAMP}")"
    printf '  "base_url": "%s",\n' "$(json_escape "${BASE_URL}")"
    printf '  "hostname": "%s",\n' "$(json_escape "$(hostname 2>/dev/null || echo unknown)")"
    printf '  "kernel": "%s",\n' "$(json_escape "$(uname -r 2>/dev/null || echo unknown)")"
    printf '  "result": "%s",\n' "$([[ ${FAILURES} -eq 0 ]] && echo pass || echo fail)"
    printf '  "failures": %d,\n' "${FAILURES}"
    printf '  "steps": [\n'
    count=${#RESULTS[@]}
    index=0
    if [[ ${count} -gt 0 ]]; then
        for entry in "${RESULTS[@]}"; do
            IFS='|' read -r name status detail <<< "${entry}"
            printf '    {"name": "%s", "status": "%s", "detail": "%s"}' \
                "$(json_escape "${name}")" "$(json_escape "${status}")" "$(json_escape "${detail}")"
            index=$((index + 1))
            if [[ ${index} -lt ${count} ]]; then
                printf ','
            fi
            printf '\n'
        done
    fi
    printf '  ]\n'
    printf '}\n'
} > "${REPORT}"

echo ""
echo "== 验收结论 =="
echo "报告: ${REPORT}"
if [[ ${FAILURES} -eq 0 ]]; then
    echo "PASS：全部检查通过"
    exit 0
fi
echo "FAIL：${FAILURES} 项失败"
exit 1