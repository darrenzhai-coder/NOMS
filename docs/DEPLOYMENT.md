# NOM 部署指南

## 目录

1. [Windows 桌面部署](#windows-桌面部署)
2. [Linux 桌面部署](#linux-桌面部署)
3. [Linux 服务部署](#linux-服务部署)
4. [容器部署](#容器部署)
5. [升级与回滚](#升级与回滚)
6. [排障指南](#排障指南)
7. [卸载](#卸载)

---

## Windows 桌面部署

### 前提条件

- Windows 10/11 x86_64
- 无 Python 依赖（onedir 自包含）

### 安装步骤

1. 解压 `nom-0.1.0-windows-x86_64.tar.gz` 到目标目录
2. 双击 `nom.exe` 启动，或命令行执行：

```cmd
nom.exe --data-dir %LOCALAPPDATA%\NOM
```

3. 首次启动使用预置管理员账号登录（演示/冒烟环境）。生产部署的口令投递与首启流程见 `docs/risk-register.md` Q-02（待确认），在 Q-02 闭环前请勿直接用于生产
4. 浏览器自动打开 `http://127.0.0.1:8080`

### 数据目录

| 类型 | 默认路径 |
|---|---|
| 数据 | `%LOCALAPPDATA%\NOM\` |
| 配置 | `%LOCALAPPDATA%\NOM\config\` |
| 日志 | `%LOCALAPPDATA%\NOM\logs\` |

### 开机自启（可选）

将 `nom.exe --no-browser --data-dir %LOCALAPPDATA%\NOM` 添加到「启动」文件夹。

---

## Linux 桌面部署

### 前提条件

- glibc ≥ 2.28
- XDG 兼容桌面环境（GNOME / KDE）

### 安装步骤

```bash
# 1. 解压到 /opt
sudo tar xzf nom-0.1.0-x86_64-linux-gnu.tar.gz -C /opt/

# 2. 运行安装脚本
cd /opt/nom-0.1.0-x86_64-linux-gnu
sudo ./install.sh /opt/nom

# 3. 启动
/opt/nom/nom --no-browser
```

### 桌面入口

安装脚本会将 `nom.desktop` 复制到 `/usr/share/applications/`，并尝试调用 `update-desktop-database` 刷新桌面数据库。

### 数据目录

| 类型 | 默认路径 |
|---|---|
| 数据 | `~/.local/share/nom/` |
| 配置 | `~/.config/nom/` |
| 日志 | `~/.local/state/nom/logs/` |

---

## Linux 服务部署

### 前提条件

- systemd 系统
- glibc ≥ 2.28
- 非 root 用户 `nom`（须预先创建；`install.sh` 会校验，缺失则报错并给出 `useradd` 命令）

### 安装步骤

```bash
# 1. 解压
sudo tar xzf nom-0.1.0-x86_64-linux-gnu.tar.gz -C /opt/

# 2. 安装
sudo /opt/nom-0.1.0-x86_64-linux-gnu/install.sh /opt/nom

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

### 日志查看

```bash
journalctl -u nom -f
```

### 备份

```bash
# 手动备份
sudo systemctl start nom-backup.service

# 查看备份
ls /var/lib/nom/db/backups/
```

---

## 容器部署

### 前提条件

- Docker 20.10+
- 非 root 容器运行

### 快速启动

```bash
# 构建镜像
docker build -t nom:0.1.0 -f deploy/docker/Dockerfile .

# 启动
docker run -d --name nom -p 127.0.0.1:8080:8080 -v nom-data:/var/lib/nom nom:0.1.0

# 验证
docker exec nom python -m nom --check --data-dir /var/lib/nom
```

### 完整部署

```bash
# 使用 docker-compose
docker-compose -f deploy/docker/docker-compose.yml up -d

# 查看日志
docker logs nom -f

# 备份
docker-compose -f deploy/docker/docker-compose.yml run --rm nom-backup
```

### 构建镜像 digest（C-DEP-09）

```bash
docker inspect --format='{{.Id}}' nom:0.1.0
```

---

## 升级与回滚

### 升级

> 注：`nom --backup` 跨进程写与单写者约束（C-ARCH-19）存在冲突（Q-04，待确认）。
> 升级前须**先停服**再执行备份，或在停服状态下直接拷贝数据目录。

1. 备份当前数据：`nom --backup`
2. 停止服务：`systemctl stop nom`
3. 替换产物目录
4. 启动服务：`systemctl start nom`
5. 验证：`nom --check`

### 回滚

1. 停止服务
2. 恢复备份：`nom --restore <backup-file>`
3. 启动服务

---

## 排障指南

### 服务无法启动

```bash
# 检查日志
journalctl -u nom -n 50

# 常见原因
# 1. 数据目录权限错误
ls -la /var/lib/nom/
chown -R nom:nom /var/lib/nom

# 2. 端口被占用
ss -tlnp | grep 8080
# 修改配置或释放端口

# 3. 数据库版本不兼容
nom --check --data-dir /var/lib/nom
# 按提示恢复备份或升级
```

### 健康检查失败

```bash
# 手动测试
curl -v http://127.0.0.1:8080/api/health

# 检查服务状态
systemctl status nom

# 检查磁盘空间
df -h /var/lib/nom
```

### 备份失败

```bash
# 检查备份目录权限
ls -ld /var/lib/nom/db/backups/
chown nom:nom /var/lib/nom/db/backups/

# 手动触发备份
systemctl start nom-backup.service
journalctl -u nom-backup -n 20
```

---

## 卸载

> 卸载默认**保留数据目录**；如需彻底清除，按各形态注释中的 `--purge` 步骤手动执行，操作不可逆。

### Windows 桌面

1. 关闭 `nom.exe` 进程（任务管理器或 `taskkill /IM nom.exe`）
2. 删除安装目录（解压目录）
3. 保留数据：不操作；彻底清除：删除 `%LOCALAPPDATA%\NOM`

### Linux 桌面

```bash
# 1. 停止进程
pkill -f "/opt/nom/nom" || true

# 2. 移除桌面入口
sudo rm -f /usr/share/applications/nom.desktop
sudo update-desktop-database -q 2>/dev/null || true

# 3. 移除安装目录
sudo rm -rf /opt/nom

# 4. 保留数据：跳过；彻底清除（--purge）：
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

# 4. 保留数据：跳过；彻底清除（--purge，不可逆）：
#    sudo rm -rf /var/lib/nom /var/log/nom /etc/nom
#    sudo userdel nom || true
```

### 容器

```bash
docker stop nom && docker rm nom
docker image rm nom:0.1.0
# 保留数据：跳过；彻底清除（--purge）：
# docker volume rm nom-data
```

---

## 文件清单

| 文件 | 说明 |
|---|---|
| `deploy/systemd/nom.service` | systemd 服务单元 |
| `deploy/systemd/nom-backup.timer` | 备份定时器 |
| `deploy/systemd/nom-backup.service` | 备份任务 |
| `deploy/logrotate/nom` | 日志轮转配置 |
| `deploy/nginx/nom.conf` | nginx 反向代理样例 |
| `deploy/docker/Dockerfile` | 容器镜像 |
| `deploy/docker/docker-compose.yml` | Docker Compose |
| `deploy/linux/install.sh` | Linux 安装脚本（校验 nom 用户、装 systemd unit、装桌面入口） |
| `deploy/linux/nom.desktop` | Linux 桌面入口 |
| `deploy/linux/build.sh` | Linux onedir 构建脚本（glibc 2.28 基线） |
| `BUILD-INFO.txt` | 构建信息（C-PKG-10） |