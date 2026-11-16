# NOM 容器镜像 Dockerfile（C-PKG-14、C-DEP-09、C-SEC-08）
#
# 构建命令：
#   docker build -t nom:0.2.0 -f deploy/docker/Dockerfile .
#
# 运行命令：
#   docker run -d --name nom -p 127.0.0.1:8080:8080 -v nom-data:/data nom:0.2.0
#
# 基础镜像 digest（C-DEP-09 / TBD-17）：
#   当前使用占位符，实际构建前需执行：
#   docker pull python:3.11-slim
#   docker inspect --format='{{index .RepoDigests 0}}' python:3.11-slim
#   将输出填入下方 <TBD-17> 占位符
#
# 安全约束：
#   - 非 root 用户运行（USER 1000）
#   - 只读根文件系统（由 compose 配置 readonly）
#   - /data 卷挂载（持久化数据）
#   - 健康检查使用 HTTP 探针（避免 T-02 容器自锁）
#
# 体积约束：
#   - 镜像体积 ≤ 600 MB（TBD-15 / NFR-PKG-01）

# =============================================================================
# 阶段 1: 构建环境（glibc ≤ 2.28，满足 NFR-PKG-02）
# =============================================================================
FROM python:3.11-slim@sha256:<TBD-17> AS builder

# 构建环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

# 安装构建依赖（仅构建阶段需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    make \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖锁文件（利用 Docker 缓存层）
COPY requirements.lock .

# 安装 Python 依赖（hash 锁定，C-DEP-02/03）
RUN pip install --upgrade pip && \
    pip install --require-hashes -r requirements.lock

# 复制源码、配置、模板、静态资源
COPY src/ ./src/
COPY config/ ./config/
COPY templates/ ./templates/
COPY static/ ./static/
COPY alembic.ini .
COPY alembic/ ./alembic/
COPY pyproject.toml .
COPY README.md .
COPY CHANGELOG.md .

# 安装 NOM 包（无依赖，已在上层安装）
RUN pip install --no-deps .

# =============================================================================
# 阶段 2: 运行时镜像（最小化攻击面）
# =============================================================================
FROM python:3.11-slim@sha256:<TBD-17> AS runtime

# 运行时环境变量
ENV PYTHONUTF8=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    DATA_DIR=/data \
    APP_HOME=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 创建非 root 用户（C-SEC-08）
# UID 1000 为非特权用户，符合容器安全最佳实践
RUN groupadd --system --gid 1000 nom && \
    useradd --system --uid 1000 --gid nom --home-dir /data --shell /usr/sbin/nologin nom

# 创建必要目录并设置权限
RUN mkdir -p /data /app && \
    chown -R nom:nom /data /app

WORKDIR /app

# 从构建阶段复制虚拟环境（已安装依赖）
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages

# 复制应用文件
COPY --from=builder /build/src /app/src/
COPY --from=builder /build/config /app/config/
COPY --from=builder /build/templates /app/templates/
COPY --from=builder /build/static /app/static/
COPY --from=builder /build/alembic.ini /app/alembic.ini
COPY --from=builder /build/alembic /app/alembic/
COPY --from=builder /build/pyproject.toml /app/pyproject.toml

# 设置数据目录权限（运行时可写）
RUN chown -R nom:nom /data && \
    chmod -R 755 /data

# 数据卷（C-PKG-14）：持久化数据目录
VOLUME ["/data"]

# 暴露端口（仅容器内监听，对外需反代）
EXPOSE 8080

# 健康检查（C-SEC-08 / 避免 T-02 自锁）：
# 使用 HTTP 探针而非 --check，避免容器健康检查自锁问题
# 注意：容器内需安装 curl（基础镜像 slim 版不含）
RUN apt-get update && apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8080/api/health || exit 1

# 以非 root 用户运行（C-SEC-08）
USER nom

# 入口点
ENTRYPOINT ["python", "-m", "nom"]

# 默认参数：服务模式、严格端口、数据目录、不启动浏览器
CMD ["--no-browser", "--strict-port", "--host", "0.0.0.0", "--port", "8080", "--data-dir", "/data"]
# =============================================================================
# 服务化形态（ADR-0006、D-04）
# =============================================================================
# 同一镜像可启动任一服务；compose 通过 command 覆盖 CMD：
#   docker run --rm -v nom-data:/data nom:0.2.0 \
#     service --name writer --host 0.0.0.0 --port 8090 --data-dir /data
#   docker run --rm -v nom-data:/data nom:0.2.0 \
#     service --name api --host 0.0.0.0 --port 8080 --data-dir /data
# 服务化时仅 nom-api 对外发布端口，其余服务仅在 compose 内部网络可达。