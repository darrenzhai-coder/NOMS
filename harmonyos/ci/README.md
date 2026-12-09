# HarmonyOS CI（H0-06）

本目录只存放**模板与本地执行说明**，不参与仓库级 CI 的自动加载。

> 不要在仓库中直接创建 `.github/workflows/harmony-ci.yml`。合入流水线前必须经业务方确认，
> 再由业务方放入 `.github/workflows/` 或现有流水线系统（本仓库当前不写 `.github/`）。

## 本地执行（三步与 CI 一致）

```bash
# 1) 结构门禁：页面注册、禁用 require、单文件 400 行、ASCII 路径
node scripts/check-structure.js

# 2) Mock 契约自测：先起服务，再跑自测
node mock-server/server.js 8787 &
node mock-server/selftest.js http://127.0.0.1:8787

# 3) 构建 HAP：镜像到 ASCII 目录后调用 hvigor
node scripts/hvigor-run.js assembleHap
```

命令均在 `harmonyos/` 目录下执行。Mock 服务默认端口 8787，自测期望 25 passed / 0 failed；
构建成功后结束 Mock 进程（`Ctrl+C` 或结束对应 PID）。

## CI 落地所需变量

| 变量 | 说明 | 示例 |
|---|---|---|
| `DEVECO_STUDIO_HOME` | DevEco Studio 安装目录；其 `jbr/`、`tools/node/`、`tools/hvigor/`、`sdk/` 由脚本使用 | `D:\DevEco Studio` |
| `NOM_ASCII_DIR` | 构建镜像用的纯 ASCII 工作目录（hvigor 不接受中文路径） | `D:\nom-harmony-work` |

Node 与 JDK 一律使用 DevEco Studio 自带版本（`tools/node`、`jbr`），不单独安装，
避免版本漂移。Runner 需为 self-hosted 且具备已授权的 DevEco Studio SDK 与证书。

## 阶段划分

| 阶段 | 内容 | 失败即阻断 |
|---|---|---|
| `structure` | `node scripts/check-structure.js` | 是 |
| `mock` | 启动 Mock 服务 + `selftest.js` 契约自测 | 是 |
| `build` | `node scripts/hvigor-run.js assembleHap` | 是 |

`mock` 阶段要求 POSIX shell（后台进程 + 轮询 `/api/health`），Windows runner 请改用
`node` 包装脚本或分离的 job。

## 与环境约束的关系

- 构建只用本地产物，不联网拉依赖；CI 中出现 `ohpm install` 需业务方另行批准。
- 流水线产出的 HAP 仅为验收产物，不直接下发生产控制指令。