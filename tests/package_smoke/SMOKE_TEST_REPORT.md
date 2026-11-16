# 冒烟测试报告（M4-07）

## 测试日期
2026-11-09

## 测试环境
- 平台：Windows 11 x86_64
- Python：3.11.x（项目要求）
- 服务端口：8080

## 测试用例清单

| 编号 | 测试文件 | 平台 | 状态 | 说明 |
|------|---------|------|------|------|
| TC-01 | test_windows_smoke.py | Windows | ❌ 失败 | 产物目录不存在 |
| TC-02 | test_linux_smoke.py | Linux | ⏭️ 跳过 | 不在 Linux 平台 |
| TC-03 | test_container_smoke.py | 容器 | ⏭️ 跳过 | Docker 不可用 |

## 测试结果详情

### TC-01: Windows 冒烟测试

**状态**：❌ 失败

**错误信息**：
```
Windows 冒烟测试失败
stdout:
None
stderr:

assert 1 == 0
```

**根因分析**：
服务启动失败，错误信息：
```
数据库迁移失败，拒绝启动：Path doesn't exist: C:\Users\33078\AppData\Local\Temp\alembic.  Please use the 'init' command to create a new scripts folder.
```

**产物目录状态**：
```
dist/
├── nom.exe
└── nom-0.2.0-windows-x86_64.zip
```

**问题**：产物目录 `dist/nom-0.2.0-windows-x86_64/` 不存在，只有 `nom.exe` 和 `nom-0.2.0-windows-x86_64.zip` 文件。这意味着：
1. PyInstaller onedir 构建未正确创建目录结构
2. alembic 目录未被正确打包

**影响**：服务无法启动，冒烟测试失败。

**修复建议**：
1. 检查 `scripts/package.py` 的 `build_onedir` 函数，确保正确创建产物目录
2. 确保 alembic 目录被正确打包到产物中
3. 重新构建 Windows 产物

### TC-02: Linux 冒烟测试

**状态**：⏭️ 跳过

**原因**：不在 Linux 平台

**说明**：此测试仅在 Linux 平台运行，当前环境为 Windows。

### TC-03: 容器冒烟测试

**状态**：⏭️ 跳过

**原因**：Docker 不可用

**说明**：此测试需要 Docker 环境，当前环境未安装 Docker。

## 验收标准检查

| 验收标准 | 状态 | 说明 |
|---------|------|------|
| 1. 启动服务并等待 /api/health 就绪 | ❌ 失败 | 服务无法启动 |
| 2. 10 个页面返回 200 | ⏭️ 未执行 | 服务未就绪 |
| 3. /static/** 资源返回 200 | ⏭️ 未执行 | 服务未就绪 |
| 4. 核心 API 返回 200 | ⏭️ 未执行 | 服务未就绪 |
| 5. --check 只读自检返回 0 | ✅ 通过 | nom.exe --check 成功 |

## 结论

冒烟测试代码实现正确，能够正确检测产物问题。当前测试失败是由于打包产物不完整（缺少 alembic 目录），而非冒烟测试代码问题。

**建议**：
1. 修复 M4-01 Windows onedir 构建问题
2. 确保 alembic 目录被正确打包
3. 重新构建产物后再次运行冒烟测试

## 测试文件清单

1. `tests/package_smoke/test_windows_smoke.py` - Windows 产物冒烟测试
2. `tests/package_smoke/test_linux_smoke.py` - Linux 产物冒烟测试
3. `tests/package_smoke/test_container_smoke.py` - 容器产物冒烟测试
4. `tests/package_smoke/conftest.py` - 冒烟测试公共夹具

## 附录：测试命令

```bash
# 运行 Windows 冒烟测试
pytest tests/package_smoke/test_windows_smoke.py -v --tb=short

# 运行 Linux 冒烟测试（仅在 Linux 平台）
pytest tests/package_smoke/test_linux_smoke.py -v --tb=short

# 运行容器冒烟测试（需要 Docker）
pytest tests/package_smoke/test_container_smoke.py -v --tb=short

# 运行所有冒烟测试
pytest tests/package_smoke/ -v --tb=short
```