# NOM 部署指南

> **版本**: 26.2.1 | **修订日期**: 2026-11-16 | **关联约束**: C-DOC-05, C-DOC-01
>
> 本文档与 `scripts/package.py`、`deploy/` 配置、`scripts/smoke_test.py`、`scripts/demo.py` 保持一致。
> 平台标签：`windows-x86_64`、`x86_64-linux-gnu`。

## 目录

1. [Windows 桌面部署](#windows-桌面部署)
2. [Linux 桌面部署](#linux-桌面部署)
3. [Linux 服务部署](#linux-服务部署)
4. [容器部署](#容器部署)
5. [升级与回滚](#升级与回滚)
6. [排障指南](#排障指南)
7. [卸载](#卸载)
8. [演示脚本](#演示脚本)

---

## Windows 桌面部署

### 前提条件

- Windows 10/11 x86_64
- 无 Python 依赖（onedir 自包含）

### 安装步骤

```cmd
:: 1. 解压产物
:: 解压 nom-0.2.0-windows-x86_64.zip 到目标目录，如 C:\Program Files\NOM

:: 2. 启动（双击 nom.exe 或命令行）
nom.exe --data-dir %APPDATA%\NOM

:: 3. 浏览器自动打开 http://127.0.0.1:8080
```

### 数据目录

| 类型 | 默认路径 | 说明 |
|---|---|---|
| 数据 | `%APPDATA%\NOM\` | Roaming 目录，按 Windows 规范 |
| 配置 | `%APPDATA%\NOM\config\` | 数据目录子目录 |
| 日志 | `%APPDATA%\NOM\logs\` | 数据目录子目录 |

> **注意**: 数据目录由 `src/nom/adapters/platform_windows.py` 的 `WindowsPlatform.data_dir()` 确定，使用 `%APPDATA%`（Roaming）而非 `%LOCALAPPDATA%`。

### 开机自启（可选）

将 `nom.exe --no-browser --data-dir %APPDATA%\NOM` 添加到「启动」文件夹（`shell:startup`）。

### 验证安装

```cmd
:: 只读自检
nom.exe --check --data-dir %APPDATA%\NOM

:: 健康检查
curl http://127.0.0.1:8080/api/health
```

---

## Linux 桌面部署

### 前提条件

- glibc ≥ 2.28
- XDG 兼容桌面环境（GNOME / KDE）
- 非 root 用户运行（C-ARCH-18）

### 安装步骤

```bash
# 1. 解压到 /opt
sudo tar xzf nom-0.2.0-x86_64-linux-gnu.tar.gz -C /opt/

# 2. 运行安装脚本（校验 nom 用户、装桌面入口）
cd /opt/nom-0.2.0-x86_64-linux-gnu
sudo ./install.sh /opt/nom

# 3. 启动
/opt/nom/nom --no-browser
```

### 桌面入口

安装脚本会将 `nom.desktop` 复制到 `~/.local/share/applications/`，并尝试调用 `update-desktop-database` 刷新桌面数据库。

### 数据目录

| 类型 | 默认路径 | 说明 |
|---|---|---|
| 数据 | `~/.local/share/nom/` | `$XDG_DATA_HOME` 或 `~/.local/share` |
| 配置 | `~/.config/nom/` | `$XDG_CONFIG_HOME` 或 `~/.config` |
| 日志 | `~/.local/state/nom/logs/` | `$XDG_STATE_HOME` 或 `~/.local/state` |

> 数据目录由 `src/nom/adapters/platform_linux.py` 的 `LinuxPlatform.data_dir()` 确定，按 XDG 规范。

### 验证安装

```bash
# 只读自检
/opt/nom/nom --check --data-dir ~/.local/share/nom

# 健康检查
curl http://127.0.0.1:8080/api/health
```

---

## Linux 服务部署

### 前提条件

- systemd 系统
- glibc ≥ 2.28
- 非 root 用户 `nom`（须预先创建；`install.sh` 会校验，缺失则报错并给出 `useradd` 命令）

### 安装步骤

```bash
# 1. 解压
sudo tar xzf nom-0.2.0-x86_64-linux-gnu.tar.gz -C /opt/

# 2. 运行安装脚本
sudo /opt/nom-0.2.0-x86_64-linux-gnu/install.sh /opt/nom

# 3. 配置 systemd
sudo cp deploy/systemd/nom.service /etc/systemd/system/
sudo cp deploy/systemd/nom-backup.timer /etc/systemd/system/
sudo cp deploy/systemd/nom-backup.service /etc/systemd/system/
sudo systemctl daemon-reload

# 4. 启动
sudo systemctl enable --now nom
sudo systemctl enable --now nom-backup.timer

# 5. 验证
systemctl status nom
curl http://127.0.0.1:8080/api/health
```

### 服务配置

| 项 | 值 |
|---|---|
| 用户 | `nom` |
| 工作目录 | `/var/lib/nom` |
| 数据目录 | `/var/lib/nom` |
| 日志目录 | `/var/log/nom` |
| 端口 | 8080 |
| 内存限制 | 512M |

### 日志查看

```bash
journalctl -u nom -f
journalctl -u nom -n 50 --no-pager
```

### 备份

```bash
# 手动备份
sudo systemctl start nom-backup.service

# 查看备份
ls /var/lib/nom/db/backups/

# 查看备份日志
journalctl -u nom-backup -f
```

### 安全加固（C-SEC-09）

`deploy/systemd/nom.service` 已配置：
- `NoNewPrivileges=true`
- `PrivateTmp=true`
- `ProtectSystem=strict`
- `ProtectHome=true`
- `PrivateDevices=true`
- `MemoryDenyWriteExecute=true`
- `SystemCallFilter=@system-service`

### 服务化部署（ADR-0006，D-04）

> 7.4.2.6 要求「各类应用服务应能独立安装和运行」。服务化形态将单进程拆为
> 5 个独立服务；桌面形态仍沿用单进程（`nom.service` 保留为兼容模式）。

| 服务 | 端口 | 职责 | 写权限 | 对外 |
|---|---|---|---|---|
| `nom-api` | 8080 | HTTP 入口、认证、页面、只读查询 | 否 | 是（经 nginx） |
| `nom-writer` | 8090 | 唯一写者：业务写、审计写、迁移、备份调度 | 是 | 否（仅回环） |
| `nom-rules` | 8091 | 时域特征计算（规则引擎待 C-08） | 否 | 否 |
| `nom-model` | 8092 | 模型推理与 RUL（不参与故障判定与健康评分） | 否 | 否 |
| `nom-report` | 8093 | 报表与导出 | 否 | 否 |

```bash
# 1. 安装 unit（保留 nom.service 作为单进程兼容模式，二选一启用）
sudo cp deploy/systemd/nom-{writer,rules,model,report,api}.service /etc/systemd/system/
sudo systemctl daemon-reload

# 2. 启动顺序：writer（建库/迁移）-> 只读服务 -> api
sudo systemctl enable --now nom-writer
sudo systemctl enable --now nom-rules nom-model nom-report
sudo systemctl enable --now nom-api

# 3. 健康检查
curl -f http://127.0.0.1:8090/health   # writer
curl -f http://127.0.0.1:8091/health   # rules
curl -f http://127.0.0.1:8092/health   # model
curl -f http://127.0.0.1:8093/health   # report
curl -f http://127.0.0.1:8080/health   # api（对外仍走 /api/health）

# 4. 只读自检（不迁移、不建库、不写文件）
sudo -u nom /opt/nom/nom service --name writer --data-dir /var/lib/nom --check
```

停止顺序与启动相反（api -> 只读服务 -> writer），`nom-writer` 最后停以 flush 写队列：

```bash
sudo systemctl stop nom-api nom-rules nom-model nom-report
sudo systemctl stop nom-writer
```

| 项 | 值 |
|---|---|
| 日志文件 | `/var/log/nom/nom-{api,writer,rules,model,report}.log` |
| 日志轮转 | `deploy/logrotate/nom-service` |
| 日志查看 | `journalctl -u nom-api -f`（每服务独立 unit） |
| 服务发现 | 本地端口表（`src/nom/services/registry.py`），可用 `NOM_SERVICE_<NAME>_PORT` 覆盖 |
| 内部写接口 | `POST http://127.0.0.1:8090/internal/v1/writes`（仅回环，nginx 拒绝 `/internal/`） |
| 写操作白名单 | `audit.append` / `user.create` / `user.update_password` / `user.update_role` / `user.set_disabled` / `user.soft_delete` / `user.bump_session` / `user.increment_failed` / `user.reset_failed` / `user.set_lockout` / `warning.save` / `settings.update` |

**写路径必须指向 `nom-writer`（D-03）**：服务化形态下 `nom-api`、`nom-rules`、`nom-model`、
`nom-report` 均以 SQLite `mode=ro` 打开数据库，不创建写队列、不持可写连接。用户管理、
设置变更、预警确认/解除/反馈、审计追加统一经 `LoopbackWriteClient` 转发到
`nom-writer` 的 `POST /internal/v1/writes`。`nom-api` 通过环境变量
`NOM_SERVICE_WRITER_PORT`（默认 `8090`）定位 writer；该值必须与 `nom-writer.service`
的 `--port` 一致。`nom-writer` 不可达时写请求返回 **503**，不会回退为本地写。

**故障隔离**：只读服务与 `nom-api` 均以软依赖（`Wants`/`After`）挂到 `nom-writer`，
单一服务故障不会级联停掉其余服务；只读路径在 `nom-writer` 存活时持续可用。
`nom-writer` 不可用时写请求返回 503（审计不旁路）。

**服务化排障**：

```bash
# 单服务端口占用（严格端口模式拒绝启动）
ss -tlnp | grep -E '8080|8090|8091|8092|8093'
journalctl -u nom-writer -n 50 --no-pager

# 只读服务报「数据库不存在」：先启 nom-writer 完成初始化
journalctl -u nom-rules -n 20 --no-pager

# 只读服务报「attempt to write a readonly database」：检查 /var/lib/nom 的 -wal/-shm 权限
ls -la /var/lib/nom/*.db*

# 写操作返回 503「写服务不可用」：确认 writer 存活、端口一致、/internal/ 未被反向代理拦截
curl -f http://127.0.0.1:8090/health
systemctl show nom-api -p Environment | tr ' ' '\n' | grep NOM_SERVICE_WRITER_PORT
journalctl -u nom-api -n 50 --no-pager | grep -E '写服务不可达|internal/v1/writes'
```

**服务化回滚**：单服务回滚只需替换该服务产物并 `systemctl restart nom-xxx`；
`nom-writer` 回滚须先停 `nom-api`（避免写请求落到旧 schema），按逆序执行。
全站回滚可 `systemctl disable --now nom-{api,rules,model,report,writer}` 后启用
`nom.service` 单进程兼容模式。

---

## 容器部署

### 前提条件

- Docker 20.10+
- 非 root 容器运行（C-SEC-08）

### 快速启动

```bash
# 构建镜像
docker build -t nom:0.2.0 -f deploy/docker/Dockerfile .

# 运行（端口仅绑定 127.0.0.1，对外需经反代）
docker run -d --name nom -p 127.0.0.1:8080:8080 -v nom-data:/data nom:0.2.0

# 验证
docker exec nom python -m nom --check --data-dir /data
curl http://127.0.0.1:8080/api/health
```

### 完整部署（docker-compose）

```bash
# 启动
docker-compose -f deploy/docker/docker-compose.yml up -d

# 查看日志
docker logs nom -f

# 备份
docker-compose -f deploy/docker/docker-compose.yml run --rm nom-backup

# 停止
docker-compose -f deploy/docker/docker-compose.yml down
```

### 容器配置

| 项 | 值 |
|---|---|
| 数据目录 | `/data` |
| 用户 | UID 1000 (nom) |
| 端口 | 8080 |
| 健康检查 | HTTP 探针 `/api/health` |
| 只读根文件系统 | 是 |
| tmpfs | `/tmp` (100M), `/var/log` (50M) |

> **注意**: 容器数据目录为 `/data`（由 Dockerfile 的 `ENV DATA_DIR=/data` 定义），与桌面/服务部署的路径不同。

### 构建镜像 digest（C-DEP-09）

```bash
# 获取镜像 digest
docker inspect --format='{{index .RepoDigests 0}}' nom:0.2.0

# 获取构建镜像 digest（用于 BUILD-INFO）
docker inspect --format='{{index .RepoDigests 0}}' rockylinux:8
```

### nginx 反向代理（可选）

```bash
# 复制 nginx 配置
sudo cp deploy/nginx/nom.conf /etc/nginx/sites-available/nom
sudo ln -s /etc/nginx/sites-available/nom /etc/nginx/sites-enabled/
sudo systemctl reload nginx
```

> 配置要求：TLS 证书已部署到 `/etc/ssl/certs/nom.crt` 和 `/etc/ssl/private/nom.key`。

---

## 升级与回滚

### 升级

> **注意**: `nom --backup` 跨进程写与单写者约束（C-ARCH-19）存在冲突（Q-04 已拍板豁免）。
> 升级前须**先停服**再执行备份，或在停服状态下直接拷贝数据目录。

```bash
# 1. 备份当前数据
nom --backup --data-dir <DATA_DIR>

# 2. 停止服务
# 桌面：关闭进程
# 服务：sudo systemctl stop nom
# 容器：docker stop nom

# 3. 替换产物目录

# 4. 启动服务

# 5. 验证
nom --check --data-dir <DATA_DIR>
```

### 回滚

```bash
# 1. 停止服务

# 2. 恢复备份（当前 --restore 未实现，见 ADR-0001）
# 手动恢复：将备份文件还原到数据目录

# 3. 启动服务
```

> **已知限制**: `--restore` 功能未实现（ADR-0001），回滚需手动还原备份文件。

---

## 排障指南

### 服务无法启动

```bash
# 检查日志
journalctl -u nom -n 50 --no-pager

# 常见原因：
# 1. 数据目录权限错误
ls -la /var/lib/nom/
sudo chown -R nom:nom /var/lib/nom

# 2. 端口被占用
ss -tlnp | grep 8080
# 修改配置或释放端口

# 3. 数据库版本不兼容
nom --check --data-dir /var/lib/nom
# 按提示恢复备份或升级

# 4. 网络文件系统（C-DATA-16）
df -T /var/lib/nom
# 若为 nfs/cifs 等网络文件系统，WAL 模式会失败，需改用本地存储
```

### 健康检查失败

```bash
# 手动测试
curl -v http://127.0.0.1:8080/api/health

# 检查服务状态
systemctl status nom

# 检查磁盘空间
df -h /var/lib/nom

# 检查日志
docker logs nom -f  # 容器
journalctl -u nom -f  # 服务
```

### 备份失败

```bash
# 检查备份目录权限
ls -ld /var/lib/nom/db/backups/
sudo chown nom:nom /var/lib/nom/db/backups/

# 手动触发备份
sudo systemctl start nom-backup.service
journalctl -u nom-backup -n 20 --no-pager

# 容器备份
docker-compose -f deploy/docker/docker-compose.yml run --rm nom-backup
```

### 桌面入口不显示

```bash
# 更新桌面数据库
update-desktop-database -q ~/.local/share/applications/

# 检查 .desktop 文件
cat ~/.local/share/applications/nom.desktop
```

---

## 卸载

> **重要**: 卸载默认**保留数据目录**；如需彻底清除，按各形态注释中的 `--purge` 步骤手动执行，操作不可逆。
> 卸载只写文档，不出 `uninstall.sh`（C-DOC-05）。

### Windows 桌面

```cmd
:: 1. 关闭 nom.exe 进程（任务管理器或命令行）
taskkill /IM nom.exe /F

:: 2. 删除安装目录（解压目录）
:: 如 C:\Program Files\NOM，直接删除

:: 3. 保留数据：不操作；彻底清除：删除 %APPDATA%\NOM
rmdir /S /Q %APPDATA%\NOM

:: 4. 移除开机自启（如已配置）
:: 删除「启动」文件夹中的快捷方式
```

### Linux 桌面

```bash
# 1. 停止进程
pkill -f "/opt/nom/nom" || true

# 2. 移除桌面入口
rm -f ~/.local/share/applications/nom.desktop
update-desktop-database -q 2>/dev/null || true

# 3. 移除安装目录
sudo rm -rf /opt/nom

# 4. 保留数据：跳过；彻底清除（--purge，不可逆）：
#    rm -rf ~/.local/share/nom ~/.config/nom ~/.local/state/nom
```

### Linux 服务

```bash
# 1. 停止并禁用
sudo systemctl disable --now nom nom-backup.timer 2>/dev/null || true

# 2. 移除 unit
sudo rm -f /etc/systemd/system/nom.service \
          /etc/systemd/system/nom-backup.service \
          /etc/systemd/system/nom-backup.timer
sudo systemctl daemon-reload

# 3. 移除 logrotate 与安装目录
sudo rm -f /etc/logrotate.d/nom
sudo rm -rf /opt/nom

# 4. 移除 nom 用户（可选）
sudo userdel nom || true

# 5. 保留数据：跳过；彻底清除（--purge，不可逆）：
#    sudo rm -rf /var/lib/nom /var/log/nom /etc/nom
```

### 容器

```bash
# 1. 停止并删除容器
docker stop nom && docker rm nom

# 2. 删除镜像
docker image rm nom:0.2.0

# 3. 保留数据：跳过；彻底清除（--purge，不可逆）：
#    docker volume rm nom-data
#    docker volume rm nom-backups
```

### 卸载检查清单

| 形态 | 需清理项 | 数据目录 |
|---|---|---|
| Windows 桌面 | 安装目录、开机自启 | `%APPDATA%\NOM` |
| Linux 桌面 | 安装目录、桌面入口 | `~/.local/share/nom` |
| Linux 服务 | systemd unit、logrotate、安装目录、nom 用户 | `/var/lib/nom` |
| 容器 | 容器、镜像、卷 | `nom-data` 卷 |

---

## 演示脚本

### 一键演示

```bash
# 使用产物自动启动、演示、退出
python scripts/demo.py --artifact dist/nom-0.2.0-x86_64-linux-gnu --platform linux

# 服务已在外部启动
python scripts/demo.py --base-url http://127.0.0.1:8080 --no-auto-start

# Windows
python scripts/demo.py --artifact dist/nom-0.2.0-windows-x86_64 --platform windows
```

### 演示流程

1. **启动服务**（如未就绪且指定 `--artifact`）
2. **登录**（预置账号 `admin` / `Nom@2026admin`）
3. **逐页访问**（10 个页面 200）
4. **演示数据摘要**（核心 API 响应）

### 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 全部通过 |
| 1 | 任一项失败 |

### 参数说明

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--artifact` | 无 | 产物目录（自动启动时需要） |
| `--base-url` | `http://127.0.0.1:8080` | 服务基地址 |
| `--platform` | `windows` | 平台标识（windows/linux） |
| `--data-dir` | `./demo-data` | 数据目录 |
| `--username` | `admin` | 演示账号 |
| `--password` | `Nom@2026admin` | 演示口令 |
| `--timeout` | `30.0` | 等待就绪秒数 |
| `--no-auto-start` | 否 | 服务未就绪时不自动启动 |

### 与冒烟测试的关系

- `scripts/demo.py`：演示脚本，面向用户展示，输出摘要
- `scripts/smoke_test.py`：冒烟测试，面向 CI，输出详细结果
- 两者复用相同的启停与登录能力

---

## 文件清单

| 文件 | 说明 | 约束 |
|---|---|---|
| `deploy/systemd/nom.service` | systemd 服务单元（单进程兼容） | C-SEC-09 |
| `deploy/systemd/nom-writer.service` | 写队列服务单元 | ADR-0006, D-04 |
| `deploy/systemd/nom-rules.service` | 规则/特征服务单元 | ADR-0006, D-04 |
| `deploy/systemd/nom-model.service` | 模型/预测服务单元 | ADR-0006, D-04 |
| `deploy/systemd/nom-report.service` | 报表服务单元 | ADR-0006, D-04 |
| `deploy/systemd/nom-api.service` | API 服务单元（对外入口） | ADR-0006, D-04 |
| `deploy/systemd/nom-backup.timer` | 备份定时器 | C-ARCH-19 |
| `deploy/systemd/nom-backup.service` | 备份任务 | C-ARCH-19 |
| `deploy/logrotate/nom` | 日志轮转配置（单进程） | C-OBS-05 |
| `deploy/logrotate/nom-service` | 日志轮转配置（服务化） | ADR-0006, D-04 |
| `deploy/nginx/nom.conf` | nginx 反向代理样例 | C-SEC-04 |
| `deploy/docker/Dockerfile` | 容器镜像 | C-PKG-14, C-SEC-08 |
| `deploy/docker/docker-compose.yml` | Docker Compose | C-PKG-14 |
| `deploy/linux/install.sh` | Linux 安装脚本 | C-ARCH-18, C-DATA-15 |
| `deploy/linux/nom.desktop` | Linux 桌面入口 | C-PKG-02 |
| `deploy/linux/build.sh` | Linux onedir 构建脚本 | C-PKG-02 |
| `scripts/package.py` | 打包脚本 | C-PKG-01~04 |
| `scripts/smoke_test.py` | 冒烟测试 | C-TEST-06 |
| `scripts/demo.py` | 演示脚本 | C-DOC-05 |
| `BUILD-INFO.txt` | 构建信息 | C-PKG-10 |

---

## 一致性检查

### 平台标签一致性

| 来源 | Windows | Linux |
|---|---|---|
| `scripts/package.py` | `windows-x86_64` | `x86_64-linux-gnu` |
| `docs/DEPLOYMENT.md` | `windows-x86_64` | `x86_64-linux-gnu` |
| `deploy/linux/build.sh` | - | `x86_64-linux-gnu` |
| **结论** | ✅ 一致 | ✅ 一致 |

### 数据目录一致性

| 来源 | Windows | Linux | 容器 |
|---|---|---|---|
| `platform_*.py` | `%APPDATA%\NOM` | `~/.local/share/nom` | `/data` |
| `docs/DEPLOYMENT.md` | `%APPDATA%\NOM` | `~/.local/share/nom` | `/data` |
| **结论** | ✅ 一致 | ✅ 一致 | ✅ 一致 |

### 服务配置一致性

| 来源 | 用户 | 数据目录 | 端口 |
|---|---|---|---|
| `deploy/systemd/nom.service` | `nom` | `/var/lib/nom` | 8080 |
| `docs/DEPLOYMENT.md` | `nom` | `/var/lib/nom` | 8080 |
| **结论** | ✅ 一致 | ✅ 一致 | ✅ 一致 |

---

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-09 | 初版，分平台部署文档 | M4-08, C-DOC-05 |
| 2026-11-09 | 修正 Windows 数据目录为 `%APPDATA%` | `platform_windows.py` |
| 2026-11-09 | 修正容器数据目录为 `/data` | `Dockerfile` |
| 2026-11-10 | 新增服务化部署章节（5 服务、端口、启停、排障、回滚） | ADR-0006, D-02~D-04 |
| 2026-11-09 | 补充卸载章节（只写文档） | C-DOC-05 |
| 2026-11-09 | 补充演示脚本章节 | C-DOC-05 |