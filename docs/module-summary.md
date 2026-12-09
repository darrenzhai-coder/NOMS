# NOM 核电智能运维平台 模块总结文档

> 依据：`# NOM 文档 v1.md`（v1.11）、`AGENTS.md`、`docs/` 目录。本文仅陈述仓库已确认事实，未实测项标注"待确认"。

## 1. 整体技术方案介绍

### 1.1 总体架构
NOM（核电智能运维平台）为离线、单机、单进程部署的核电设备运维辅助决策系统，覆盖"数据接入 → 特征处理 → 状态检测 → 健康评估 → 寿命预测 → 决策支持"链路。系统采用五层结构：接口层（`api/` REST、`pages/` 页面、`static/` 静态产物）→ 应用层（`application/`，用例含 RunDiagnosis、GenerateWarnings、BuildReport、ServeDashboard）→ 领域层（`domain/`，无框架与平台依赖）→ 端口层（`ports/`，DataSource、Clock/Rng/IdGen、ModelRegistry、Repositories、Platform 等）→ 适配层（`adapters/`，Simulated/Replay/LiveSource、SqliteRepos、SklearnModels、ParquetTimeSeriesStore、WinPlatform/LinuxPlatform）。依赖方向单向 `api → application → domain`，`domain/` 禁止 import 框架与平台库；`bootstrap.py` 负责依赖注入、生命周期与启动自检。技术栈为 Python 3.11.x、FastAPI + Uvicorn 单进程、Jinja2 + 预构建静态产物、SQLite（WAL）、Parquet + DuckDB、Alembic、scikit-learn、PyInstaller onedir。

### 1.2 Platform 端口与平台差异收敛
`Platform` 端口定义 15 个方法，是平台差异的唯一入口，Windows 与 Linux 各实现一份，测试用 `FakePlatform` 强制各分支。六处平台差异（路径规范、浏览器打开、文件系统特性、架构、glibc、locale 与容器标识）全部收敛于此端口，业务代码不感知平台。

### 1.3 数据架构
领域模型为四层设备模型 `site → system → equipment → component`，并关联 `sensor`、`fault_mode`、`rule`、`diagnosis`、`warning`、`report`、`maintenance`、`user`、`audit_log`。数据按三层分离：关系库（SQLite，设备/诊断/预警/审计）、时序库（Parquet 文件 + DuckDB）、模型仓库（`registry.json`）。质量位取值域为 `good/suspect/bad/missing/unknown`，不参与特征计算。诊断结论表字段含 `model_version`、`feature_version`、`rule_version`、`data_source`，支持结论回溯。

### 1.4 AI 子系统管线
AI 子系统按 OSA-CBM 六层映射：L1 数据采集、L2 数据处理（特征）、L3 状态检测、L4 健康评估、L5 预测、L6 决策支持。管线为：原始遥测 → 数据质量门（bad 输出"数据不足"）→ 特征计算（window_mean/std/slope/kurtosis/rate）→ 四轨检测（①统计基线阈值+持续/SPC/马氏距离、②无监督 IsolationForest、③监督 GBDT/RF、④可选时序模型需 C-AI-02 门槛）→ 一致性融合与三态判定 → 健康评分（加权可解释）+ RUL（点估计+区间）→ 规则引擎（故障模式/根因/建议）→ 结论 + 判据 + 三态 + 版本信息。模型注册表记录 `active` 版本、`feature_version`、数据集 sha256、指标、审批人、产物清单与 `native_deps`；模型禁止自动上线。

### 1.5 交付形态
同一套源码支持四种运行形态：Windows 桌面（`nom-win-x64.zip`，onedir + 快捷方式，`%APPDATA%\NOM\`）、Linux 桌面（`nom-linux-x64.tar.gz`，XDG 数据目录，`install.sh` + 可选 `.desktop`）、Linux 服务（`nom.service` + `nom-backup.timer` + logrotate + 反代样例，`/var/lib/nom`）、容器（`nom:X.Y.Z` 镜像，非 root，卷 `/data`）。Linux 产物构建基线为 glibc ≤ 2.28（manylinux_2_28 / rockylinux:8），Ubuntu 20.04 仅作运行验证。四种形态各自独立构建、独立冒烟，不交叉替代。

### 1.6 前端架构
前端为单页面应用（SPA），左侧导航栏 + 右侧内容区框架式布局，共 10 个页面；图表统一使用 Chart.js；请求层统一封装超时、AbortController、防重复提交与 `request_id` 透传；每区域四态（空/加载/成功/错误）覆盖；入口为服务端 302 到 `/dashboard`；时间由 UTC 转换，数字与百分比显式指定格式，不依赖浏览器 locale；构建期对 `/static/**` 做大小写精确校验。

## 2. 关键模块介绍

### 2.1 数据接入与质量门
数据接入经 `DataSource` 端口注入，实现包括仿真、回放、文件导入、DCS/第三方仪控、信息系统、人工录入四类外部接入，全部只读、无写/控制通道，凭证不落日志与明文。质量门按五值质量位判定，bad 数据输出"数据不足"而非误报，接入失败降级为文件回放并标注 `data_source` 与原因。

### 2.2 特征计算与版本管理
特征计算输出窗口统计特征（mean/std/slope/kurtosis/rate），每条特征记录携带 `feature_version`；同输入同 `feature_version` 输出一致，版本变更后新记录新版本，旧结论不受影响。特征计算不参与质量位，baseline 由场景 YAML 逐指标给出，不用量程中点。

### 2.3 异常检测
异常检测含四轨：统计基线（阈值 + 持续 / SPC / 马氏距离）、无监督 IsolationForest、监督分类 GBDT/RF、可选时序模型（需 C-AI-02 门槛）。黄金数据集验收注入故障段召回率与正常段误报率，阈值来自配置非硬编码。

### 2.4 健康评分与退化趋势
健康评分为 0–100 综合健康度，加权计算且可解释，输出等级与退化趋势；退化趋势斜率与注入退化速率同号，数据不足返回 `insufficient` 而非 0；权重之和 = 100。

### 2.5 剩余寿命预测（RUL）
RUL 输出点估计与区间；有 run-to-failure 数据时误差与区间覆盖率按配置阈值验收，无全寿命数据时必须返回"不可估计"，不得在界面或报告中宣称精度。

### 2.6 三态融合判定
三态为明确判定、不确定、数据不足。基线与模型一致且置信度 > 0.75 为明确判定；一致但置信度 ∈ [0.45, 0.75] 为不确定；基线与模型不一致为不确定并显式提示分歧；有效测点 < 4 或质量 bad 为数据不足。核心策略为宁可让人复核，不给自相矛盾的确定结论。

### 2.7 规则引擎与预警生成
规则以 YAML 配置表达，字段含 `when`、`fault_hint`、`severity`、`sustain`、`cooldown`、`enabled`，入库携带 `version` 与 `content_sha256` 构成版本链；新增故障模式只加数据不改 `domain/` 代码。预警按 `(equipment_id, type, 未处理)` 去重，连续越限仅 1 条，处理并超 cooldown 后才新增；越权写操作返回 403 并写审计。

### 2.8 诊断结论与可解释性
一键诊断输出结论 + 判据（≥1 条）+ 三态 + 版本信息，同输入两次诊断结果一致；相似历史案例返回 top-N 且含相似度与来源诊断 id，无历史返回空列表而非报错；结论文本可回溯 `model_version` + `feature_version` + `rule_version` + `data_source`。

### 2.9 报告生成与导出
综合报告含元信息页脚（含平台信息）与免责声明；导出 PDF 中文不乱码，导出失败返回 507/500 并附 `request_id`；分析页、报告、设备 360 三处数字一致。

### 2.10 知识库与助手问答
知识库检索完全离线可运行，关键词命中返回条目、无命中返回空；无 LLM 时问答返回模板答案，不依赖外网。

### 2.11 平台自检与健康检查
`--check` 与 `GET /api/health` 共用同一套只读自检实现，检查数据目录（存在/可写/非网络盘）、配置、DB 版本、模型（逐模型加载并跑一次推理）、静态资源（大小写精确匹配）、平台（OS/架构/glibc/只读根/容器）、端口、编码。`--check` 禁止迁移、播种、备份、启动后台任务；服务/容器模式端口被占用时拒绝启动（`--strict-port`），桌面模式才允许漂移。

### 2.12 访问控制、审计与备份恢复
权限矩阵以 YAML 配置表达，查看者/运维员/管理员三角色落到每条受保护路由，矩阵外默认 403；账号支持创建/禁用/软删/改密，禁用或改密后旧会话立即失效。审计日志写入点覆盖认证、用户、预警、配置、导出、备份，`UPDATE`/`DELETE` 在数据库层被拒绝，不可经 API 删除或修改，写队列满返回 503 而非丢记录。备份每日自动 + 迁移前强制，保留 7 份，产物含 manifest 与 sha256，WAL 未合并时仍完整，恢复后校验 Alembic 版本与 registry。

### 2.13 三维视图与大屏集成
厂区三维视图与设备定位为只读，点击设备名称相机平滑聚焦，模型 `equipment_status` 恒为 `unknown` 时不显示实时状态，无任何写/控制入口；大屏以三维模型为背景层叠加浮窗，健康着色含至少 3 种材质发光色，图例含 `unknown`，WebGL 禁用时浮窗信息仍可用，重复进入页面不新增 WebGL 上下文。

## 3. 方案最终达到的效果

### 3.1 测试与质量指标
测试基线（2026-11-16 实测）：`tests/`（除 e2e 与 package_smoke）**1725 passed / 0 failed**，其中 `tests/unit` 1236 passed，M3.6 模块 394 passed，Windows 产物冒烟 1 passed。测试覆盖率目标：整体 ≥ 60%、`domain/` ≥ 85%、`application/` ≥ 70%；单文件行数 ≤ 400；`domain/` 框架与平台耦合为 0。

### 3.2 性能指标
首页聚合接口 P95 ≤ 800 ms（规模基准 2000 台设备 / 20000 测点）；单次诊断耗时 P95 ≤ 1.5 s（单设备 7 测点、30 天窗口）；时序查询（单设备 30 天 7 测点）≤ 1 s；冷启动到可访问 Windows onedir ≤ 8 s、Linux onedir ≤ 5 s、容器 ≤ 10 s（均须实测后固化）；2 并发诊断下 P95 ≤ 3 s 且无 `database is locked`；写队列满返回 429/503 而非超时。

### 3.3 AI 指标
模型注册表登记示例值（文档示例，非实测）：误报率 FAR 0.021、漏报率 MDR 0.08、提前量 lead_time_h 36.5、RUL MAE 210 h、区间覆盖率 0.88。黄金数据集验收阈值（召回率/误报率/健康分下限/RUL 误差/区间覆盖率）均来自配置，不硬编码；无 run-to-failure 数据时 RUL 一律返回"不可估计"。

### 3.4 交付与体积指标
交付体积：Windows/Linux onedir 各 ≤ 340 MB，容器镜像 ≤ 600 MB；glibc 下限声明写入 `BUILD-INFO.txt` 与 README 且与实际构建环境一致（构建基座 glibc ≤ 2.28）；平台覆盖 Windows x64 + Linux x86_64，aarch64 明确不做。

### 3.5 安全与合规指标
写操作鉴权覆盖 100%，审计覆盖 100% 写操作（含真实来源 IP）；会话与 CSRF 属性齐全（HttpOnly/SameSite/Secure-when-TLS），写接口无 token 时 100% 拒绝；网络文件系统检测拒绝启动 100% 覆盖；未捕获异常 100% 落日志 + 统一错误信封；请求 100% 带 `request_id`。GB/T 46129—2025 合规状态：92 条款中 6 条 FAIL（5 条与红线冲突走 E-02/E-05 豁免，1 条需结构重构待 ADR-0006）；功能编号 F 47 条 / 验收项 AC 62 条，全部 F-xxx 至少对应一条 AC-xxx。

### 3.6 成本指标
仓库未提供准确率、预期降低成本等成本类实测数据，该项待确认。