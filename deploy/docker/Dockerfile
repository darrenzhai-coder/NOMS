# NOM Docker 镜像（C-PKG-14、C-DEP-09）
#
# 构建:
#   docker build -t nom:0.1.0 -f deploy/docker/Dockerfile .
#
# 运行:
#   docker run -d --name nom -p 8080:8080 -v nom-data:/var/lib/nom nom:0.1.0
#
# 构建镜像 digest（C-DEP-09）:
#   docker inspect --format='{{.Id}}' nom:0.1.0

# 阶段 1: 构建环境（glibc ≤2.28）
FROM rockylinux:8 AS builder

# 安装 Python 3.11 与构建依赖
RUN dnf install -y python311 python311-devel python311-pip \
                   gcc gcc-c++ make tar gzip \
                   && dnf clean all

WORKDIR /build

# 复制依赖锁
COPY requirements.lock .

# 创建虚拟环境
RUN python3.11 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 安装依赖（hash 锁）
RUN pip install --upgrade pip && \
    pip install --require-hashes -r requirements.lock

# 复制源码
COPY src/ src/
COPY config/ config/
COPY templates/ templates/
COPY static/ static/
COPY alembic.ini alembic/
COPY pyproject.toml README.md CHANGELOG.md ./

# 安装 NOM
RUN pip install --no-deps .

# 阶段 2: 运行时镜像
FROM rockylinux:8 AS runtime

# 安装运行时依赖
RUN dnf install -y python311 sqlite \
                   && dnf clean all

# 创建非 root 用户（C-SEC-09）
RUN groupadd -r nom && useradd -r -g nom -d /var/lib/nom -s /sbin/nologin nom

# 从构建阶段复制虚拟环境
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 复制应用文件
COPY --from=builder /build/src/ /opt/nom/src/
COPY --from=builder /build/config/ /opt/nom/config/
COPY --from=builder /build/templates/ /opt/nom/templates/
COPY --from=builder /build/static/ /opt/nom/static/
COPY --from=builder /build/alembic.ini /opt/nom/
COPY --from=builder /build/alembic/ /opt/nom/alembic/
COPY --from=builder /build/pyproject.toml /opt/nom/

# 创建目录
RUN mkdir -p /var/lib/nom/{db,ts,backups} /var/log/nom && \
    chown -R nom:nom /var/lib/nom /var/log/nom

# 工作目录
WORKDIR /var/lib/nom

# 数据卷（C-PKG-14）
VOLUME ["/var/lib/nom"]

# 端口
EXPOSE 8080

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -m nom --check --data-dir /var/lib/nom || exit 1

# 以非 root 用户运行（C-SEC-09）
USER nom

# 入口
ENTRYPOINT ["python", "-m", "nom"]
CMD ["--no-browser", "--data-dir", "/var/lib/nom", "--strict-port"]