# Linux 实机验证 Runbook（M4-05 / A-07，2026-11-16）

> 目的：在 Linux 实机（华为云 ECS）上一次完成 **M4-03 构建核验 + M4-05 实机验证 + A-07 取证**。
> 本文只描述"在目标机上怎么做"，所有断言以 `deploy/linux/verify_all.sh` 与命令输出为准，不做推定。

## 1. 环境清单

| 项 | 最低要求 | 说明 |
|---|---|---|
| 实例规格 | 2 vCPU / 4 GiB / 40 GiB 系统盘 | 仅用于安装与冒烟，不做压测 |
| 操作系统 | Ubuntu 22.04 LTS 或 Rocky Linux 8.x | Ubuntu 20.04 亦可（glibc 2.31 ≥ 2.28） |
| 构建基座（若在机上构建） | `quay.io/pypa/manylinux_2_28_x86_64` 或 `rockylinux:8` | **不得**用 Ubuntu 22.04 构建 Linux 产物（glibc 2.35 违反基线） |
| 网络 | 仅需首次安装依赖；运行期离线 | 平台运行时不联网 |
| 账号 | 具备 `sudo` 的普通用户 | `install.sh` 会创建 `nom` 系统用户 |
| 端口 | 8080（对外）、8090~8093（ADR-0006 内部服务，本期未启用） | 需在安全组放通 8080 或仅本机回环 |
| 时间同步 | 建议配置 NTP（D5=A） | `nom --check` 的 `time_source` 项会显示 `ntp`/`local` |

## 2. 需上传的文件

| 文件 | 来源 |
|---|---|
| `dist/nom-*-x86_64-linux-gnu.tar.gz` | Linux 构建（`scripts/package.py --platform linux`）或 CI 产物 |
| 仓库 `deploy/linux/{install.sh,verify.sh,verify_all.sh}` | 仓库 |
| 仓库 `deploy/systemd/`、`deploy/logrotate/`、`deploy/nginx/` | 仓库 |

## 3. 执行步骤

```bash
# 0. 解包
tar -xzf nom-*-x86_64-linux-gnu.tar.gz -C /opt
cd /opt/nom-*-x86_64-linux-gnu

# 1. 只读自检（不迁移、不建表）
./nom --check; echo "exit=$?"

# 2. 安装（创建 nom 用户、安装 systemd 单元与 desktop 文件）
sudo bash deploy/linux/install.sh

# 3. 启动并等待就绪
sudo systemctl start nom
curl -fsS http://127.0.0.1:8080/api/health | head -c 200; echo

# 4. 一键部署验收（页面/静态/API/systemd 单元）
sudo bash deploy/linux/verify_all.sh --report=/tmp/verify-$(date -u +%Y%m%dT%H%M%SZ).json
echo "exit=$?"
```

## 4. A-07 取证清单（逐项留证，缺一不可）

| # | 取证项 | 命令 | 通过判据 |
|---|---|---|---|
| A-07-1 | 安装与权限 | `id nom`；`ls -l /var/lib/nom /etc/nom /var/log/nom` | `nom` 用户存在；数据/配置/日志目录属主为 `nom`，权限不含 world-writable |
| A-07-2 | 自启动 | `systemctl is-enabled nom`；`systemctl status nom` | `enabled`、`active (running)` |
| A-07-3 | 重启恢复 | `sudo systemctl restart nom`；再执行 `/api/health` | 30 s 内 200，且 `stage_ms` 记录合理 |
| A-07-4 | 备份 timer | `systemctl list-timers nom-backup.timer`；`systemctl start nom-backup.service` | timer 已激活；手工触发后备份目录出现新 manifest + sha256 校验通过 |
| A-07-5 | 备份恢复 | `./nom --restore <backup>` | 返回 0；恢复后 `./nom --check` 返回 0；审计段按 D4 导出/合并 |
| A-07-6 | 加固 | `ss -lntp`；`systemctl cat nom`；日志轮转 `logrotate -d deploy/logrotate/nom-service` | 仅监听 127.0.0.1 或配置的对外地址；`NoNewPrivileges`/`ProtectSystem` 等加固项在 unit 中生效；logrotate 无语法错误 |
| A-07-7 | systemd 单元静态校验 | `systemd-analyze verify deploy/systemd/*.service deploy/systemd/*.timer` | 无非预期告警 |
| A-07-8 | 逐平台冒烟 | `python scripts/smoke_test.py --artifact /opt/nom-* --platform linux --base-url http://127.0.0.1:8080` | 退出 0（10 页 + static + API） |
| A-07-9 | 静态资源大小写 | `python scripts/check_static.py` | 退出 0（**必须在 Linux 上跑**，Windows 结论无效，C-FE-01） |

## 5. 证据回传

1. 将 `/tmp/verify-*.json`、`nom --check` 输出、`systemctl status` 与 `list-timers` 输出、`ss -lntp` 输出打包为 `reports/linux-a07-<日期>.tar.gz`。
2. 在 `docs/dev-plan.md` §8.5 与 `docs/risk-register.md` A-07 条目中回填结果与日期。
3. 若任一判据不通过：记录命令、实际输出、期望值，登记为阻塞项，**不得以"环境差异"直接放行**。

## 6. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `install.sh` 提示 glibc 过低 | 目标机 glibc < 2.28 | 换 Rocky 8 / Ubuntu 20.04+ |
| `--check` 报 db 待迁移 | 复用了旧数据目录 | 正常：`start` 会自动迁移；`--check` 只读不迁移 |
| 8080 被占用 | 端口冲突 | 服务模式使用 `--strict-port`，不会漂移；先释放端口 |
| `verify_all.sh` 页面 302 | 未登录 | 脚本已把 302→`/login` 视为通过 |
| `systemd-analyze` 不可用 | 容器环境 | 记录为 `skip`，并在 ECS 实机补做 |