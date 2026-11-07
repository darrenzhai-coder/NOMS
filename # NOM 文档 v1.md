# NOM 文档 v1.5（新增数据分类与存储规则注册）

**v1.5 相对 v1.4 的变更（本次修订）**：为落地 GB/T 46129—2025 6.1.4.2 的"数据分类 + 规定存储规则"，新增 1 个功能编号与 1 条验收项。分类规则以 `config/data-classification.yaml` 为唯一来源，目录经 `GET /api/data-catalog` 只读提供，并由 `scripts/check_data_classification.py` 核验；**非结构化数据落盘（D-05）不在本编号范围**，6.1.4.2 仍不得宣称符合。

| 新增编号 | 功能 | 承载任务 | 对应 AC |
|---|---|---|---|
| F-DATA-04 | 数据分类与存储规则注册 | G10（C-13） | AC-DATA-06 |

> 本项只解决"分类与存储规则可机读、可核验"，不改变质量位口径（沿用 ADR-0007），也不补齐非结构化落盘。

**v1.4 相对 v1.3 的变更（历史）**：为落地 ADR-0007（时序 Parquet 质量位与 schema 版本），新增 1 个功能编号。生成器原属 **M1-06**（`docs/dev-plan.md:281`），因 ADR-0007 所需 `schema.json`、7 列产物与 sidecar 质量文件必须由可复现链路产出，故提前登记；**这不代表 M1 其余能力已完成**。

| 新增编号 | 功能 | 承载任务 | 对应 AC |
|---|---|---|---|
| F-DATA-03 | 仿真数据集生成与清单管理 | M1-06（前置子集） | AC-DATA-05 |

> 本项仅为 M1-06 的前置子集（只生成数据集）。M1 的领域骨架、故障分类法签署、规则引擎、`run_to_failure` 轨迹等仍未完成，不得据此宣称进入 M2。

**v1.3 相对 v1.2 的变更（历史）**：落实 D1 决策，新增 7 个功能编号及其验收项，用于承载 GB/T 46129—2025 第 7 章要求的访问控制、用户生命周期、审计保全、只读数据服务、时间同步、全局监视与多终端能力。**本次为新增产品能力，性质与 v1.2 的"仅消除内部矛盾"不同**。7 项均须先出 ADR 再实现（C-GEN-02）；编号沿用现有域，不新建域。

| 新增编号 | 功能 | 承载任务 | 对应 AC |
|---|---|---|---|
| F-SYS-07 | 访问控制策略与路由级权限校验 | G03 | AC-SYS-05 |
| F-SYS-08 | 用户生命周期管理与会话失效 | G04 | AC-SYS-06 |
| F-SYS-09 | 审计日志采集与不可篡改保全 | G05 | AC-SYS-07 |
| F-DATA-02 | 只读数据服务 API 与契约版本化 | G08 | AC-DATA-04 |
| F-SYS-10 | 时间源配置与偏差自检 | G09 | AC-SYS-08 |
| F-DASH-04 | 全局监视墙（wallboard） | G14 | AC-DASH-04 |
| F-DASH-05 | 多终端视口适配与移动端只读视图 | G19 | AC-DASH-05 |

> 上述 7 项在 v1.3 中只完成"编号与验收定义"，实现状态仍为**未开发**；不得据本文档宣称已实现。

**v1.2 相对 v1.1 的变更（历史）**：只做"消除内部矛盾"，不新增产品能力。修正 15 处一致性问题：①`--check` 明确为只读，不再触发迁移/播种/后台任务；②glibc 2.28 承诺与构建基座对齐；③补齐认证会话设计与接口；④补齐 15 个功能的 AC 覆盖；⑤补齐 `Platform` 端口方法；⑥补齐 CLI 契约 `--backup`；⑦补齐规则版本链；⑧补齐功能↔接口映射；⑨端口严格模式；⑩进程内单写者模型；⑪10 个页面清单；⑫登记散落 TBD；⑬备份范围与 WAL 一致性；⑭RUL 数据前提；⑮v1.0 标注废弃。同时移除文档头的导出残留。

**v1.2 变更摘要**

| 位置 | v1.1 | v1.2 |
|---|---|---|
| TBD-08 | glibc ≥ 2.28（Debian 10 / Ubuntu 20.04 / RHEL 8 级别） | glibc ≥ 2.28（Debian 10 / RHEL 8 / CentOS 7）；**Ubuntu 20.04 为 2.31，不得作为 2.28 基线构建环境** |
| TBD-14~18（新增） | — | Python 版本区间、交付体积上限、台账规模基准、容器 digest、RUL 数据前提 |
| C-ARCH-13 | `Platform` 9 个方法 | 增补 `arch()`、`glibc_version()`、`is_container()`、`is_readonly_root()`、`locale_is_utf8()` |
| C-ARCH-15 | 7 个 CLI 参数 | 增补 `--backup`、`--restore`、`--strict-port` |
| C-ARCH-16 | `--check` 复用启动流程 | **明确只读**：跳过迁移、播种、后台任务 |
| C-ARCH-19/20（新增） | — | 进程内单一写者；服务模式端口不漂移 |
| C-DATA-02 / 4.2 | 要求 `rule_version`，但表无此字段 | `rule.version` + `content_sha256`；`diagnosis`/`warning` 落 `rule_version` |
| C-SEC-10~12（新增） | — | 会话、CSRF、首启口令与锁定策略 |
| C-PKG-17 | 备份仅 `.db` | 备份清单 + WAL 一致性 + 恢复后版本校验 |
| §2.5 / 附录 C | CI 基线 `ubuntu-20.04` | glibc 2.28 构建容器（manylinux_2_28 / rockylinux:8） |
| §6.3 | 缺 auth/用户/数据源/测点接口 | 补齐 14 个接口 |
| §13 | 15 个功能无 AC | 补齐 17 条 AC（含并发与备份） |

**v1.1 相对 v1.0 的变更**：①将"Windows 专用"假设全面平台化；②新增平台基线、交付形态矩阵、Linux 长跑（systemd/容器/日志轮转/备份定时器）、反向代理与 TLS、`Platform` 端口；③新增 14 条约束与 6 条验收用例。**两份文档均为完整可替换版本，不是增量补丁。**

**变更摘要（v1.0 → v1.1）**

| 位置 | v1.0 | v1.1 |
|---|---|---|
| TBD-08 | Win10 单平台 | 平台矩阵 + glibc 基线 + 架构 |
| TBD-13（新增） | — | Linux 交付形态 |
| C-PKG-01 | onedir + 快捷方式 | 分平台交付形态表（Win/Linux 桌面/Linux 服务/容器） |
| C-PKG-02 | 禁止控制台窗口 | 日志落文件；有 TTY 时保留输出（Linux 反之有害） |
| C-PKG-04 | 锁一套工具链 | 按平台分别锁定 |
| C-PKG-07 | 健康检查后开浏览器 | 新增 `--no-browser` + 无显示环境自动禁用 |
| C-DATA-15 | `%APPDATA%` | XDG（桌面）+ `/var/lib` 等（服务） |
| C-DATA-16（新增） | — | 禁止数据目录指向网络文件系统 |
| C-DATA-17（新增） | — | 全链路 UTF-8 显式编码 |
| C-ARCH-13（新增） | — | 平台差异必须经 `Platform` 端口注入 |
| C-SEC-04 | 局域网强制登录 | 增加"绑 0.0.0.0 须强制认证 + 反代 TLS 终止"前置条件 |
| C-FE-01 | 校验资源存在 | 增加**大小写精确匹配**校验 |
| C-TEST-06 | 打包产物冒烟 | 改为**逐平台**产物冒烟，不得只测一平台 |
| C-PKG-10~13（新增） | — | 平台声明 / 禁止跨平台假设 / Linux 禁 UPX / ASCII 文件名 |
| C-DOC-05（新增） | — | 必须提供分平台部署文档 |

---

# 文档一：NOM 开发约束文档（Engineering Constraints & Standards）

| 项 | 内容 |
|---|---|
| 文档编号 | NOM-CONSTRAINT-001 |
| 版本 | **v1.5** |
| 状态 | 待评审 |
| 适用 | 开发、测试、构建、交付人员；CI 流水线 |
| 关系 | 本文是"规矩"；《NOM-FUNCARCH-001 v1.5》是"内容"。二者冲突时以本文为准 |
| v1.5 重点 | 新增 F-DATA-04（数据分类与存储规则注册）及 AC-DATA-06，落实 GB/T 46129—2025 6.1.4.2 的分类与存储规则可机读、可核验；非结构化落盘仍不在范围 |
| v1.4 重点（历史） | 新增 F-DATA-03（仿真数据集生成与清单管理）及 AC-DATA-05，为 ADR-0007 的 schema.json 与 7 列 Parquet 产物提供可复现生成链路 |
| v1.3 重点（历史） | 新增 F-SYS-07~10、F-DATA-02、F-DASH-04~05 及其 AC；访问控制、用户生命周期、审计保全、只读数据服务、时间源、监视墙、多终端 |
| v1.2 重点（历史） | 平台基线（glibc 构建基座）、认证会话、启动自检只读语义、规则版本链、单写者并发模型 |

---

## 0. 待业务方确认项登记（`«TBD»`）

全部 `«TBD»` 必须在 **M0 阶段结束前** 关闭，否则不允许进入 M1。

| 编号 | 待确认项 | 影响面 | 逾期默认取值 |
|---|---|---|---|
| TBD-01 | 产品档位：L1 演示 / L2 试点 / L3 生产 | 架构复杂度、验收标准 | L2 试点 |
| TBD-02 | 是否接真实数据；协议（OPC-UA/Modbus/MQTT/文件导入） | 数据源适配器、质量门 | 文件导入 + 仿真 |
| TBD-03 | 运行环境：单机 / 局域网 C/S / 内网服务器 | 认证、监听、部署形态 | 单机 + 可选局域网 |
| TBD-04 | 是否允许联网（LLM / 依赖下载 / 遥测） | 知识库方案、供应链 | 完全离线 |
| TBD-05 | 台账层级是否含 Site/System/Component | 领域模型 | 含三层 |
| TBD-06 | 故障模式清单权威版本与签署人 | 分类法、模型标签、报告文案 | 领域专家签署的 v1 |
| TBD-07 | 交付形态（Windows / Linux / 两者） | 打包脚本、CI matrix | **Windows + Linux 双产物** |
| TBD-08 | **平台基线**：目标 OS 与版本、CPU 架构、Linux glibc 下限 | 构建 runner、兼容性承诺 | **Win10/11 x64；Linux x86_64 且 glibc ≥ 2.28**（Debian 10 / RHEL 8 / CentOS 7 级别）。**Ubuntu 20.04 的 glibc 为 2.31，只能作为"运行验证"环境，不得作为 2.28 基线的构建环境**；不含 aarch64 |
| TBD-09 | 数据保留期策略 | 存储、清理任务 | 每设备 90 天 且总量 ≤ 5GB |
| TBD-10 | 是否对接 EAM/工单 | 事件模型、扩展点 | 不做，仅预留钩子 |
| TBD-11 | 安全定位声明审定人 | 界面/文档声明 | 用模板文本先落地 |
| TBD-12 | 多语言 | 前端 i18n | 仅中文 |
| **TBD-13** | **Linux 交付形态**：tar.gz / deb / Docker / 组合 | 构建链、部署文档 | **tar.gz(onedir) + systemd 为必须；Docker 镜像强烈建议** |
| **TBD-14** | **Python 版本区间**（`requires-python`） | 依赖锁定、打包解释器、CI 镜像 | **3.11.x**（3.10–3.12 区间内只取 3.11，避免多版本矩阵） |
| **TBD-15** | **交付体积上限** | 打包裁剪、LLM/字体等可选组件决策 | **Windows/Linux onedir 各 ≤ 150 MB；容器镜像 ≤ 600 MB** |
| **TBD-16** | **台账规模基准**（NFR-PERF-01 与索引设计的依据） | 性能验收、索引、分页 | **2000 台设备 / 20000 测点** |
| **TBD-17** | **容器基础镜像 digest** | 供应链锁定（C-DEP-09） | 发布前由 `docker inspect` 获取并填入，禁止浮动 tag（见附录 D） |
| **TBD-18** | **RUL 数据前提**：仿真是否生成"运行至失效"的全寿命轨迹 | F-RUL-01 是否可验收 | **生成至失效的完整轨迹**；若不具备，F-RUL-01 降级为"退化速率/剩余裕度估计"且不得宣称 RUL 精度 |

> TBD-08 与 TBD-13 是 v1.1 新增的关键前置项；TBD-14~18 是 v1.2 补齐的散落待定项（此前散落在正文各处，违反"集中在第 0 章登记"的约定）。**glibc 下限是"这个包能装在哪"的硬承诺**：产物必须在 glibc ≤ 2.28 的环境构建，否则 NFR-PKG-02 的"声明与实际构建环境一致"无法成立。

---

## 1. 约束总则

| 编号 | 约束 | 等级 |
|---|---|---|
| C-GEN-01 | 任何功能实现前必须在架构文档存在对应 `F-xxx`；无编号不开发 | 【必须】 |
| C-GEN-02 | 跨模块结构性变更必须先写 ADR 并通过评审 | 【必须】 |
| C-GEN-03 | 第 0 章 `«TBD»` 未关闭时禁止进入 M1 | 【必须】 |
| C-GEN-04 | 禁止"半成品"：已建模无写入的表、已建页面无接口的功能、被注释掉的大段逻辑 | 【禁止】 |
| C-GEN-05 | 所有对外宣称的能力必须指向可运行的 `AC-xxx` | 【必须】 |
| C-GEN-06 | 禁止把仿真数据、合成标签、未评估模型描述为"已具备预测能力" | 【禁止】 |
| C-GEN-07 | 所有构建产物必须可由 `scripts/package.py` 在干净环境一条命令复现 | 【必须】 |
| **C-GEN-08** | **禁止"一次构建到处运行"的假设**：任一平台产物必须由该平台（或对应容器）的 CI runner 产出 | 【禁止】 |
| **C-GEN-09** | 平台相关行为**必须**收敛到 `Platform` 端口（C-ARCH-13），不得散落 `if sys.platform` / `os.name` 判断于业务代码 | 【禁止】 |

---

## 2. 产品定位与范围约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-SCOPE-01 | 定位为**运维辅助决策系统**，不参与任何安全级保护、联锁、自动停机。声明必须出现在：①登录/关于页 ②报告页脚 ③用户手册首页 | 【必须】 |
| C-SCOPE-02 | 所有结论必须携带"数据源类型"与"模型/规则版本"；仿真结论必须有可见 `模拟数据` 徽标 | 【必须】 |
| C-SCOPE-03 | L1/L2 档禁止对外承诺诊断准确率、RUL 精度等量化指标 | 【禁止】 |
| C-SCOPE-04 | 超出 TBD-01 档位范围的功能一律进 Backlog | 【禁止】 |
| C-SCOPE-05 | 新增设备类别或故障模式若需修改领域层代码，视为架构缺陷，须提 ADR | 【必须】 |
| **C-SCOPE-06** | **禁止宣称"支持 Linux"而未经**约束文档第 16 章校验矩阵与架构文档第 13 章验收清单中平台相关项全部通过（尤其 AC-PKG-01/03/05/06） | 【禁止】 |

---

## 3. 架构约束

### 3.1 分层与依赖方向

```mermaid
flowchart LR
    subgraph L1["接口层 api/ pages/"]
        A1["HTTP 路由 / 页面渲染"]
    end
    subgraph L2["应用层 application/"]
        A2["用例编排"]
    end
    subgraph L3["领域层 domain/"]
        A3["纯逻辑：规则·健康·特征·分类法"]
    end
    subgraph L4["适配层 adapters/"]
        A4["DB·仿真·模型·时钟·ID·平台"]
    end
    A1 --> A2 --> A3
    A4 -.实现端口.-> L3
    A2 -.依赖端口.-> L3
    A1 -.禁止直连.-> A4
```

| 编号 | 约束 | 等级 |
|---|---|---|
| C-ARCH-01 | `domain/` 下禁止 import `fastapi`、`sqlalchemy`、`sklearn`、`jinja2`、`requests`、`platform`、`os`（仅允许抽象路径类型经端口传入） | 【禁止】 |
| C-ARCH-02 | 依赖方向单向：`api → application → domain`；`adapters` 只允许被 `bootstrap.py` 装配 | 【必须】 |
| C-ARCH-03 | 跨层传递必须用 dataclass 或 Pydantic 模型，禁止传裸 dict | 【必须】 |
| C-ARCH-04 | 外部不确定性必须经端口注入：`Clock`、`IdGen`、`Rng`、`DataSource`、`ModelRegistry`、**`Platform`**。业务代码禁止直接调用 `datetime.now()`、`random.*`、`uuid.uuid4()`、`sys.platform`、`os.name`、`xdg-open`/`start` | 【禁止】 |
| C-ARCH-05 | `bootstrap.py` 是唯一允许感知"使用哪个具体实现"的文件 | 【必须】 |
| C-ARCH-06 | 模块间解耦必须经进程内事件总线；用例函数只做编排，不藏副作用 | 【必须】 |
| C-ARCH-07 | 禁止引入 MQ、缓存中间件、服务注册中心等外部进程依赖（L3 另行立项除外） | 【禁止】 |
| C-ARCH-08 | 单文件行数上限 **400 行**（不含注释与空行） | 【必须】 |
| C-ARCH-09 | 模块按 OSA-CBM 六块组织；新增能力必须能明确归属其中一块 | 【必须】 |
| C-ARCH-10 | 运行形态为**单进程 Web 服务 + 浏览器访问**；前后端同源分发 | 【必须】 |
| C-ARCH-11 | 前端构建产物**必须**入库或由 CI 发布；`git clone` 后不得需要 `npm install` 才能运行 | 【禁止】 |
| C-ARCH-12 | 禁止前后端分进程部署为默认方案（L3 + ADR 可作为可选项） | 【禁止】 |
| **C-ARCH-13** | **新增 `Platform` 端口**，**共 15 个方法**：`data_dir()`、`config_dir()`、`log_dir()`、`temp_dir()`、`can_open_browser()`、**`open_browser(url)`**、`is_case_sensitive_fs()`、`is_network_fs(path)`、`supports_desktop_shortcut()`、`os_tag()`、**`arch()`**、**`glibc_version()`**（Windows 返回 `None`；Linux 与容器内返回**运行时** glibc 版本，即基础镜像的 glibc；构建基座的实际值由 `BUILD-INFO.txt` 记录，不通过本方法推断）、**`is_container()`**、**`is_readonly_root()`**、**`locale_is_utf8()`**。Windows 与 Linux 各提供一份实现。**该端口必须可被测试替身替换**（用于强制走"无显示环境""大小写敏感""网络文件系统""glibc 不匹配"分支） | 【必须】 |

> C-ARCH-13 是 v1.1 的核心新增。它的作用是：把 Linux 支持从"在代码里撒 `if` + 改一堆文档"变成"新增一个适配器实现 + 加一个测试替身"。

### 3.2 运行时形态

| 编号 | 约束 | 等级 |
|---|---|---|
| C-ARCH-14 | 服务监听地址默认 `127.0.0.1`；容器内允许 `0.0.0.0`（见 C-SEC-04 前置条件） | 【必须】 |
| C-ARCH-15 | 应用**必须**支持纯 CLI 配置：`--host` `--port` `--data-dir` `--config` `--log-level` `--no-browser` `--check` **`--backup`** **`--restore`** **`--strict-port`**。CLI 优先级高于配置文件。`--backup` 为一次性动作（执行后退出），供 systemd timer / 容器入口 / 桌面惰性触发复用（C-PKG-17）。`--strict-port` 表示端口被占用时**拒绝启动**而非漂移（C-ARCH-20） | 【必须】 |
| C-ARCH-16 | `--check` 模式：执行**只读**启动自检（配置、目录可写性、文件系统类型、DB 版本与待执行迁移数、模型可加载性、静态资源、端口可绑定性、平台与 locale）后退出，返回码 0/非 0。**禁止**在 `--check` 中执行迁移、播种、备份、启动后台任务或写任何业务数据（否则容器健康检查会周期性触发写操作与备份）。**必须**可在无浏览器、无 TTY、无交互环境下运行。正常启动与 `--check` 共用同一套探测实现（C-OBS-07），仅"启动动作"阶段不同 | 【必须】 |
| C-ARCH-17 | 禁止应用自身绑定 80/443 等特权端口；生产环境由反向代理监听低端口 | 【禁止】 |
| C-ARCH-18 | 禁止以 root / Administrator 作为运行用户；必须提供受限系统用户的运行方式 | 【禁止】 |
| **C-ARCH-19** | **并发写模型**：单进程内**必须**只有一条写路径。所有业务写（诊断落库、预警生成/处理、审计、设置、后台巡检/清理/备份）**必须**经同一个进程内写队列（或全局写锁）串行提交，使用短事务；禁止在多线程中各自开启写事务。读可并发。禁止为此引入外部 MQ（C-ARCH-07）。写队列长度与背压策略必须配置化，队列满时写接口返回 429/503 而非阻塞到超时 | 【必须】 |
| **C-ARCH-20** | **端口严格模式**：桌面模式允许端口被占用时自动漂移到下一个可用端口并打印实际地址；**服务/容器模式**（systemd、容器 ENTRYPOINT、或显式 `--strict-port`）**必须**在目标端口不可绑定时拒绝启动并返回非 0。禁止在反代/探针依赖固定端口的场景下自动漂移 | 【必须】 |

---

## 4. 领域建模约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-DOM-01 | 层级必须为 `Site → System → Equipment → Component`，`Sensor` 挂在 Equipment 或 Component 上 | 【必须】 |
| C-DOM-02 | 故障分类法（`FaultMode`）必须是**单一数据源**；训练标签、分类器输出映射、规则判据、知识库索引、报告文案必须全部从中派生 | 【禁止】多处重复书写故障名称 |
| C-DOM-03 | 每条规则必须是数据（YAML），不得硬编码在业务函数中 | 【必须】 |
| C-DOM-04 | 规则必须支持 `sustain`（持续采样点数/时长）与 `cooldown`（去重窗口）；缺失视为不合格 | 【必须】 |
| C-DOM-05 | 所有阈值、系数、目标值（能效目标、年运行小时、电价、碳因子、寿命基准、评分权重）必须来自配置 | 【禁止】代码字面量 |
| C-DOM-06 | 每个指标必须声明单位与量程；存储统一工程单位，展示层换算须有函数与单测 | 【必须】 |
| C-DOM-07 | 时间必须区分 `observed_at` / `ingested_at` / `business_time`；DB 统一存 UTC | 【必须】 |
| C-DOM-08 | "设备停机"与"测点故障"必须可区分（不同状态码），禁止都用 0 或缺测表示 | 【禁止】 |
| C-DOM-09 | 新增故障模式禁止修改 `domain/` 代码；只允许新增分类法数据 + 仿真场景 + 规则条目 | 【禁止】 |
| C-DOM-10 | 领域层每个公开函数必须有 docstring：输入语义与量纲、输出取值范围、失败条件 | 【必须】 |

---

## 5. 数据约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-DATA-01 | 数据必须分三层（原始遥测 / 派生特征 / 结论）；禁止把时序点塞进结论表 JSON | 【禁止】 |
| C-DATA-02 | 派生特征必须带 `feature_version`；结论必须带 `model_version` + `data_source` + `rule_version` | 【必须】 |
| C-DATA-03 | 主键与展示编码分离：内部主键 + 业务编码（`SP-0001`，由序列表生成，永不复用） | 【必须】 |
| C-DATA-04 | 禁止用 `count+1` 或解析字符串 `max+1` 生成编码 | 【禁止】 |
| C-DATA-05 | 业务实体必须软删除（`deleted_at`） | 【必须】 |
| C-DATA-06 | 所有写操作必须写审计；审计表不可删除、不可经 API 修改 | 【必须】 |
| C-DATA-07 | 并发编辑类实体必须有 `version` 乐观锁 | 【必须】 |
| C-DATA-08 | 结构变更必须经 Alembic；禁止用 `create_all` 作为生产建表手段 | 【禁止】 |
| C-DATA-09 | 启动时若 DB 版本高于程序支持版本，必须拒绝启动并提示恢复备份 | 【必须】 |
| C-DATA-10 | 每次迁移前必须自动备份，保留最近 7 份 | 【必须】 |
| C-DATA-11 | SQLite 启用 `journal_mode=WAL` 与 `busy_timeout`；禁止跨请求长事务 | 【必须】 |
| C-DATA-12 | 关键查询路径必须有复合索引 | 【必须】 |
| C-DATA-13 | 原始遥测必须有保留期清理任务，策略来自配置 | 【必须】 |
| C-DATA-14 | 入库前必须经数据质量门（完整性/量程/跳变率/平直卡死/时间戳单调/单位一致）；`bad` 数据禁止进诊断，改为生成"测点异常"预警 | 【必须】 |
| C-DATA-15 | **数据目录按平台规范，禁止写入程序安装目录**：<br/>· Windows 桌面：`%APPDATA%\NOM\`<br/>· Linux 桌面：XDG —— 数据 `~/.local/share/nom/`、配置 `~/.config/nom/`、日志 `~/.local/state/nom/logs/`<br/>· Linux 服务：数据 `/var/lib/nom`、配置 `/etc/nom`、日志 `/var/log/nom`<br/>具体路径由 `Platform.data_dir()` 等提供，业务代码禁止硬编码 | 【禁止】 |
| **C-DATA-16** | **数据目录禁止位于网络文件系统**（NFS/CIFS/SMB/SSHFS 等），WAL 锁语义会失效并可能静默损坏。启动自检必须检测（Linux 读 `/proc/mounts` 或 `stat -f`；Windows 检测 UNC 路径与网络驱动器），命中则**拒绝启动**并提示；无法判定时输出显著告警 | 【禁止】 |
| **C-DATA-17** | 所有文件 I/O 必须显式 `encoding="utf-8"`；启动时强制 UTF-8 模式（`PYTHONUTF8=1` 或等价设置）；禁止依赖系统 locale 决定编码 | 【必须】 |
| **C-DATA-18** | 文件名、目录名、SQLite 路径、Parquet 分区路径**必须**为 ASCII；中文仅允许出现在文件内容与界面 | 【必须】 |
| **C-DATA-19** | 交付物与可执行文件名必须为 ASCII（`nom` / `nom.exe`）；禁止用中文可执行名（在 systemd / shell / tar / CI artifact 路径中易出错） | 【禁止】 |

---

## 6. AI / 模型约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-AI-01 | 必须存在至少一个可解释统计基线（阈值+持续 / SPC / 多变量距离）与 ML 并行；界面须能同时展示二者结论 | 【必须】 |
| C-AI-02 | 深度时序模型上线前置条件：基线评估报告已完成，且新模型在提前量或误报率上有可量化改进 | 【必须】 |
| C-AI-03 | 训练标签必须有物理含义；禁止用与特征无关的随机分布作监督标签 | 【禁止】 |
| C-AI-04 | 模型必须持久化（`models/{version}/` + `registry.json`），启动优先加载；禁止每次启动重训作为生产路径 | 【禁止】 |
| C-AI-05 | 模型必须带版本号；每条结论必须记录所用版本 | 【必须】 |
| C-AI-06 | 模型禁止自动上线；新版须经"新旧对比报告 + 人工审批" | 【禁止】 |
| C-AI-07 | 评估必须报告 FAR、MDR、Lead Time、RUL 的 MAE/RMSE 及区间覆盖率、概率校准度；禁止只报 accuracy | 【禁止】 |
| C-AI-08 | 数据切分必须按设备分组 + 按场景分层；测试集必须含训练集未出现的故障场景 | 【必须】 |
| C-AI-09 | 输出必须三态：明确判定 / 不确定 / 数据不足 | 【禁止】仅两态 |
| C-AI-10 | 每条结论必须给判据（规则编号或贡献度 top-N 特征及方向） | 【必须】 |
| C-AI-11 | 同一输入在相同版本下两次推理结果必须完全一致 | 【必须】 |
| C-AI-12 | LLM 禁止参与故障判定与健康评分；仅可作表述层，且必须有降级路径 | 【禁止】 |
| C-AI-13 | 引入 LLM/embedding 必须评估分发体积；超出 TBD-15 体积上限时改为可选组件 | 【必须】 |
| **C-AI-14** | **模型产物跨平台可移植性**：`joblib`/`pickle` 跨能运行；若模型内含平台相关原生库，必须在产物中声明依赖的本地库清单，并在 CI 中**逐平台**做一次"加载 + 推理契约测试" | 【必须】 |

---

## 7. 接口约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-API-01 | 所有接口必须声明 `response_model` 与 Pydantic 请求模型；禁止手写响应字典拼接 | 【必须】 |
| C-API-02 | 统一信封 `{code, message, data, request_id}`；`code` 使用架构文档 6.2 错误码表 | 【必须】 |
| C-API-03 | 列表接口必须支持 `page`/`page_size`（默认 20，上限 200）并返回 `total` | 【必须】 |
| C-API-04 | 列表接口禁止返回大体积时序数组；时序只由详情接口按时间区间返回 | 【禁止】 |
| C-API-05 | 每个接口必须有 docstring + 至少一组示例请求/响应 | 【必须】 |
| C-API-06 | 前端禁止手写接口字段名；类型须由 OpenAPI 生成或有契约测试 | 【禁止】 |
| C-API-07 | 写操作必须做权限校验与物理边界校验 | 【必须】 |
| C-API-08 | 禁止 GET 接口产生持久化副作用 | 【禁止】 |
| C-API-09 | 大屏必须提供聚合接口或允许前端并发；禁止串行瀑布请求 | 【必须】 |
| C-API-10 | 长耗时接口必须 `run_in_threadpool`/异步执行并受并发信号量限制 | 【必须】 |
| **C-API-11** | 反向代理部署时，应用必须能正确读取 `X-Forwarded-For` / `X-Forwarded-Proto` / `X-Request-ID`（由配置开关控制，默认关闭以免被误用），且审计日志记录真实来源 IP | 【必须】 |

---

## 8. 前端约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-FE-01 | 所有 `/static/**` 引用必须在仓库中存在；构建期必须有硬校验脚本，缺失则**构建失败**。校验**必须包含大小写精确匹配**，且**必须在区分大小写的文件系统上执行**（Linux runner 天然满足），防止 Windows 上可跑、Linux 上 404 | 【必须】 |
| C-FE-02 | `vendor/` 必须记录来源 URL、版本、sha256 | 【必须】 |
| C-FE-03 | 禁止 `<meta http-equiv="refresh">` 跳转；入口跳转必须由服务端 301/302/307 完成 | 【禁止】 |
| C-FE-04 | 每个数据区域必须实现四态：加载 / 空 / 错误 / 无权限 | 【必须】 |
| C-FE-05 | 结论展示必须用统一卡片范式：结论 → 置信度/不确定 → 判据 → 建议 → 相似案例 → 操作 | 【必须】 |
| C-FE-06 | 图表必须在卸载时 `dispose()`；创建必须经统一工厂 | 【必须】 |
| C-FE-07 | 状态编码必须三重冗余：颜色 + 图标/形状 + 文案 | 【必须】 |
| C-FE-08 | 禁止硬编码单位与精度；须来自指标元数据或配置 | 【禁止】 |
| C-FE-09 | 所有异步请求必须经统一层（超时、重试策略、Toast、`AbortController`、防重复提交） | 【必须】 |
| C-FE-10 | 模拟数据结论必须有可见徽标 | 【必须】 |
| C-FE-11 | 表单控件必须有 `label` 与可聚焦态；对比度达 WCAG AA | 【必须】 |
| C-FE-12 | 大屏最小支持分辨率依 TBD-08；低于该分辨率降级为纵向布局 | 【必须】 |
| **C-FE-13** | 前端必须满足"无本地时区/无本地 locale 假设"：时间显示由服务端 UTC + 前端时区转换；数字与百分比格式化不得依赖浏览器 locale（显式指定） | 【必须】 |

---

## 9. 代码规范

| 编号 | 约束 | 等级 |
|---|---|---|
| C-CODE-01 | 统一 `ruff format` + `ruff check`，CI 失败即阻断 | 【必须】 |
| C-CODE-02 | `domain/`、`application/` 公开函数必须有完整类型注解；`mypy` 对 `domain/` 严格通过 | 【必须】 |
| C-CODE-03 | 禁止裸 `print`；统一 `logging` + JSON 结构化输出 | 【禁止】 |
| C-CODE-04 | 禁止裸 `except:` / `except Exception: pass` | 【禁止】 |
| C-CODE-05 | 禁止魔法数字 | 【禁止】 |
| C-CODE-06 | 命名规范：`snake_case` / `PascalCase` / `UPPER_SNAKE`；中文仅出现在面向用户字符串与注释 | 【必须】 |
| C-CODE-07 | 公开方法必须写明返回含义；涉及单位/量纲必须写明单位 | 【必须】 |
| C-CODE-08 | TODO 必须带负责人与功能编号 | 【必须】 |
| C-CODE-09 | 禁止提交大段注释掉的代码 | 【禁止】 |
| C-CODE-10 | 禁止 `0.0.0.0` 作为默认监听地址（容器模式例外，见 C-SEC-04） | 【禁止】 |
| **C-CODE-11** | **禁止在业务代码中做平台分支**（`if sys.platform`/`os.name`/`webbrowser`/`subprocess` 调 `start`/`xdg-open`）；一律经 `Platform` 端口 | 【禁止】 |
| **C-CODE-12** | 路径操作必须用 `pathlib.Path`；禁止字符串拼接路径分隔符（`"\\"` 或 `"/"`）；禁止假设路径分隔符与盘符 | 【禁止】 |
| **C-CODE-13** | 删除文件/目录必须用带安全检查的封装（解析后校验位于允许根目录内），禁止对拼接出的路径直接 `rmtree` | 【禁止】 |

---

## 10. 测试约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-TEST-01 | 六层测试必须齐备：单元 / 组件 / 契约 / 黄金数据集 / E2E / 打包产物冒烟 | 【必须】 |
| C-TEST-02 | 覆盖率门槛：整体 ≥ 60%，`domain/` ≥ 85%，`application/` ≥ 70% | 【必须】 |
| C-TEST-03 | `domain/` 测试不依赖 DB、不启动服务、不加载模型 | 【必须】 |
| C-TEST-04 | 黄金数据集回归必须存在：固定数据集 → 固定结论区间断言 | 【必须】 |
| C-TEST-05 | 测试数据禁止依赖运行时随机数；必须用 `ReplaySource` + 固定种子 | 【禁止】 |
| C-TEST-06 | **打包产物冒烟必须在每个目标平台各自执行**（Windows runner 测 Windows 产物、Linux runner 测 Linux 产物、容器镜像测容器形态）。内容：启动 → 10 个页面 200 → 全部 `/static/**` 200（大小写敏感环境下）→ 核心 API 200 → `--check` 通过。**禁止**以"在一平台上通过"代表全部 | 【必须】 |
| C-TEST-07 | 每个 `F-xxx` 至少对应一个 `AC-xxx`，且可自动化或脚本化 | 【必须】 |
| C-TEST-08 | 缺陷修复必须附带回归用例 | 【必须】 |
| C-TEST-09 | 禁止为通过测试而放宽断言阈值 | 【禁止】 |
| **C-TEST-10** | **`Platform` 替身测试必须存在**：强制 `can_open_browser()=False`、`is_case_sensitive_fs()=True`、`is_network_fs()=True`、`data_dir()` 指向只读目录、`glibc_version()` 低于声明下限、`is_readonly_root()=True`、`locale_is_utf8()=False` 等分支，验证行为符合预期（不尝试开浏览器、大小写校验生效、拒绝启动或显著告警、给出可操作提示、强制 UTF-8） | 【必须】 |
| **C-TEST-11** | 必须在 `LANG=C` / `LC_ALL=C` 且无 `$DISPLAY` 的环境下跑一次组件级测试（验证 UTF-8 与无头行为），CI 中作为独立 job | 【必须】 |

---

## 11. 交付与打包约束

### 11.1 分平台交付形态（C-PKG-01 修订）

| 目标 | 产物 | 启动方式 | 必备附加物 |
|---|---|---|---|
| Windows 桌面 | `nom-win-x64-vX.Y.Z.zip`（onedir） | `nom.exe` + 快捷方式（`.lnk`） | 安装说明、`%APPDATA%` 说明 |
| Linux 桌面 | `nom-linux-x64-vX.Y.Z.tar.gz`（onedir） | `nom` 可执行 + `install.sh`（可选 `.desktop`） | systemd **user** unit 或桌面自启、XDG 说明 |
| **Linux 服务（必须）** | `nom-linux-x64-vX.Y.Z.tar.gz`（onedir，同包可复用） | systemd **system** unit | `nom.service` + `nom-backup.timer` + `logrotate` 配置 + 部署文档 |
| 容器（强烈建议） | `nom:X.Y.Z` 镜像（多阶段、非 root、`VOLUME /data`） | `docker run` / compose | compose 示例、卷挂载与网络说明 |

### 11.2 打包约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-PKG-01 | 按 11.1 表执行；`onefile` 仅在明确要求时作为附加产物 | 【必须】 |
| C-PKG-02 | 日志必须落文件（滚动）。Windows 打包 `console=False`；**Linux 禁止隐藏标准输出**——有 TTY 时保留 stdout/stderr，服务模式交由 journald 或文件 | 【必须】 |
| C-PKG-03 | 必须做依赖裁剪并记录裁剪前后体积对比；禁止无差别 `collect_all` | 【必须】 |
| C-PKG-04 | **按平台分别锁定**构建工具链（Python / PyInstaller / UPX / 基础镜像 digest），并在 README 分平台写明。不同 OS 的锁不可互相替代 | 【必须】 |
| C-PKG-05 | 打包脚本必须在 CI 中与源码测试共用同一套资源清单校验 | 【必须】 |
| C-PKG-06 | 首启必须完成：数据目录可写性、文件系统类型、端口占用、配置初始化、DB 迁移、可选播种 | 【必须】 |
| C-PKG-07 | 打开浏览器必须在健康检查通过后（禁止固定 `sleep`）。必须提供 `--no-browser`；当 `Platform.can_open_browser()` 为假（无 `$DISPLAY`/`$WAYLAND_DISPLAY`、容器内、SSH 会话）时**必须自动禁用**且不报错 | 【必须】 |
| C-PKG-08 | 升级必须含迁移脚本与自动备份；降级必须有明确提示 | 【必须】 |
| C-PKG-09 | 禁止把密钥、口令、凭据以明文打包进产物 | 【禁止】 |
| **C-PKG-10** | **每个交付包必须声明**：目标 OS 与版本区间、CPU 架构、Linux glibc 下限、依赖的系统库（如 `libgomp1`、`libstdc++`）、是否含 UPX。声明写入包内 `BUILD-INFO.txt` 与 README | 【必须】 |
| **C-PKG-11** | 禁止假设跨平台产物的可执行性；`glibc` 前向兼容（老系统构建、新系统运行）为默认策略，在较老基线发行版上构建 | 【禁止】 |
| **C-PKG-12** | **Linux 构建禁用 UPX**（易触发安全软件误判、ELF 处理不稳）；Windows 可选 | 【禁止】 |
| **C-PKG-13** | 交付物与可执行文件名必须 ASCII；中文名仅出现在 `.desktop` 的 `Name=` 与关于页 | 【禁止】 |
| **C-PKG-14** | 必须提供容器镜像（若 TBD-13 判定需要）：多阶段构建、以非 root 用户运行、数据目录为卷、基础镜像版本锁定为 digest | 【必须】 |
| **C-PKG-15** | 服务模式必须提供 systemd unit，含：`Type=simple`、`Restart=on-failure`、专用用户、`Environment=PYTHONUTF8=1/WORKDIR/LANG`、`ProtectSystem=strict`、显式 `ReadWritePaths`、日志去向 | 【必须】 |
| **C-PKG-16** | 日志必须有轮转策略（journald 或 `logrotate`），并设定单文件上限与保留数量；禁止无界增长 | 【必须】 |
| **C-PKG-17** | 必须有自动备份的**触发者**（Windows：启动时惰性触发；Linux 服务：`systemd timer`；容器：入口脚本或外部 cron），策略与 C-DATA-10 一致 | 【必须】 |

---

## 12. 可观测性约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-OBS-01 | 每个请求必须有 `request_id` 并贯穿日志（含来自 `X-Request-ID` 的透传） | 【必须】 |
| C-OBS-02 | 必须提供 `GET /api/health`，返回 `db`/`models`/`assets`/`disk_space`/`fs_type`/`version` 各子项 | 【必须】 |
| C-OBS-03 | 必须提供轻量 `/metrics`（Prometheus 文本格式） | 【必须】 |
| C-OBS-04 | 慢查询（>200ms）必须记录；未捕获异常必须有全局处理器并转储 | 【必须】 |
| C-OBS-05 | 启动必须打印一行摘要：版本 / 平台标签 / 数据目录 / 模型版本 / 监听地址 / 各阶段耗时 | 【必须】 |
| C-OBS-06 | 离线环境禁止向外部上报任何遥测/错误数据 | 【禁止】 |
| **C-OBS-07** | `--check` 与 `/api/health` 必须使用**同一套自检实现**，避免两处判定不一致 | 【必须】 |

---

## 13. 依赖与供应链约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-DEP-01 | 锁定 Python 版本区间（`requires-python`），README 分平台写明打包解释器版本 | 【必须】 |
| C-DEP-02 | 提供 `requirements.lock`（含 hash）用于可复现安装 | 【必须】 |
| C-DEP-03 | 运行时依赖锁定精确版本；开发依赖分离到 `dev` 组 | 【必须】 |
| C-DEP-04 | 移除依赖必须经"打包 + 全功能回归"验证，禁止仅凭 grep 未命中就删 | 【禁止】 |
| C-DEP-05 | CI 必须执行 `pip-audit`；高危未处置须登记例外与期限 | 【必须】 |
| C-DEP-06 | 新增依赖必须说明：用途、许可证、体积影响、是否可用标准库/已有依赖替代 | 【必须】 |
| C-DEP-07 | 禁止引入需外部服务或联网的运行时依赖（TBD-04 例外） | 【禁止】 |
| **C-DEP-08** | 依赖必须核对是否有目标平台的 wheel/sdist；纯 Python 依赖优先，需编译的依赖必须确认有无 manylinux wheel，否则必须在 CI 中准备构建工具链并记录 | 【必须】 |
| **C-DEP-09** | 容器基础镜像必须以 digest 固定；禁止使用浮动 tag（`latest`、`3.12-slim` 不带 digest） | 【禁止】 |

---

## 14. 安全约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-SEC-01 | 内置账号与三角色：查看者 / 运维员 / 管理员；写操作必须鉴权 | 【必须】 |
| C-SEC-02 | 密码使用 argon2/bcrypt 哈希；首启强制改默认密码 | 【必须】 |
| C-SEC-03 | CORS 默认仅允许自身 origin；禁止 `allow_origins=["*"]` 进生产 | 【禁止】 |
| C-SEC-04 | **监听地址规则**：<br/>· 桌面模式：`127.0.0.1`，可关闭认证<br/>· 服务/局域网模式：允许 `0.0.0.0`，但**前置条件**为 ①强制认证 ②置于反向代理之后并由代理完成 TLS 终止 ③审计记录真实来源 IP。三项缺一不可，且启动自检必须在"绑非回环 + 认证关闭"时**拒绝启动** | 【必须】 |
| C-SEC-05 | 文件上传（若启用）必须限制类型/大小并落沙箱目录；禁止按用户输入拼接路径 | 【必须】 |
| C-SEC-06 | 审计必须覆盖全部写操作，且不可经 API 删除或修改 | 【必须】 |
| C-SEC-07 | 接入现场网络必须提供网络分区与隔离建议（参照 IEC 62443 分区与管道思路，合规性另行评估） | 【必须】 |
| **C-SEC-08** | 容器镜像禁止以 root 运行；必须设置 `USER`、只读根文件系统（可写部分仅挂载卷与 `/tmp` 临时目录） | 【禁止】 |
| **C-SEC-09** | 反向代理配置样例必须包含：TLS 仅允许 1.2+、HSTS、隐藏 `Server` 头、限制请求体大小、透传 `X-Forwarded-*` 与 `X-Request-ID` | 【必须】 |
| **C-SEC-10** | **会话机制**：默认采用服务端会话 + `HttpOnly` / `Secure`（启用 TLS 时）/ `SameSite=Lax` Cookie；会话 ID 随机源不少于 128 bit，服务端可主动失效；超时来自配置（默认 60 分钟）。**禁止**把角色/权限放在客户端可读的 Cookie 或 `localStorage`。改用 Token 方案须提 ADR | 【必须】 |
| **C-SEC-11** | **CSRF**：基于 Cookie 的写接口**必须**校验 CSRF token（同步令牌或双提交），登录接口同样校验；`SameSite` 不得作为唯一防护。跨源写请求一律拒绝 | 【必须】 |
| **C-SEC-12** | **首启口令与锁定**：首次启动**必须**生成随机管理员口令（不得写入日志），经控制台或首启页面一次性展示，并强制首次登录改密；连续 5 次失败锁定 15 分钟（可配置）；**禁止**内置固定默认口令或口令哈希进仓库 | 【禁止】 |

---

## 15. 文档与流程约束

| 编号 | 约束 | 等级 |
|---|---|---|
| C-DOC-01 | 必须提供：README、CHANGELOG、ADR、数据字典、术语表、故障模式库、用户手册、演示脚本、验收清单 | 【必须】 |
| C-DOC-02 | 新增/修改字段、接口、配置项必须同步更新数据字典与 API 文档 | 【必须】 |
| C-DOC-03 | 每个里程碑必须更新 CHANGELOG 并附"已知限制" | 【必须】 |
| C-DOC-04 | 禁止在文档中写入未经代码或验收用例支撑的能力描述 | 【禁止】 |
| **C-DOC-05** | **必须提供分平台部署文档**，至少覆盖：Windows 桌面安装、Linux 桌面安装、Linux 服务部署（systemd + 反向代理 + 日志 + 备份）、容器部署、卸载与数据清理、故障排查（端口占用 / 权限 / 大小写 / 网络文件系统 / glibc 不匹配的具体症状与处置） | 【必须】 |
| C-PROC-01 | MR 必须：关联 `F-xxx`、通过 CI、有评审人、说明对架构文档的影响 | 【必须】 |
| C-PROC-02 | DoD：代码 + 测试 + 文档 + 验收用例 + 无新增 TODO + 无警告 | 【必须】 |
| C-PROC-03 | 里程碑评审必须逐项核对第 16 章机器可校验项 | 【必须】 |
| **C-PROC-04** | 平台相关改动必须**同时**在三类环境验证：Windows runner、Linux runner（区分大小写）、无头 `LANG=C` 环境 | 【必须】 |

---

## 16. 约束校验矩阵

| 约束编号 | 校验方式 | 执行时机 |
|---|---|---|
| C-ARCH-01 | `import-linter` / 脚本扫描 `domain/` 的 import（含 `sys`/`os`/`platform`） | CI |
| C-ARCH-08 | 行数统计脚本 | CI |
| C-ARCH-13 / C-CODE-11 | grep 业务代码中的 `sys.platform`、`os.name`、`webbrowser`、`xdg-open`、`start """` | CI |
| C-ARCH-15/16 | `nom --check` 在无头环境返回 0，且**不产生任何写操作**（对比执行前后数据目录文件数与备份数量） | CI（Linux） |
| C-ARCH-19 | 并发诊断压测：N 并发下无 `database is locked`，写队列背压在队列满时返回 429/503 | CI |
| C-ARCH-20 | 占用目标端口后以 `--strict-port` 启动 → 非 0 退出；桌面模式 → 漂移并打印新地址 | CI |
| C-SEC-10/11/12 | 会话 Cookie 属性、CSRF 拒绝路径、首启强制改密、失败锁定 | CI（契约测试） |
| C-DATA-03/04 | 单测：删除中间记录后新增编码 | CI |
| C-DATA-08 | 检查非测试路径无 `create_all` | CI |
| C-DATA-15/18/19 | grep 硬编码路径分隔符、非 ASCII 文件名、`%APPDATA%` 字面量 | CI |
| C-DATA-16 | 单测：`Platform` 替身返回网络文件系统 → 拒绝启动 | CI |
| C-DATA-17 | 在 `LANG=C` 下跑组件测试（C-TEST-11） | CI（独立 job） |
| C-DOM-05 | 魔法数字白名单校验 | CI + 评审 |
| C-AI-03 | 训练元数据校验（标签生成方式必须登记） | 评审 |
| C-AI-05/11/14 | 单测 + 逐平台加载与推理契约测试 | CI（每平台） |
| C-API-01/03 | OpenAPI schema 非空 + 分页契约测试 | CI |
| **C-FE-01** | 静态资源硬校验（**含大小写精确匹配，在 Linux runner 执行**） | CI（阻断） |
| C-FE-03 | grep `<meta http-equiv="refresh"` | CI |
| C-TEST-02 | coverage 阈值 | CI |
| C-TEST-06 | 逐平台产物冒烟 matrix job | 发布流水线 |
| C-TEST-10 | `Platform` 替身分支测试 | CI |
| C-PKG-02 | Windows 检查 `console=False`；Linux 检查未重定向 stdout | CI |
| C-PKG-04/10 | `BUILD-INFO.txt` 存在性与字段完整性校验 | CI |
| C-PKG-12 | 检查 Linux 构建未启用 UPX | CI |
| C-PKG-15/16/17 | 检查 `deploy/systemd/*.service`、`logrotate.d/nom`、timer 文件存在且语法有效（`systemd-analyze verify`） | CI（Linux） |
| C-PKG-14 / C-SEC-08 | 检查 Dockerfile 含 `USER`、非 `latest` 的 digest、`VOLUME` | CI |
| C-SEC-03/04 | 检查 CORS 配置与监听地址/认证组合 | CI |
| C-DOC-01/05 | 文件存在性检查（含分平台部署文档） | CI |
| C-SCOPE-01 | 三处声明存在性检查 | 评审 + 脚本 |
| C-GEN-04 | 人工评审 + 悬空表/悬空页面清单核对 | 里程碑评审 |
| C-AI-01/02/07 | 评估报告审阅 | 里程碑评审 |

---

## 17. 已知例外与豁免流程

1. 违反【必须】/【禁止】的实现必须在 MR 中声明：条目编号、原因、影响、补救计划、豁免期限。
2. 由技术负责人批准，记录于 `docs/exceptions.md`，并在架构文档风险章引用。
3. 豁免不得跨两个里程碑。逾期未补救视为阻塞项。
4. **平台兼容性与安全基线相关约束不得豁免**：C-PKG-10/11、C-DATA-16、C-FE-01、C-ARCH-16（`--check` 只读）、C-ARCH-20（严格端口）、C-SEC-10/11/12——它们直接对应"装上去不能跑"或"能跑但不安全"的交付事故。

---

# 文档二：NOM 功能及架构文档（Functional & Architecture Specification）

| 项 | 内容 |
|---|---|
| 文档编号 | NOM-FUNCARCH-001 |
| 版本 | **v1.5** |
| 状态 | 待评审 |
| 配套 | NOM-CONSTRAINT-001 v1.5 |
| 约束关系 | 本文描述结构与功能；实现必须同时满足约束文档，冲突以约束文档为准 |
| v1.5 重点 | 新增 F-DATA-04 及 AC-DATA-06，功能总表由 37 条增至 38 条；分类与存储规则可机读、可核验，不含非结构化落盘 |
| v1.4 重点（历史） | 新增 F-DATA-03 及 AC-DATA-05，功能总表由 36 条增至 37 条；只生成数据集，不含 M1 其余能力 |
| v1.3 重点（历史） | 新增 F-SYS-07~10、F-DATA-02、F-DASH-04~05 及 7 条 AC，功能总表由 29 条增至 36 条 |
| v1.2 重点（历史） | 平台基线（glibc 构建基座）、认证会话、启动自检只读语义、规则版本链、单写者并发模型、AC 覆盖闭合 |

---

## 1. 概述

### 1.1 项目定位

NOM 是一款面向核电站关键设备与备件的**离线可用的运维辅助决策系统**，覆盖"数据接入 → 特征处理 → 状态检测 → 健康评估 → 寿命预测 → 决策支持"完整链路，输出可解释的诊断结论、分级预警、节能分析与运维报告。**同一套源码支持 Windows 桌面与 Linux（桌面/服务/容器）三种运行形态**（见 2.5）。

### 1.2 产品档位

按 `TBD-01` 默认 **L2 试点**。

| 能力 | L1 演示 | L2 试点（默认） | L3 生产 |
|---|---|---|---|
| 数据源 | 仿真 | 仿真 + 文件导入/回放 | 实时接入 + 质量门 |
| 模型 | 不承诺精度 | 有评估报告与版本管理 | 混合模型 + 漂移监控 + 回滚 |
| 认证 | 可关闭 | 内置账号与三角色 | 对接企业身份源 |
| 交付 | 免安装目录 | 分平台产物 + 手册 | 多组件 + 运维手册 |
| 报告 | 模板 | 模板 + 导出 PDF | 审批流 + 归档 |

### 1.3 目标用户与核心诉求

| 角色 | 诉求 | 主要入口 |
|---|---|---|
| 值班运维员 | 5 分钟内知道"今天最该看哪几台" | 首页、预警待办、设备 360 |
| 专业工程师 | "结论 + 判据 + 建议 + 相似历史" | 设备 360、诊断详情 |
| 管理者 | 一页纸健康与节能趋势，可导出 | 分析、报告 |
| 系统管理员 | 台账、阈值规则、账号权限、备份 | 设置、审计、自检页 |

### 1.4 非目标（本期不做）

多租户；集群与高可用；参与安全级保护动作；自动在线学习与模型自动上线；EAM 双向同步；移动端原生 App；多语言；**aarch64 架构（除非 TBD-08 变更）**。

### 1.5 术语表

| 术语 | 缩写 | 释义 |
|---|---|---|
| 主冷却剂泵 | RCP | 一回路冷却剂循环主泵 |
| 蒸汽发生器 | SG | 一二回路换热设备 |
| 控制棒驱动机构 | CRDM | 控制棒驱动装置 |
| 稳压器 | PZR | 一回路压力调节设备 |
| 剩余使用寿命 | RUL | 从当前到失效的预计运行时长 |
| 健康评分 | Health Score | 0–100 综合健康度 |
| 故障模式 | Fault Mode | 标准化失效模式条目 |
| 提前量 | Lead Time | 首次正确报警到故障确认的时间差 |
| 误报率 / 漏报率 | FAR / MDR | 见约束 C-AI-07 |
| XDG | — | Linux 桌面基础目录规范（`~/.local/share` 等） |
| glibc 下限 | — | 产物可运行的最低 C 库版本，决定兼容的发行版范围 |
| OSA-CBM | — | 状态监测与诊断六层参考模型（仅作设计参照） |

---

## 2. 系统总览

### 2.1 上下文图

```mermaid
flowchart LR
    U1["值班运维员"] --> SYS
    U2["专业工程师"] --> SYS
    U3["管理者"] --> SYS
    U4["系统管理员"] --> SYS
    U5["外部系统/浏览器"] -.经反向代理 TLS.-> SYS
    SYS["NOM 核电设备智能运维平台<br/>单进程 Web 应用"]
    SYS --> D1[("本地 DB<br/>SQLite")]
    SYS --> D2["本地时序<br/>Parquet + DuckDB"]
    SYS --> D3["模型仓库<br/>registry.json"]
    SYS --> D4["配置与规则<br/>config/*.yaml"]
    SYS -.可选.-> D5["现场数据源<br/>OPC-UA / 文件导入"]
```

### 2.2 OSA-CBM 六层映射

| 层 | 名称 | 模块 | 产出 |
|---|---|---|---|
| L1 | 数据采集 | `adapters/simulated.py`、`replay.py`、`live_*.py` | 对齐后的多测点时序 |
| L2 | 数据处理 | `features/` | 窗口统计特征（带版本） |
| L3 | 状态检测 | `domain/detection/` | 异常标记 + 各维偏离度 |
| L4 | 健康评估 | `domain/health/` | 健康分 + 等级 + 退化趋势 |
| L5 | 预测 | `domain/prognostics/` | RUL 点估计 + 区间 |
| L6 | 决策支持 | `domain/rules/`、`decision/` | 预警 + 根因 + 建议 + 报告 |

### 2.3 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 语言 | Python **3.11.x**（TBD-14） | 锁定 `requires-python`（C-DEP-01），打包解释器同版本 |
| Web | FastAPI + Uvicorn | 单进程 |
| 模板/前端 | Jinja2 + 预构建前端产物 | 产物静态化（C-ARCH-11） |
| 关系库 | SQLite（WAL） | 单机默认，须本地文件系统（C-DATA-16） |
| 时序 | Parquet 文件 + DuckDB | 分析型查询友好 |
| 迁移 | Alembic | C-DATA-08 |
| ML | scikit-learn（基线）+ 可选深度模型 | 第 7 章 |
| 配置 | YAML + 环境变量 + CLI 覆盖 | C-ARCH-15 |
| **打包** | **PyInstaller onedir（Windows / Linux 各一次），可选容器镜像** | **C-PKG-01/11；不支持交叉编译** |
| **服务托管** | **Windows：快捷方式/服务；Linux：systemd（system/user）；容器：镜像 ENTRYPOINT** | C-PKG-15 |
| **日志** | **文件滚动 + 结构化；Linux 服务可交 journald** | C-PKG-16 |

### 2.4 架构分层

```mermaid
flowchart TB
    subgraph IF["接口层"]
        API["api/ REST"]
        PAGE["pages/ 页面"]
        STATIC["static/ 产物"]
    end
    subgraph APP["应用层 application/"]
        UC1["RunDiagnosis"]
        UC2["GenerateWarnings"]
        UC3["BuildReport"]
        UC4["ServeDashboard"]
    end
    subgraph DOM["领域层 domain/（无框架/无平台依赖）"]
        D1["fault_taxonomy"] 
        D2["rules"]
        D3["detection"]
        D4["health"]
        D5["prognostics"]
        D6["units"]
    end
    subgraph PORT["端口 ports/"]
        P1["DataSource"]
        P2["Clock / Rng / IdGen"]
        P3["ModelRegistry"]
        P4["Repositories"]
        P5["EventBus"]
        P6["Platform ← v1.1 新增"]
    end
    subgraph ADP["适配层 adapters/"]
        A1["Simulated/Replay/LiveSource"]
        A2["SqliteRepos"]
        A3["SklearnModels"]
        A4["ParquetTimeSeriesStore"]
        A5["WinPlatform / LinuxPlatform ← v1.1 新增"]
    end
    subgraph BOOT["bootstrap.py"]
        B1["依赖注入 · 生命周期 · 启动自检"]
    end
    IF --> APP --> DOM
    APP --> PORT
    BOOT --> ADP
    ADP -.实现.-> PORT
    ADP --> DOM
```

**`Platform` 端口接口（v1.1 核心新增）**

```python
class Platform(Protocol):
    """平台差异的唯一入口：Windows 与 Linux 各实现一份。"""
    def os_tag(self) -> str: ...                      # "windows" | "linux"
    def arch(self) -> str: ...                        # "x86_64" | "arm64"
    def glibc_version(self) -> str | None: ...        # Linux 返回 "2.28"；Windows/容器内从镜像推断
    def is_container(self) -> bool: ...               # /.dockerenv、cgroup
    def is_readonly_root(self) -> bool: ...           # 只读根检测（容器加固场景）
    def locale_is_utf8(self) -> bool: ...             # 当前 locale 是否 UTF-8 可用
    def data_dir(self) -> Path: ...                   # XDG / %APPDATA% / /var/lib
    def config_dir(self) -> Path: ...
    def log_dir(self) -> Path: ...
    def temp_dir(self) -> Path: ...
    def can_open_browser(self) -> bool: ...           # 检测 $DISPLAY/$WAYLAND_DISPLAY/容器/SSH
    def open_browser(self, url: str) -> None: ...
    def is_case_sensitive_fs(self) -> bool: ...
    def is_network_fs(self, path: Path) -> bool: ...  # /proc/mounts、UNC、网络驱动器
    def supports_desktop_shortcut(self) -> bool: ...
```

> 六处平台差异（路径规范 / 浏览器打开 / 文件系统特性 / 架构 / glibc / locale 与容器标识）全部收敛于此，F-SYS-04 与 F-SYS-06 的所有平台自检项都必须经此端口取值。业务代码**永不**感知平台。测试用 `FakePlatform` 强制各分支（含 `glibc_version()` 低于下限的分支）。

### 2.5 交付形态矩阵（v1.1 新增）

```mermaid
flowchart TB
    SRC["同一套源码<br/>platform-agnostic"] --> CI["CI Matrix"]
    CI --> W["windows-latest"]
    CI --> L["linux-x64 构建容器<br/>glibc 2.28 基线"]
    CI --> D["容器：多阶段构建"]
    W --> W1["nom-win-x64.zip<br/>onedir + 快捷方式"]
    L --> L1["nom-linux-x64.tar.gz<br/>onedir + install.sh"]
    L --> L2["nom.service / nom-backup.timer<br/>logrotate.d/nom"]
    D --> D1["nom:X.Y.Z 镜像<br/>非 root + VOLUME /data"]
    W1 --> S1["产物冒烟（Win）"]
    L1 --> S2["产物冒烟（Linux）"]
    D1 --> S3["容器冒烟 + 卷持久化"]
```

| 目标 | 产物 | 运行方式 | 数据目录 | 打开浏览器 | 必备附件 |
|---|---|---|---|---|---|
| Windows 桌面 | `nom-win-x64-vX.Y.Z.zip` | `nom.exe` | `%APPDATA%\NOM\` | 健康检查后自动 | 安装说明 |
| Linux 桌面 | `nom-linux-x64-vX.Y.Z.tar.gz` | `./nom` | XDG（`~/.local/share/nom` 等） | 有显示环境时自动，否则需手动 | `install.sh`、可选 `.desktop` |
| Linux 服务 | 同 Linux 包 | `systemctl start nom` | `/var/lib/nom`、`/etc/nom`、`/var/log/nom` | **不打开**（须 `--no-browser`） | `.service`、`.timer`、logrotate、反代样例 |
| 容器 | `nom:X.Y.Z` | `docker run` | 卷 `/data` | **不打开** | compose 示例、反代样例 |

> **验证纪律**：以上四种形态的冒烟测试**各自独立**执行（C-TEST-06）。不允许"Windows 上通过即视为 Linux 可用"。
>
> **构建基线（v1.2 修正）**：Linux 产物**必须**在 glibc ≤ 2.28 的环境构建（推荐 `quay.io/pypa/manylinux_2_28_x86_64` 或 `rockylinux:8` 容器），否则产物可能引用 `GLIBC_2.30+` 符号，在承诺的 2.28 目标机上直接无法启动。Ubuntu 20.04（glibc 2.31）**只能用于运行验证，不得用于 2.28 基线的构建**。`BUILD-INFO.txt` 必须记录实际构建镜像与 `ldd --version` 结果（NFR-PKG-02）。

---

## 3. 功能清单

功能编号 `F-<域>-<序号>`，每条至少对应一个 `AC-xxx`（第 13 章）。

### 3.1 功能总表

| 编号 | 功能 | 角色 | 所属层 | 优先级 |
|---|---|---|---|---|
| F-DASH-01 | 首页态势面板（今日关注设备） | 值班员/管理者 | L6 | P0 |
| F-DASH-02 | 健康分布与趋势 | 管理者 | L4 | P0 |
| F-DASH-03 | 预警等级与状态统计 | 值班员 | L6 | P0 |
| F-EQ-01 | 设备台账增删改查与层级维护 | 管理员 | — | P0 |
| F-EQ-02 | 设备 360 详情 | 全员 | 汇总 | P0 |
| F-EQ-03 | 测点管理与数据质量展示 | 管理员/专工 | L1 | P1 |
| F-DATA-01 | 数据源切换（仿真/回放/文件导入） | 管理员 | L1 | P1 |
| F-FEAT-01 | 特征计算与版本管理 | — | L2 | P1 |
| F-DET-01 | 异常检测（统计基线 + 无监督） | 专工 | L3 | P0 |
| F-HEAL-01 | 健康评分与等级 | 全员 | L4 | P0 |
| F-HEAL-02 | 健康退化趋势与变化率 | 专工 | L4 | P1 |
| F-RUL-01 | 剩余寿命预测（点估计 + 区间；依赖 TBD-18 全寿命数据，不具备时降级为退化裕度估计） | 专工 | L5 | P1 |
| F-WARN-01 | 预警自动生成（规则 + 联动 + 去重） | 值班员 | L6 | P0 |
| F-WARN-02 | 预警待办与处理留痕 | 值班员 | L6 | P0 |
| F-DIAG-01 | 一键诊断（全链路） | 专工 | L3–L6 | P0 |
| F-DIAG-02 | 诊断结论可解释展示 | 专工 | L6 | P0 |
| F-DIAG-03 | 相似历史案例检索 | 专工 | L6 | P2 |
| F-ANL-01 | 设备利用率分析 | 管理者 | L6 | P1 |
| F-ANL-02 | 节能与碳减排测算 | 管理者 | L6 | P1 |
| F-REP-01 | 综合报告生成与归档 | 管理者 | L6 | P1 |
| F-REP-02 | 报告导出（PDF/Word） | 管理者 | L6 | P2 |
| F-KB-01 | 运维知识库检索 | 全员 | L6 | P2 |
| F-KB-02 | 运维助手问答 | 全员 | L6 | P2 |
| F-SYS-01 | 系统设置（阈值/规则/参数/数据源） | 管理员 | — | P0 |
| F-SYS-02 | 账号与权限管理 | 管理员 | — | P1 |
| F-SYS-03 | 审计日志查询 | 管理员 | — | P1 |
| F-SYS-04 | **健康检查与自检页**（含平台自检） | 管理员 | — | P0 |
| F-SYS-05 | 数据备份与恢复（含自动定时） | 管理员 | — | P1 |
| **F-SYS-06** | **平台信息展示**（OS/架构/glibc/数据目录/不兼容风险提示） | 管理员 | — | P1 |
| **F-SYS-07** | **访问控制策略与路由级权限校验**（v1.3 新增） | 管理员 | — | P0 |
| **F-SYS-08** | **用户生命周期管理与会话失效**（v1.3 新增） | 管理员 | — | P0 |
| **F-SYS-09** | **审计日志采集与不可篡改保全**（v1.3 新增） | 管理员 | — | P0 |
| **F-DATA-02** | **只读数据服务 API 与契约版本化**（v1.3 新增） | 管理员/专工 | L1 | P1 |
| **F-SYS-10** | **时间源配置与偏差自检**（v1.3 新增） | 管理员 | — | P1 |
| **F-DASH-04** | **全局监视墙（wallboard）**（v1.3 新增） | 值班员/管理者 | L6 | P1 |
| **F-DASH-05** | **多终端视口适配与移动端只读视图**（v1.3 新增） | 全员 | L6 | P2 |
| **F-DATA-03** | **仿真数据集生成与清单管理**（v1.4 新增） | 管理员/专工 | L1 | P1 |
| **F-DATA-04** | **数据分类与存储规则注册**（v1.5 新增） | 管理员/专工 | L1 | P1 |

### 3.2 核心功能详述（v1.1 增补部分）

#### F-SYS-04 健康检查与自检页（含平台自检）

- **目标**：一处回答"这台机器上当前能不能正常工作"。
- **实现要求**：`--check` 与 `/api/health` 共用同一套自检实现（C-OBS-07）。
- **检查项**：
  | 项 | 检查内容 | 失败后果 |
  |---|---|---|
  | 数据目录 | 存在、可写、**非网络文件系统**（C-DATA-16） | 拒绝启动 |
  | 配置 | 语法正确、必填项齐全、阈值在合理区间 | 拒绝启动 |
  | DB | 可连接、版本 ≤ 程序支持版本、迁移待执行数 | 拒绝启动 / 提示迁移 |
  | 模型 | registry 可读、产物存在、逐模型加载并跑一次推理 | 降级为基线并标注 |
  | 静态资源 | 全部存在且**大小写精确匹配** | 拒绝启动并列出清单 |
  | 平台 | OS/架构、glibc 版本、是否为只读根、容器内标识 | 信息展示 / 硬阻断 |
  | 端口 | 可绑定或已被自身占用 | 桌面模式：自动选下一个并打印实际地址；**服务/容器模式（`--strict-port`）：拒绝启动并返回非 0**（C-ARCH-20） |
  | 编码 | 当前 locale 下 UTF-8 可用性 | 告警并强制 UTF-8 |

#### F-SYS-06 平台信息展示

- **目标**：让部署方一眼看清"这个包能装在哪、当前数据在哪、有无风险"。
- **展示内容**：产物版本、OS 与版本、架构、glibc 版本（Linux）、打包时间、数据/配置/日志目录实际路径、文件系统类型与是否网络盘、是否 UPX 压缩、模型版本、locale 与 UTF-8 状态。
- **业务规则**：若检测到"数据目录在网络盘""locale 非 UTF-8""认证关闭但监听非回环"任一情形，页面顶部展示**显著风险提示**并给出整改建议。这属于 F-SYS-04 的展示面。

#### F-SYS-02 账号与权限管理

- **目标**：管理员可创建/禁用账号、分配三角色（查看者 / 运维员 / 管理员）、重置口令。
- **实现要求**：会话与 CSRF 遵循 C-SEC-10/11；首启口令遵循 C-SEC-12；**禁用账号后其全部活动会话必须立即失效**；口令重置后旧会话同样失效。
- **接口**：`GET/POST /api/users`、`PUT /api/users/{id}`、`POST /api/users/{id}/reset-password`、`GET /api/roles`。
- **验收**：AC-SYS-03。

#### F-SYS-07 访问控制策略与路由级权限校验

- **目标**：把查看者 / 运维员 / 管理员三角色落到**每一条受保护路由**，而不是只在登录环节校验。
- **实现要求**：权限矩阵以 YAML 配置表达（C-DOM-03），禁止在路由处理函数内硬编码角色判断；矩阵未声明的受保护路由默认拒绝；越权返回 403 并写审计（依赖 F-SYS-09）。
- **接口**：`GET /api/roles`（返回角色与矩阵只读视图）。
- **验收**：AC-SYS-05。

#### F-SYS-08 用户生命周期管理与会话失效

- **目标**：完成 F-SYS-02 的工程落地，覆盖创建、改密、禁用、软删与旧会话强制失效。
- **实现要求**：禁用或改密提交后，该用户全部活动会话立即不可用；口令与锁定策略遵循 C-SEC-12；写操作经单写者队列（C-ARCH-19）；软删用户保留历史引用，不得物理删除。
- **接口**：`GET/POST /api/users`、`PUT /api/users/{id}`、`POST /api/users/{id}/reset-password`、`DELETE /api/users/{id}`（软删）。
- **验收**：AC-SYS-06。

#### F-SYS-09 审计日志采集与不可篡改保全

- **目标**：每个写操作与安全事件产生可追溯审计记录，且不可经应用接口删除或修改。
- **实现要求**：`audit_log` 由 Alembic 迁移创建（C-DATA-08）；写入点覆盖认证、用户管理、预警处理、配置变更、导出、备份恢复；`UPDATE`/`DELETE` 在数据库层被拒绝；写队列满时返回 503 而非丢记录。
- **接口**：写入为内部行为，查询接口见 F-SYS-03。
- **验收**：AC-SYS-07。

#### F-DATA-02 只读数据服务 API 与契约版本化

- **目标**：对外提供设备、测点、时序、诊断、预警的只读查询接口，接口契约可被机器校验。
- **实现要求**：仅允许 `GET`/`HEAD`；响应模型统一为 Pydantic；版本前缀 `/api/v1`；OpenAPI 可导出并纳入契约测试；不暴露任何写入口。
- **接口**：`/api/v1/**`（接口清单见 6.3）。
- **验收**：AC-DATA-04。

#### F-DATA-03 仿真数据集生成与清单管理

- **目标**：以固定种子可复现地生成时序数据集与配套 schema，使 ADR-0007 的 7 列 Parquet 与 `schema.json` 有确定来源。
- **实现要求**：
  - 产物列为 `equipment_id` / `sensor_id` / `metric` / `observed_at` / `value` / `quality` / `unit`（ADR-0007 已裁定）；`quality` 取值域为 `good/suspect/bad/missing/unknown`。
  - 生成必须**固定随机种子**并记录到清单；同种子两次生成的产物 sha256 必须一致。
  - 输出 `<数据集目录>/schema.json`（含 `schema_version`、列定义、取值域）与 `manifest.json`（含种子、`generated_at`（取场景 `epoch_start`）、各文件 sha256、`schema_version`）；生成器只创建 `datasets/quality/` 目录，sidecar 由质量门写入（ADR-0007 §3/§5）。
  - 产物落 `datasets/generated/`，场景定义落 `datasets/scenarios/`；全部文件名 ASCII（C-DATA-17），I/O 显式 `encoding="utf-8"`。
  - 生成器为**离线脚本**，不引入运行时联网依赖。
- **接口**：`scripts/gen_dataset.py`（CLI 参数与退出码在实现时登记；本编号不包含数据服务 API）。
- **验收**：AC-DATA-05。
- **范围说明**：本项只做数据集生成，不包含 M1-06 的故障分类法签署、`run_to_failure` 轨迹设计与领域骨架。

#### F-DATA-04 数据分类与存储规则注册

- **目标**：把 GB/T 46129—2025 6.1.4.2 要求的"时序/结构化/非结构化分类 + 规定存储规则"落成机器可读、可核验的注册表。
- **实现要求**：
  - 分类规则唯一来源为 `config/data-classification.yaml`，含三类数据的存储形态、存储位置、必备字段、质量位取值域与核验范围；禁止在代码中硬编码字段清单（C-DOM-03/05/09）。
  - 领域层提供不可变值对象与纯校验函数；新增字段只改配置，不改 `domain/` 代码。
  - 只读目录接口 `GET /api/data-catalog` 同时返回"声明的规则"与"运行侧实际观测"；探测不到对象时不得推断字段存在。
  - 质量位取值域必须与 ADR-0007 的 `good/suspect/bad/missing/unknown` 一致。
  - 非结构化数据必须注册分类；当前无落盘实现（D-05），目录须如实标记 `implemented=false`，不得伪造字段。
  - 校验脚本 `scripts/check_data_classification.py` 只读执行，任一未满足项退出码非 0。
- **接口**：`GET /api/data-catalog`（只读）；`scripts/check_data_classification.py`。
- **验收**：AC-DATA-06。
- **范围说明**：本项只做分类与存储规则的注册、读取与核验；不包含非结构化对象存储落盘（D-05）、数据分级/脱敏/导出控制（T-14、Q-07）与采集写入链路。

#### F-SYS-10 时间源配置与偏差自检

- **目标**：所有时间戳可追溯到明确时间源；无时间源时显式降级，不静默使用本地时钟。
- **实现要求**：时间源（NTP / IRIG-B / 本地）来自配置；数据与结论带 `time_source` 标签；偏差超阈值时 `/api/health` 与 `--check` 均失败；无源时标 `time_source=local`，并在页面显著提示（复用 F-SYS-04 的展示面）。
- **接口**：`GET /api/system/time`。
- **验收**：AC-SYS-08。

#### F-DASH-04 全局监视墙（wallboard）

- **目标**：面向值班室大屏的只读全局视图，轮播展示健康分布、预警与关键设备状态。
- **实现要求**：`/wallboard` 路由**只读**，无任何写控件；轮播周期来自配置；断线显示明确提示而非空白；1920×1080 下无滚动条；数字与首页/分析/报告同源（AC-ANL-02 的一致性要求同样适用）。终端形态范围待 **D6** 确认。
- **接口**：复用 `/api/analysis/*`、`/api/warnings`。
- **验收**：AC-DASH-04。

#### F-DASH-05 多终端视口适配与移动端只读视图

- **目标**：在 1920 / 1366 / 768 三档视口下可用，并为移动端提供只读视图。
- **实现要求**：三档视口均无横向滚动；移动端仅只读，不提供写操作；触控目标尺寸满足可操作性；不引入需要运行时编译的前端构建链。移动端范围待 **D6** 确认。
- **接口**：复用现有页面路由。
- **验收**：AC-DASH-05。

> 其余功能详述（F-DASH-01、F-EQ-02、F-WARN-01、F-DIAG-01、F-ANL-02）与 v1.0 一致，见下文 3.3 保留要点。

### 3.3 v1.0 功能要点（保留）

**F-DASH-01**：一屏回答"最该关注什么"；Top-N 按"健康分低 + 预警严重度高 + RUL 短"加权（权重可配置），排序依据必须 hover 可见；仿真数据带 `模拟数据` 徽标；空库显示空态。

**F-EQ-02**：设备 360，分区为台账 / 实时曲线 / 健康趋势 / 诊断历史 / 预警历史 / 测点质量 / 检修记录（可选）/ 相关文档；曲线仅在本页按时间区间加载；已软删除设备可查但顶部提示"已注销"。

**F-WARN-01**：规则引擎 + 诊断联动 + **去重**（同设备+同类型+未处理 → 更新而非新增）+ `sustain`/`cooldown`；保留命中的 `rule_id` 供判据展示；`bad` 数据生成"测点异常"预警而非误报。

**F-DIAG-01**：三态输出（明确判定 / 不确定 / 数据不足）；结论落库含 `model_version`+`feature_version`+`data_source`；发布 `DiagnosisCompleted` 事件触发预警/缓存/审计。

**F-ANL-02**：所有参数来自 F-SYS-01；首页、分析页、报告三处数字必须来自**同一计算服务**。

---

## 4. 数据架构

### 4.1 领域模型

```mermaid
erDiagram
    SITE ||--o{ SYSTEM : contains
    SYSTEM ||--o{ EQUIPMENT : contains
    EQUIPMENT ||--o{ COMPONENT : contains
    EQUIPMENT ||--o{ SENSOR : has
    EQUIPMENT ||--o{ DIAGNOSIS : yields
    EQUIPMENT ||--o{ WARNING : raises
    EQUIPMENT ||--o{ MAINTENANCE : records
    FAULT_MODE ||--o{ DIAGNOSIS : classifies
    RULE ||--o{ WARNING : triggers
    REPORT }o--o{ DIAGNOSIS : aggregates
    USER ||--o{ AUDIT_LOG : writes
    SETTING }o--|| USER : modified_by
    SENSOR ||--o{ DATA_QUALITY : yields
```

### 4.2 核心表设计（摘要）

| 表 | 关键字段 | 说明 |
|---|---|---|
| `site` | id, code, name | 厂区 |
| `system` | id, site_id, code, name, kind | 系统 |
| `equipment` | id(uuid), code(`SP-0001`), system_id, name, model, category, rated_power, design_life_hours, status, commissioned_at, version, deleted_at | 设备主档 |
| `component` | id, equipment_id, name, kind | 部件 |
| `sensor` | id, equipment_id, component_id, metric, unit, range_min, range_max, sampling_interval, status | 测点元数据 |
| `telemetry_meta` | equipment_id, window_start, path, rows, sha256 | 时序文件索引（路径为 ASCII 相对路径） |
| `feature_set` | id, equipment_id, observed_at, feature_version, payload | 派生特征 |
| `diagnosis` | id, equipment_id, observed_at, status, anomaly_score, fault_mode_code, fault_probs, health_score, rul_hours, rul_lower, rul_upper, evidence, rule_hits, model_version, feature_version, **rule_version**, data_source | 结论，可回溯（五元组） |
| `warning` | id, equipment_id, fault_mode_code, level, type, status, rule_id, **rule_version**, value, threshold, first_seen_at, last_seen_at, handled_by, handled_at, handle_note | 去重靠 `(equipment_id,type,未处理)`；建议建部分唯一索引（C-DATA-12） |
| `report` | id, title, period_start, period_end, content, model_version, generated_by, generated_at, data_source | 报告 |
| `maintenance` | id, equipment_id, kind, started_at, ended_at, operator, note | 检修记录 |
| `fault_mode` | code, name_zh, applicable_categories, symptoms, causes, actions, severity, kb_refs, fmea_ref | **单一数据源** |
| `rule` | id, **version**, **content_sha256**, when, fault_hint, severity, sustain, cooldown, enabled, updated_by | YAML 同步入库；`version` + 内容哈希构成规则版本链（C-DATA-02） |
| `setting` | key, group, value, value_type, updated_by, updated_at | 设置 |
| `user` / `role` / `permission` | user: id, username(唯一), password_hash(argon2), role_id, status(enabled/disabled), must_change_password, failed_attempts, locked_until, created_at, last_login_at；role: id, code(viewer/operator/admin), name；permission: role_id, action | 认证见 C-SEC-10~12 |
| `session` | id(会话令牌哈希), user_id, created_at, expires_at, revoked_at, client_ip, user_agent | 服务端会话；禁用账号/重置口令时批量置 `revoked_at` |
| `audit_log` | id, actor, action, target, before, after, at, request_id, client_ip | 不可删改 |
| `data_quality` | id, equipment_id, sensor_id, observed_at, grade, reasons | 质量门产出；`(equipment_id, sensor_id, observed_at)` 唯一 |

### 4.3 三层数据分离

| 层 | 内容 | 载体 | 保留 |
|---|---|---|---|
| 原始遥测 | 多测点按时间对齐数值 | Parquet（按设备/日分区）+ DuckDB | 依 TBD-09，默认每设备 90 天 |
| 派生特征 | 窗口统计量 | `feature_set`（带版本） | 与结论同寿命 |
| 结论 | 诊断/健康/RUL/预警/报告 | 关系库 | 长期保留 |

### 4.4 数据字典（设计初值，须专家确认）

| 字段 | 含义 | 单位 | 量程 | 来源 | 更新频率 |
|---|---|---|---|---|---|
| `vibration_rms` | 振动速度有效值 | mm/s RMS | 0–50 | 测点 | 依采样间隔 |
| `temperature` | 壳体/轴承温度 | ℃ | -20–200 | 测点 | 依采样间隔 |
| `pressure` | 系统压力 | MPa | 0–25 | 测点 | 依采样间隔 |
| `flow` | 流量 | m³/h | 0–10000 | 测点 | 依采样间隔 |
| `current` | 电机电流 | A | 0–2000 | 测点 | 依采样间隔 |
| `voltage` | 母线电压 | V | 0–15000 | 测点 | 依采样间隔 |
| `noise` | 噪声 | dB(A) | 0–130 | 测点 | 依采样间隔 |
| `health_score` | 健康评分 | 无量纲 | 0–100 | 计算 | 每次诊断 |
| `rul_hours` | 剩余寿命点估计 | h | 0–设计寿命 | 计算 | 每次诊断 |

### 4.5 存储与平台约束

- 数据目录必须为**本地文件系统**（C-DATA-16）；SQLite 的 WAL 依赖本地锁语义。
- 所有持久化路径必须通过 `Platform` 端口取得，代码中不得出现 `%APPDATA%` / `/var/lib` 字面量。
- Parquet 分区路径与文件名必须 ASCII（C-DATA-18）。
- 备份产物命名：`nom-backup-YYYYMMDD-HHMMSS.db`，ASCII，含校验文件。
- **备份范围与一致性（v1.2 修正，对应 C-PKG-17 / NFR-REL-03）**：
  - **必选**：SQLite 必须用在线备份 API（`sqlite3.Connection.backup` 或 `VACUUM INTO`）生成，**禁止在 WAL 模式下直接复制 `.db` 文件**（`-wal` 未合并会导致备份缺数据或损坏）；
  - **必选**：`models/`（含 `registry.json`）与 `config/`（含 `local.yaml`）；
  - **可选**：`ts/`（Parquet 时序）——不备份时必须在恢复报告中说明"历史原始时序缺失，结论与特征仍在"；
  - **清单**：每次备份同时产出 `*.manifest.json`，记录文件清单、每个文件 sha256、schema 版本、规则版本集合、模型 active 版本；
  - **恢复后校验**：Alembic 版本必须 ≤ 程序支持版本；`registry.json` 的 active 版本必须能在 `models/` 中找到；与 `diagnosis` 表 `model_version` 的差异必须写入恢复报告。校验不通过则拒绝自动恢复并提示人工处理。

---

## 5. 关键流程

### 5.1 启动与自检（含平台分支）

```mermaid
flowchart TB
    S0["进程启动"] --> S1["解析 CLI + 配置<br/>default.yaml + local.yaml + env"]
    S1 --> S2["Platform 探测<br/>OS/架构/glibc/locale"]
    S2 --> S3{"数据目录可写?"}
    S3 -- 否 --> E1["提示路径并退出（非0）"]
    S3 -- 是 --> S4{"是网络文件系统?"}
    S4 -- 是 --> E2["拒绝启动：WAL 不安全（C-DATA-16）"]
    S4 -- 否 --> S5["DB 迁移（Alembic）+ 迁移前备份<br/>仅正常启动；--check 只比对版本"]
    S5 --> S6{"DB 版本 > 程序支持?"}
    S6 -- 是 --> E3["拒绝启动：提示恢复备份"]
    S6 -- 否 --> S7["加载模型 registry<br/>失败则用基线并标注"]
    S7 --> S8["静态资源自检<br/>含大小写精确匹配"]
    S8 -- 缺失 --> E4["拒绝启动并列出清单（含大小写线索）"]
    S8 -- 通过 --> S9["安全前置校验<br/>绑非回环 且 认证关闭 → 拒绝"]
    S9 --> S10["端口探测/绑定"]
    S10 --> S11["注册路由/挂载静态/鉴权中间件"]
    S11 --> S12["可选：播种演示数据（仅正常启动）"]
    S12 --> S13["启动后台任务（仅正常启动）<br/>定时巡检 / 保留期清理 / 备份调度"]
    S13 --> S14["健康检查通过 → 打印启动摘要"]
    S14 --> S15{"Platform.can_open_browser()<br/>且 非 --no-browser?"}
    S15 -- 是 --> S16["打开浏览器"]
    S15 -- 否 --> S17["仅打印访问地址"]
```

`--check` **只复用探测类步骤**（S1–S4 的可读判定、S6 版本比对、S7–S11 的可加载/可绑定探测），**跳过 S5 迁移、S12 播种、S13 后台任务、S14 中的写动作与 S15 打开浏览器**，以退出码表示结果。容器健康检查每 30s 调一次 `--check`，因此该模式必须无副作用（C-ARCH-16）。

### 5.2 模型更新流程（禁止自动上线）

```
重训脚本 → 候选模型（评估报告：FAR/MDR/LeadTime/RUL误差/校准度）
  → 新旧对比报告落盘
  → 人工审批（记录审批人与理由）
  → 更新 registry.json 指向新版本
  → 每个目标平台各做一次"加载 + 推理契约测试"（C-AI-14）
  → 重启加载
  → 结论表 model_version 自然区分新旧
  → 回滚：registry.json 回指旧版本
```

### 5.3 服务长跑流程（v1.1 新增）

```mermaid
flowchart LR
    SM["systemd / 容器 ENTRYPOINT"] --> APP["nom --no-browser<br/>--data-dir /var/lib/nom"]
    APP --> LOG["journald 或 /var/log/nom/*.log<br/>（logrotate）"]
    APP --> HC["/api/health"]
    TIMER["nom-backup.timer（每日）"] --> BK["备份到 backups/"]
    APP --> BK
    HC --> MON["外部监控 / 运维巡检"]
```

### 5.4 报告生成流程

```
选时间区间与设备范围
  → 聚合结论（复用 F-ANL-01/02 与健康趋势服务）
  → 填充模板（含元信息页脚：生成时间/数据区间/模型版本/数据源/平台/免责声明）
  → 存档 report 表
  → 可选导出 PDF
```

---

## 6. 接口设计

### 6.1 约定

- 前缀 `/api`；页面路由与 API 分离。
- 信封：`{"code":200,"message":"ok","data":{},"request_id":"01HX..."}`。
- 分页：`data = {items,total,page,page_size}`。
- 时间 ISO 8601 UTC。
- 三态：`data.status ∈ {confirmed, uncertain, insufficient}`。

### 6.2 错误码表

| code | 含义 | 典型场景 |
|---|---|---|
| 200 | 成功 | — |
| 400 | 参数错误 | 量程越界、缺必填、单位不合法 |
| 401 | 未认证 | 未登录/会话过期 |
| 403 | 无权限 | 查看者写操作 |
| 404 | 不存在 | 设备已删除或 ID 错误 |
| 409 | 状态冲突 | 编码并发、乐观锁版本不匹配 |
| 422 | 语义校验失败 | end < start 等 |
| 429 | 请求过频 | 诊断并发超限 |
| 500 | 内部错误 | 未捕获异常（附 request_id） |
| 503 | 依赖不可用 | 模型未加载、DB 不可用、数据源不可达 |
| **507** | **存储不足** | 磁盘空间不足、备份失败（v1.1 新增） |

### 6.3 核心接口清单

| 方法 | 路径 | 功能 | 说明 |
|---|---|---|---|
| POST | `/api/auth/login` | F-SYS-02 | 登录（CSRF + 失败锁定） |
| POST | `/api/auth/logout` | F-SYS-02 | 注销（服务端置会话失效） |
| GET | `/api/auth/me` | F-SYS-02 | 当前用户与角色 |
| POST | `/api/auth/change-password` | F-SYS-02 | 改密（首启强制走此接口） |
| GET | `/api/dashboard/overview` | F-DASH-01/02/03 | 首页聚合接口 |
| GET | `/api/dashboard/attention` | F-DASH-01 | 今日关注 Top-N（含排序依据） |
| GET | `/api/equipment` | F-EQ-01 | 列表（keyword/status/category/page） |
| POST | `/api/equipment` | F-EQ-01 | 新增（编码服务端生成） |
| GET | `/api/equipment/{id}` | F-EQ-02 | 360 汇总（不含长时序） |
| PUT | `/api/equipment/{id}` | F-EQ-01 | 更新（需 version） |
| DELETE | `/api/equipment/{id}` | F-EQ-01 | 软删除 |
| GET | `/api/equipment/{id}/telemetry` | F-EQ-02 | 时序（必带 from/to/metrics） |
| GET | `/api/equipment/{id}/quality` | F-EQ-03 | 数据质量 |
| GET/POST | `/api/equipment/{id}/sensors` | F-EQ-03 | 测点列表/新增 |
| PUT/DELETE | `/api/equipment/{id}/sensors/{sid}` | F-EQ-03 | 测点修改/软删除 |
| POST | `/api/equipment/{id}/features/recompute` | F-FEAT-01 | 重算特征（写队列，返回任务或同步结果） |
| GET | `/api/equipment/{id}/health` | F-HEAL-01/02 | 健康分、等级、退化趋势 |
| GET | `/api/equipment/{id}/rul` | F-RUL-01 | RUL 点估计与区间（不可估计时返回三态） |
| GET | `/api/detection/anomalies` | F-DET-01 | 异常检测结果（按设备/时间区间） |
| POST | `/api/diagnosis/run` | F-DIAG-01 | 一键诊断（写队列 + 并发信号量） |
| GET | `/api/diagnosis` | F-DIAG-01 | 历史列表（分页，不返回时序） |
| GET | `/api/diagnosis/{id}` | F-DIAG-02 | 详情（判据/贡献度/相似案例） |
| GET | `/api/warnings` | F-WARN-02 | 列表 |
| PUT | `/api/warnings/{id}/handle` | F-WARN-02 | 处理（写审计） |
| GET | `/api/analysis/utilization` | F-ANL-01 | 利用率分布 |
| GET | `/api/analysis/energy-saving` | F-ANL-02 | 节能测算 |
| POST | `/api/reports` | F-REP-01 | 生成报告 |
| GET | `/api/reports`、`/api/reports/{id}` | F-REP-01 | 列表/详情 |
| GET | `/api/reports/{id}/export` | F-REP-02 | 导出 PDF |
| POST | `/api/kb/search` | F-KB-01 | 知识库检索 |
| POST | `/api/chat` | F-KB-02 | 问答（可选 LLM 表述） |
| GET/PUT | `/api/settings` | F-SYS-01 | 设置读写 |
| GET | `/api/health` | F-SYS-04 | 健康检查（含平台自检） |
| **GET** | **`/api/system/platform`** | **F-SYS-06** | **平台信息与风险提示（v1.1）** |
| GET | `/api/data-sources` | F-DATA-01 | 可用数据源列表 |
| PUT | `/api/data-sources/active` | F-DATA-01 | 切换活动数据源（管理员） |
| **GET** | **`/api/data-catalog`** | **F-DATA-04** | **数据分类与存储规则目录（只读，v1.5）** |
| GET | `/api/kb/entries` | F-KB-01 | 知识库条目列表（离线） |
| GET/POST | `/api/users` | F-SYS-02 | 用户列表/新建（管理员） |
| PUT | `/api/users/{id}` | F-SYS-02 | 修改角色/状态（禁用即撤销会话） |
| POST | `/api/users/{id}/reset-password` | F-SYS-02 | 重置口令（撤销会话） |
| GET | `/api/roles` | F-SYS-02 | 角色与权限项 |
| GET | `/api/audit` | F-SYS-03 | 审计查询（管理员） |
| POST | `/api/backup`、`/api/restore` | F-SYS-05 | 备份/恢复（管理员） |

### 6.4 接口写法示范

```python
@router.post(
    "/diagnosis/run",
    response_model=ApiResponse[DiagnosisResult],
    summary="执行一次全链路诊断",
    description="按设备 ID 触发 采集→特征→检测→评估→预测→决策，返回三态结论。",
)
async def run_diagnosis(
    payload: DiagnosisRequest,
    user: User = Depends(require_role("operator", "admin")),
    uc: RunDiagnosis = Depends(get_run_diagnosis_uc),
) -> ApiResponse[DiagnosisResult]:
    """
    :param payload.equipment_id: 设备主键（uuid）
    :returns: 三态结论（confirmed/uncertain/insufficient），含判据与版本信息
    :raises ApiError(404): 设备不存在或已删除
    :raises ApiError(429): 并发诊断超出限制
    """
```

---

## 7. AI 子系统架构

### 7.1 管线与双轨

```mermaid
flowchart TB
    IN["原始遥测"] --> QG["数据质量门"]
    QG -- bad --> NO["输出：数据不足"]
    QG -- good --> FE["特征：window_mean/std/slope/kurtosis/rate"]
    FE --> B1["① 统计基线<br/>阈值+持续 / SPC / 马氏距离"]
    FE --> B2["② 无监督 IsolationForest"]
    FE --> B3["③ 监督分类 GBDT/RF"]
    FE --> B4["④ 时序模型（可选，需 C-AI-02）"]
    B1 --> FUSE["一致性融合与三态判定"]
    B2 --> FUSE
    B3 --> FUSE
    B4 --> FUSE
    FUSE --> HS["健康评分（加权 + 可解释）"]
    FUSE --> RUL["RUL（点估计 + 区间）"]
    HS --> DEC["规则引擎 → 故障模式/根因/建议"]
    RUL --> DEC
    DEC --> OUT["结论 + 判据 + 三态 + 版本信息"]
```

### 7.2 三态判定（初值，需按评估校准）

| 情形 | 判定 |
|---|---|
| 基线与模型一致且置信度 > 0.75 | 明确判定 |
| 一致但置信度 ∈ [0.45, 0.75] | 不确定（展示各模式相似度） |
| **基线与模型不一致** | 不确定（显式提示"基线认为 X，模型认为 Y"） |
| 有效测点 < 4 或质量 bad | 数据不足 |

> 核心安全策略：**宁可让人复核，也不给自相矛盾的确定结论**。

### 7.3 模型注册表

```json
{
  "active": "v3",
  "versions": {
    "v3": {
      "trained_at": "2025-01-10T02:00:00Z",
      "feature_version": "f2",
      "dataset": {"name": "scenarios-v1", "sha256": "...", "scenarios": ["normal_7d","seal_leak_gradual","valve_stuck_step"]},
      "metrics": {"far": 0.021, "mdr": 0.08, "lead_time_h": 36.5, "rul_mae_h": 210, "rul_pi_coverage": 0.88},
      "approved_by": "<审批人姓名>",
      "approved_at": "2025-01-11T09:00:00Z",
      "artifacts": ["detector.pkl", "classifier.pkl", "regressor.pkl"],
      "native_deps": []
    }
  }
}
```

`native_deps` 为 v1.1 新增：声明模型产物依赖的本地库/平台信息（C-AI-14），空数组表示纯 Python 可移植。

### 7.4 仿真与数据集工程

```
datasets/
├── scenarios/
│   ├── normal_7d.yaml
│   ├── seal_leak_gradual.yaml      # 14 天缓变：流量线性缓降 + 温升指数 + 振动低频抬升
│   ├── valve_stuck_step.yaml       # 突变
│   ├── common_cause.yaml           # 同系统多设备同时异常
│   └── run_to_failure_<mode>.yaml   # ← v1.2：运行至失效的全寿命轨迹（RUL 训练与验收的前提，TBD-18）
└── generated/
    ├── v1/<scenario>/{telemetry.parquet, labels.parquet, manifest.json}   # 目标完整布局；labels 待 M1-06
    └── <scenario_id>.parquet + schema.json + manifest.json                # F-DATA-03 首版布局（ADR-0007 §5；仅 normal，无 labels）
```

**RUL 数据前提（v1.2 新增，TBD-18）**：F-RUL-01 的可验收性依赖"运行至失效"的全寿命轨迹。若 `run_to_failure_*` 场景不存在或不能覆盖目标故障模式，F-RUL-01 **必须**降级为"退化速率 / 剩余裕度估计"，输出三态中的 `insufficient`，且**不得**在界面或报告中宣称 RUL 精度（C-SCOPE-03）。`manifest.json` 必须记录退化函数、失效判据与真值标注方式，供 C-AI-03 训练元数据校验使用。

**关键**：退化过程由物理式退化函数驱动，**真值标签免费可得**，因此可计算 FAR/MDR/Lead Time/RUL 误差——这是合成数据唯一真正的优势，也是 AI 部分"可验证"的基础。

---

## 8. 前端架构

| 项 | 设计 |
|---|---|
| 渲染 | Jinja2 页面骨架 + 前端产物负责交互 |
| 请求层 | 统一封装：超时、`AbortController`、Toast、防重复提交、`request_id` 透传 |
| 图表 | 统一工厂；主题独立文件；卸载必 `dispose` |
| 状态 | 每区域四态；禁止"白屏 + console 报错" |
| 结论卡片 | 统一范式组件，诊断/预警/报告复用 |
| 导航 | 以设备为中心：首页 → 设备 360 → 诊断/预警 → 分析 → 报告 → 设置 |
| 静态校验 | 构建期扫描 `/static/**`，**大小写精确匹配**，缺失即失败 |
| 入口 | 服务端 302 → `/dashboard`（禁止 meta refresh） |
| **本地化** | **时间由 UTC 转换；数字/百分比显式指定格式，不依赖浏览器 locale** |

---

## 9. 部署与运行（v1.1 全面重写）

### 9.1 交付形态

见 2.5。**每个平台产物独立构建、独立冒烟**（PyInstaller 不支持交叉编译）。

### 9.2 目录布局

**Windows 桌面**

```
安装目录\
├── nom.exe
├── _internal\
├── templates\  static\
└── config\default.yaml
%APPDATA%\NOM\
├── db\nom.db (+ -wal/-shm)  db\backups\
├── ts\                      # 时序 Parquet
├── models\ registry.json
├── logs\app-YYYYMMDD.log
├── crashes\
└── config\local.yaml
```

**Linux 桌面（XDG）**

```
/opt/nom/ 或 ~/nom/            # 程序与资源
~/.local/share/nom/            # 数据：db/ ts/ models/ backups/
~/.local/state/nom/logs/       # 日志
~/.config/nom/local.yaml       # 用户配置
```

**Linux 服务（systemd）**

```
/opt/nom/                      # 程序（只读，root 所有）
├── nom  _internal/  templates/  static/
└── config/default.yaml
/etc/nom/local.yaml            # 配置（root:nom 0640）
/var/lib/nom/                  # 数据（nom:nom 0700）
├── db/nom.db (+ -wal/-shm)  db/backups/
├── ts/  models/registry.json
/var/log/nom/                  # 日志（若不自 journald 取）
```

**容器**

```
/app/               # 代码与资源（只读层）
/data/              # 卷：db、ts、models、backups
/data/config/       # 卷：local.yaml
```

### 9.3 启动自检

见 5.1。所有检查项由 `--check` 与 `/api/health` 共用（C-OBS-07）。

### 9.4 进程守护与长跑

**systemd（Linux 服务）—— `deploy/systemd/nom.service`**

```ini
[Unit]
Description=NOM Nuclear O&M Platform
After=network.target
Documentation=file:/opt/nom/docs/部署说明.md

[Service]
Type=simple
User=nom
Group=nom
WorkingDirectory=/opt/nom
ExecStart=/opt/nom/nom --no-browser --strict-port \
    --host 127.0.0.1 --port 8080 \
    --data-dir /var/lib/nom \
    --config /etc/nom/local.yaml
Environment=PYTHONUTF8=1
Environment=LANG=C.UTF-8
Environment=TMPDIR=/var/lib/nom/tmp
Restart=on-failure
RestartSec=5s
TimeoutStopSec=30

# 加固
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
ReadWritePaths=/var/lib/nom /var/log/nom
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
MemoryMax=2G

[Install]
WantedBy=multi-user.target
```

**备份定时器 —— `deploy/systemd/nom-backup.service` + `.timer`**

```ini
# nom-backup.service
[Unit]
Description=NOM daily backup
[Service]
Type=oneshot
User=nom
# 一次性动作：执行备份后退出（C-ARCH-15 --backup）
ExecStart=/opt/nom/nom --backup --data-dir /var/lib/nom
```

```ini
# nom-backup.timer
[Unit]
Description=Daily NOM backup
[Timer]
OnCalendar=daily
Persistent=true
RandomizedDelaySec=10m
[Install]
WantedBy=timers.target
```

**日志轮转 —— `deploy/logrotate.d/nom`**（仅在不用 journald 时需要）

```
/var/log/nom/*.log {
    daily
    rotate 14
    maxsize 50M
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
    create 0640 nom nom
}
```

> 加固项的注意点（写进部署文档）：`ProtectSystem=strict` 下若忘记在 `ReadWritePaths` 中列出数据目录，表现为"启动即失败"，报错指向权限而非配置——这是最常见的部署排障点。`MemoryMax` 若设得过小会导致训练/推理被 OOM kill，需按实际规模调整。

### 9.5 反向代理与 TLS

**nginx —— `deploy/nginx/nom.conf`**

```nginx
server {
    listen 443 ssl http2;
    server_name nom.example.local;

    ssl_certificate     /etc/nginx/tls/nom.crt;
    ssl_certificate_key /etc/nginx/tls/nom.key;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_ciphers         HIGH:!aNULL:!MD5;

    add_header Strict-Transport-Security "max-age=31536000" always;
    server_tokens off;
    client_max_body_size 20m;

    location / {
        proxy_pass         http://127.0.0.1:8080;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_set_header   X-Request-ID      $request_id;
        proxy_read_timeout 120s;
    }
}
server {
    listen 80;
    server_name nom.example.local;
    return 301 https://$host$request_uri;
}
```

**关键配合**：应用启用"信任转发头"开关后，审计日志记录真实来源 IP（C-API-11）；应用监听 `127.0.0.1`，不允许直接对外（C-ARCH-17）；认证必须开启（C-SEC-04）。

### 9.6 容器镜像

**`deploy/docker/Dockerfile`（多阶段）**

```dockerfile
# ---- build stage ----
FROM python:3.11-slim@sha256:<TBD-17，见附录 D> AS build
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /src
COPY requirements.lock .
RUN pip install --require-hashes -r requirements.lock
COPY . .
RUN python scripts/build_frontend_assets.py   # 生成静态产物（离线）

# ---- runtime stage ----
FROM python:3.11-slim@sha256:<TBD-17，见附录 D>
ENV PYTHONUTF8=1 LANG=C.UTF-8 \
    DATA_DIR=/data APP_HOME=/app
RUN groupadd -r nom && useradd -r -g nom -d /data -s /usr/sbin/nologin nom
WORKDIR /app
COPY --from=build /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=build /src /app
RUN mkdir -p /data && chown -R nom:nom /data /app
USER nom
VOLUME ["/data"]
EXPOSE 8080
ENTRYPOINT ["python", "-m", "nom"]
CMD ["--no-browser", "--strict-port", "--host", "0.0.0.0", "--port", "8080", "--data-dir", "/data"]
```

**`deploy/docker/compose.yaml`**

```yaml
services:
  nom:
    image: nom:1.0.0
    restart: unless-stopped
    ports: ["127.0.0.1:8080:8080"]
    volumes:
      - nom-data:/data
      - ./local.yaml:/data/config/local.yaml:ro
    environment:
      PYTHONUTF8: "1"
      LANG: C.UTF-8
    healthcheck:
      test: ["CMD", "python", "-m", "nom", "--check", "--data-dir", "/data"]
      interval: 30s
      timeout: 10s
      retries: 3
volumes:
  nom-data:
```

**容器注意点**：数据卷必须落在本地磁盘，禁止 NFS 卷（C-DATA-16）；`0.0.0.0` 仅在容器内允许，且对外暴露应经反代（C-SEC-04）；基础镜像以 digest 固定（C-DEP-09）。

### 9.7 时序存储决策说明

选 **Parquet + DuckDB** 而非 InfluxDB/TimescaleDB：本系统页面多为"趋势/分布/跨设备对比"，属分析型查询；DuckDB 是嵌入式单文件依赖，不破坏单机可分发性；Parquet 列式压缩显著降低磁盘占用。若 TBD-01 判定 L3 且有高吞吐需求，另行评估（走 ADR）。**Parquet 文件跨平台可读**，便于 Windows 与 Linux 间的数据迁移。

---

## 10. 非功能需求

| 编号 | 类别 | 指标 | 目标值 |
|---|---|---|---|
| NFR-PERF-01 | 性能 | 首页聚合接口 P95 | ≤ 800 ms（规模基准 TBD-16：2000 台设备 / 20000 测点；万级台账另行评估） |
| NFR-PERF-02 | 性能 | 单次诊断耗时 P95 | ≤ 1.5 s（单设备 7 测点、30 天窗口、无并发；并发见 NFR-PERF-05） |
| NFR-PERF-03 | 性能 | 时序查询（单设备 30 天 7 测点） | ≤ 1 s |
| **NFR-PERF-04** | 性能 | 冷启动到可访问 | **分平台给值**：Windows onedir ≤ 8 s；Linux onedir ≤ 5 s；容器 ≤ 10 s（**均须实测后固化，不凭推测填写**） |
| NFR-REL-01 | 可靠性 | DB 迁移失败 | 自动回滚至备份并拒绝启动 |
| NFR-REL-02 | 可靠性 | 未捕获异常 | 100% 落日志 + 统一错误信封 |
| NFR-REL-03 | 可靠性 | 数据备份 | 每日自动 + 迁移前强制，保留 7 份；备份清单、WAL 一致性与恢复后校验见 4.5 |
| **NFR-REL-04** | 可靠性 | 服务崩溃恢复 | systemd `Restart=on-failure` / 容器 `restart` 生效，30s 内恢复 |
| NFR-SEC-01 | 安全 | 写操作鉴权覆盖 | 100% |
| NFR-SEC-02 | 安全 | 审计覆盖 | 100% 写操作（含真实来源 IP） |
| NFR-MNT-01 | 可维护性 | 单文件行数 | ≤ 400 |
| NFR-MNT-02 | 可维护性 | 测试覆盖率 | 整体 ≥ 60%，domain ≥ 85%，application ≥ 70% |
| NFR-MNT-03 | 可维护性 | `domain/` 框架与平台耦合 | 0 |
| NFR-USE-01 | 易用性 | 新用户完成"看一台设备健康并导出报告" | ≤ 3 分钟（无培训） |
| NFR-USE-02 | 易用性 | 四态覆盖 | 100% 数据区域 |
| NFR-OBS-01 | 可观测性 | 请求可追踪 | 100% 带 request_id |
| **NFR-PKG-01** | 分发 | 交付体积 | ≤ TBD-15（Windows/Linux onedir 各 ≤ 150 MB；容器镜像 ≤ 600 MB） |
| **NFR-PKG-02** | 兼容性 | glibc 下限声明 | **必须**写入 `BUILD-INFO.txt` 与 README，且与实际构建环境一致。构建基座 glibc **必须 ≤ 2.28**；Ubuntu 20.04（2.31）不得作为构建环境 |
| **NFR-PKG-03** | 兼容性 | 平台覆盖 | Windows x64 + Linux x86_64（glibc ≥ TBD-08 声明值）；aarch64 明确不做 |
| **NFR-DEP-01** | 依赖 | 系统库清单 | 必须声明（如 `libgomp1`、`libstdc++6`），并在部署文档给出安装命令 |
| **NFR-REL-05** | 可靠性 | 网络文件系统防护 | 检测到则拒绝启动，100% 覆盖 |
| **NFR-PERF-05** | 性能 | 并发诊断 | 2 并发（可配置）下 P95 ≤ 3 s，且无 `database is locked` |
| **NFR-SEC-03** | 安全 | 会话与 CSRF | Cookie 属性齐全（HttpOnly/SameSite/Secure-when-TLS）；写接口无 token 时 100% 拒绝 |

---

## 11. 权限矩阵

| 功能 | 查看者 | 运维员 | 管理员 |
|---|---|---|---|
| 查看首页/设备/诊断/预警 | ✔ | ✔ | ✔ |
| 执行诊断 | ✘ | ✔ | ✔ |
| 处理预警 / 填备注 | ✘ | ✔ | ✔ |
| 设备台账增删改 | ✘ | ✘ | ✔ |
| 阈值/规则/设置修改 | ✘ | ✘ | ✔ |
| 账号与权限管理 | ✘ | ✘ | ✔ |
| 审计日志查询 | ✘ | ✘ | ✔ |
| 备份/恢复 | ✘ | ✘ | ✔ |
| **平台信息与自检页** | ✘ | ✘ | ✔ |
| 知识库/助手问答 | ✔ | ✔ | ✔ |

---

## 12. 演进路线

| 里程碑 | 交付内容 | 通过条件 |
|---|---|---|
| **M0 骨架**（1 周） | 目录结构、配置、日志、`/api/health`、`--check`（只读）、静态资源硬校验（含大小写）、**`Platform` 端口双实现**、CI matrix、Alembic 初版 | 流水线全绿；`--check` 在 Windows/Linux/无头 `LANG=C` 三环境均通过，**且执行前后数据目录无变化（无迁移/播种/备份）** |
| **M1 领域骨架**（1–2 周） | 设备层级模型、故障分类法 v1（专家签署）、规则引擎、仿真场景 v1 + 生成器 + 黄金数据集 | 黄金数据集回归可跑；新增故障模式零代码改动 |
| **M2 闭环**（2 周） | 数据源抽象、特征、检测/评估/预测、预警生成（去重）、报告生成 | 数据→结论→预警→报告全链路可追溯版本 |
| **M3 界面**（2 周） | 登录、首页、设备台账、设备 360、预警待办、诊断详情、分析、报告、设置、自检页（共 10 个页面，见附录 B.1） | E2E 通过；无 404（Linux 上验证）；四态齐全 |
| **M4 交付**（2–3 周） | **拆三条子线**（见下） | 四种运行形态各自冒烟通过（Windows 桌面、Linux 桌面、Linux 服务、容器）；M4-L 包同时覆盖 Linux 桌面与服务 |
| **M5 增强**（持续） | 时序模型、语义检索、可选 LLM、排程建议 | 每项须出示相对基线的可量化改进 |

**M4 拆分为三条独立子线（v1.1 新增）**

| 子线 | 交付物 | 独立通过条件 |
|---|---|---|
| M4-W | `nom-win-x64.zip` + 安装说明 | Windows runner 产物冒烟通过；快捷方式可用；`%APPDATA%` 落库正确 |
| M4-L | `nom-linux-x64.tar.gz` + `install.sh` + `nom.service` + `nom-backup.timer` + `logrotate.d/nom` + 部署文档 | Linux runner 产物冒烟通过；`systemd-analyze verify` 通过；实机 `systemctl start` 后健康检查绿、重启自启、备份 timer 触发；Linux 桌面形态（XDG 数据目录、`.desktop`）单独验证 |
| M4-D | `nom:X.Y.Z` 镜像 + compose + 反代样例 | 容器冒烟通过；重启后卷数据持久；非 root 运行；`--check` 健康检查生效 |

**纪律**：M0–M2 不投入图表像素级打磨；M3 前不上深度模型（C-AI-02）；M4 三条子线不得合并"一次验收"。

---

## 13. 验收清单（AC 汇总）

| 编号 | 对应功能 | 验收内容 | 自动化 |
|---|---|---|---|
| **AC-01** | 全局 | **每个平台**产物：安装/解压后 10 个页面 200（清单见附录 B.1）、全部 `/static/**` 200（大小写敏感环境）、核心 API 200、无控制台错误 | 是（逐平台矩阵） |
| AC-02 | 全局 | 任一结论文本可回溯 `model_version` + `feature_version` + `data_source` | 是 |
| AC-DASH-01 | F-DASH-01 | 空库显示空态；仿真数据有徽标；关注排序可解释 | 部分 |
| AC-EQ-01 | F-EQ-01 | 删除中间编码设备后新增不冲突；软删除后历史可查 | 是 |
| AC-EQ-02 | F-EQ-02 | 从设备页可下钻到历史诊断并回显完整判据 | 是 |
| AC-WARN-01 | F-WARN-01 | 连续越限仅 1 条预警；处理并超 cooldown 后才新增 | 是 |
| AC-WARN-02 | F-WARN-02 | 处理动作写审计（操作人/时间/备注/来源 IP） | 是 |
| AC-DIAG-01 | F-DIAG-01 | 同输入两次诊断结果一致 | 是 |
| AC-DIAG-02 | F-DIAG-01 | bad 数据 → "数据不足"而非误报 | 是 |
| AC-DIAG-03 | F-DIAG-02 | 结论含 ≥1 条判据 | 是 |
| AC-ANL-02 | F-ANL-02 | 大屏/分析/报告三处数字一致 | 是 |
| AC-REP-01 | F-REP-01 | 报告含元信息页脚（含平台信息）与免责声明 | 是 |
| AC-KB-01 | F-KB-02 | 无 LLM 时问答可正常返回模板答案 | 是 |
| AC-SYS-01 | F-SYS-01 | 修改阈值后预警判据随之变化 | 是 |
| AC-SYS-02 | F-SYS-04 | 人为改坏一个 vendor 文件名大小写后启动失败并列出缺失清单 | 是 |
| AC-SEC-01 | 全局 | 查看者写接口 403；匿名 `/api/**` 401 | 是 |
| AC-03 | 全局 | 重启后结论与模型版本一致，无重训副作用 | 是 |
| **AC-PKG-01** | 全局 | `nom --check` 在**每个平台**返回 0，无 TTY/无浏览器环境下正常退出 | 是（逐平台） |
| **AC-PKG-02** | F-SYS-05 | 容器重启后卷内数据完整（设备、诊断历史、预警、模型 registry） | 是 |
| **AC-PKG-03** | C-FE-01 | 故意将某静态资源改大小写差异，校验脚本在 Linux runner 上失败并点名该文件 | 是 |
| **AC-PKG-04** | F-SYS-04 | 无 `$DISPLAY` 环境下启动不尝试打开浏览器、不报错，仅打印地址 | 是 |
| **AC-PKG-05** | C-DATA-16 | 数据目录指向网络文件系统（用 `FakePlatform` 模拟）时拒绝启动并给出可操作提示 | 是 |
| **AC-PKG-06** | C-PKG-15 | Linux 服务：`systemctl start nom` 成功、健康检查绿、`systemctl restart` 后数据不丢、开机自启生效 | 半自动（实机脚本） |
| **AC-PKG-07** | C-PKG-15/16 | `nom-backup.timer` 触发后 `backups/` 新增文件；日志按 logrotate 策略轮转 | 半自动 |
| **AC-PKG-08** | C-SEC-04 | 绑 `0.0.0.0` 且认证关闭时启动被拒绝 | 是 |
| **AC-DATA-02** | C-DATA-17 | `LANG=C` 环境下中文设备名读写、报告导出、日志输出均为正确 UTF-8 | 是 |
| **AC-PKG-09** | F-SYS-06 / C-PKG-10 | `BUILD-INFO.txt` 与平台信息页含平台、架构、glibc 下限、系统库依赖、UPX 状态，且与实际一致 | 是 |
| **AC-DASH-02** | F-DASH-02 | 健康分布分桶计数之和 = 设备总数；趋势区间与 `/api/analysis/*` 聚合一致 | 是 |
| **AC-DASH-03** | F-DASH-03 | 各等级预警计数与 `/api/warnings` 按 level 聚合一致；空库全 0 | 是 |
| **AC-EQ-03** | F-EQ-03 | 新增/修改测点后 `quality` 接口返回对应测点；删除后历史质量仍可查 | 是 |
| **AC-DATA-01** | F-DATA-01 | 切换数据源后新诊断的 `data_source` 随之变化；非法或未注册数据源返回 400 | 是 |
| **AC-FEAT-01** | F-FEAT-01 | 同输入同 `feature_version` 输出一致；版本变更后新记录新版本，旧结论不受影响 | 是 |
| **AC-DET-01** | F-DET-01 | 黄金数据集：注入故障段召回率 ≥ 配置阈值，正常段误报率 ≤ 配置阈值；阈值来自配置非硬编码 | 是 |
| **AC-HEAL-01** | F-HEAL-01 | 正常段健康分 ≥ 配置下限；注入渐进故障后单调下降；权重之和 = 100 | 是 |
| **AC-HEAL-02** | F-HEAL-02 | 退化趋势斜率与注入退化速率同号；数据不足返回 `insufficient` 而非 0 | 是 |
| **AC-RUL-01** | F-RUL-01 | 有 run-to-failure 数据时 RUL 误差 ≤ 配置阈值且区间覆盖率 ≥ 配置下限；无数据时必须返回"不可估计"（TBD-18） | 是 |
| **AC-DIAG-04** | F-DIAG-03 | 相似案例返回 top-N 且含相似度与来源诊断 id；无历史返回空列表而非报错 | 是 |
| **AC-ANL-01** | F-ANL-01 | 利用率统计口径与检修记录一致；分析页/报告/设备 360 三处数字一致 | 是 |
| **AC-REP-02** | F-REP-02 | 导出 PDF 中文不乱码；页脚含元信息与免责声明；导出失败返回 507/500 并附 request_id | 是 |
| **AC-KB-02** | F-KB-01 | 关键词命中返回条目；无命中返回空；**完全离线**（无外网）可检索 | 是 |
| **AC-SYS-03** | F-SYS-02 | 查看者写接口 403；管理员可建/禁用账号；禁用后该用户所有会话立即失效 | 是 |
| **AC-SYS-04** | F-SYS-03 | 全部写操作有审计记录；审计不可经 API 删除/修改；可按操作人与时间区间查询 | 是 |
| **AC-PERF-01** | C-ARCH-19 | N 并发诊断下无 `database is locked`；写队列满时返回 429/503 而非超时；N 来自配置 | 是 |
| **AC-DATA-03** | C-PKG-17 | 备份产物含 manifest 与 sha256；WAL 未合并时备份仍完整；恢复后 Alembic 版本与 registry 校验通过 | 是 |
| **AC-SYS-05** | F-SYS-07 | 角色 × 受保护路由矩阵：查看者/运维员/管理员的允许与拒绝结果与配置矩阵一致；矩阵外路由默认 403 | 是 |
| **AC-SYS-06** | F-SYS-08 | 创建→登录→禁用→旧会话立即 401；改密后旧会话 401；软删用户不可登录但历史记录保留 | 是 |
| **AC-SYS-07** | F-SYS-09 | 认证/用户/预警/配置/导出/备份写入点均产生完整记录；`DELETE`/`UPDATE` 被数据库拒绝；队列满返回 503 且记录不丢 | 是 |
| **AC-DATA-04** | F-DATA-02 | 每条已发布 `/api/v1/**` 接口有 schema 断言；写方法返回 405；OpenAPI 导出可解析 | 是 |
| **AC-SYS-08** | F-SYS-10 | 注入偏差超阈值时 `/api/health` 与 `--check` 均非 0；无源时输出 `time_source=local` | 是 |
| **AC-DASH-04** | F-DASH-04 | `/wallboard` 返回 200、无控制台错误；轮播周期可断言；1920×1080 无滚动条；无写控件 | 是 |
| **AC-DASH-05** | F-DASH-05 | 1920/1366/768 三档截图无横向滚动；移动端视图无写入口 | 是 |
| **AC-DATA-05** | F-DATA-03 | 同场景、同种子两次生成的**全部产物**（Parquet + `schema.json` + `manifest.json`）sha256 一致；`generated_at` 取场景 `epoch_start`，运行时刻不写入产物；`schema.json` 含 `schema_version` 与 7 列定义；产物含 `quality` 列且取值域为五值；manifest 记录种子与各文件 sha256 | 是 |
| **AC-DATA-06** | F-DATA-04 | `GET /api/data-catalog` 返回时序/结构化/非结构化三类及各自存储规则；质量位取值域为五值；必备字段缺失时 `implemented=false` 且列出缺失字段；非结构化未落盘时如实标记而未伪造字段；`scripts/check_data_classification.py` 对同一现状返回非 0 | 是 |

> **覆盖闭合声明（v1.5）**：上表共 **53 条 AC 记录、53 个唯一编号**（其中 40 条记录对应 `F-xxx`，13 条为全局/约束类），已覆盖功能总表全部 **38 个 `F-xxx`**，满足 C-TEST-07。P2 功能（F-DIAG-03、F-REP-02、F-KB-01/02、F-DASH-05）的 AC 同样必须执行，不得以优先级为由豁免；若确需延期，走第 17 章豁免流程登记。

---

## 14. 风险与权衡

| 风险 | 影响 | 应对 |
|---|---|---|
| **glibc 下限与实际目标发行版不符** | 客户机器上直接无法启动（`GLIBC_2.xx not found`） | 在 **glibc ≤ 2.28** 的构建容器（manylinux_2_28 / rockylinux:8）中构建；Ubuntu 20.04 仅作运行验证；`BUILD-INFO.txt` 记录构建镜像与 `ldd --version`；不确定则改走容器部署 |
| **文件大小写不一致** | Windows 正常、Linux 页面 200 但图表不显示，极难自查 | C-FE-01 大小写精确校验 + Linux runner 执行（AC-PKG-03） |
| **数据目录落在网络盘** | SQLite 静默损坏或锁永不释放 | C-DATA-16 启动拒绝（AC-PKG-05）；容器卷禁止 NFS |
| **`/tmp` 挂 `noexec`** | onefile 无法执行且报错不直观 | 采用 onedir（C-PKG-01）；文档给 `TMPDIR` 覆盖说明 |
| **locale 非 UTF-8** | 中文乱码、路径异常 | C-DATA-17 强制 UTF-8；systemd 显式 `LANG` |
| **误以 root 运行** | 权限过大、数据文件属主混乱 | C-ARCH-18、C-SEC-08；unit 与镜像均设 `User` |
| **`ProtectSystem=strict` 漏配写路径** | 启动即失败，报错指向权限而非配置 | 部署文档列为最常见排障点；AC-PKG-06 覆盖 |
| **日志无轮转撑爆磁盘** | 服务不可用 | C-PKG-16；logrotate 或 journald |
| **只测一平台就宣称双平台支持** | 交付事故 | C-SCOPE-06 + C-TEST-06 逐平台冒烟 |
| 仿真数据无法代表真实设备 | 客户信任度低 | 界面标记模拟数据；`DataSource` 可替换；尽早接真实数据（TBD-02） |
| 阈值缺乏现场依据 | 误报率高被弃用 | 规则数据化 + 专家校准 + `sustain/cooldown` |
| 深度模型无真实数据支撑 | 复杂度上升但收益不可验证 | C-AI-02 前置门槛 |
| 单机形态限制并发 | 无法支撑全厂使用 | 明确 L2 定位；L3 另行立项 |
| 交付体积与 LLM 需求冲突 | 破坏轻量分发卖点 | LLM 作为可选组件，默认不打包 |
| 综合结论被误用于保护动作 | 安全与合规风险 | C-SCOPE-01 三处声明 + 权限分层 + 报告免责 |
| **单进程写争用导致 `database is locked`** | 诊断失败、审计丢失、接口 500 | C-ARCH-19 单写者 + 有界写队列；AC-PERF-01 并发压测；队列满返回 429/503 |
| **认证实现与约束脱节** | AC-SEC-01 / AC-SYS-03 无法通过，交付受阻 | C-SEC-10~12 + 6.3 认证接口 + 4.2 表字段；会话/CSRF 契约测试进 CI |

---

## 15. 附录

### A. 配置骨架（`config/default.yaml`，v1.1 增平台相关项）

```yaml
app:
  name: NOM
  version: 1.2.0
  listen_host: 127.0.0.1          # 容器内可 0.0.0.0，须强制认证（C-SEC-04）
  listen_port: 8080
  strict_port: false              # 服务/容器模式由 unit/CMD 强制 true（C-ARCH-20）
  open_browser: auto              # auto | always | never；auto 依 Platform.can_open_browser()
  trust_forwarded_headers: false  # 反代部署时置 true（C-API-11）

platform:
  data_dir: null                  # null = 由 Platform 默认（XDG / %APPDATA% / /var/lib）
  config_dir: null
  log_dir: null
  forbid_network_fs: true         # C-DATA-16

data:
  db_path: "${DATA_DIR}/db/nom.db"
  ts_dir: "${DATA_DIR}/ts"
  retention_days: 90
  backup_dir: "${DATA_DIR}/db/backups"
  backup_keep: 7
  quality_gate:
    range_check: true
    jump_rate_limit: 0.25
    flatline_points: 10

diagnosis:
  confidence: {high: 0.75, low: 0.45}
  min_valid_sensors: 4
  health_weights: {anomaly: 30, fault_prob: 25, life_consumed: 25, rul_low: 20}

rules:
  dir: config/rules
  default_cooldown: 30m
  default_sustain_points: 3

analysis:
  target_efficiency: 0.92
  annual_hours: 8760
  electricity_price: 0.65
  carbon_factor: 0.785

logging:
  level: INFO
  json: true
  file_rotate: {max_bytes: 52428800, backup_count: 14}
  target: file                    # file | journal | stdout

auth:
  enabled: true
  session_timeout_minutes: 60
  cookie_name: nom_session
  cookie_secure: auto              # auto：按实际协议判定；反代 TLS 时为 true（C-SEC-10）
  csrf_enabled: true               # C-SEC-11
  max_failed_attempts: 5           # C-SEC-12
  lockout_minutes: 15
  bootstrap_admin: random          # 首启生成一次性口令；禁止固定默认口令（C-SEC-12）

concurrency:                       # C-ARCH-19
  write_queue_max: 1000
  write_queue_timeout_ms: 2000
  diagnosis_parallel: 2
```

### B. 目录结构（v1.1）

```
nom/
├── pyproject.toml  README.md  CHANGELOG.md  BUILD-INFO.txt(template)
├── config/{default.yaml, rules/}
├── deploy/                                   # ← v1.1 新增
│   ├── systemd/{nom.service, nom-backup.service, nom-backup.timer}
│   ├── logrotate/nom
│   ├── nginx/nom.conf
│   ├── docker/{Dockerfile, compose.yaml}
│   └── linux/{install.sh, nom.desktop}
├── docs/{adr/, 数据字典.md, 术语表.md, 故障模式库.md,
│         用户手册.md, 部署说明-Windows.md, 部署说明-Linux.md,
│         演示脚本.md, 验收清单.md}            # ← 分平台部署文档
├── src/nom/
│   ├── domain/{equipment.py, fault_taxonomy.py, rules.py,
│   │           detection/, health/, prognostics/, units.py, dto.py}
│   ├── application/{run_diagnosis.py, generate_warnings.py,
│   │               build_report.py, dashboard.py, self_check.py,
│   │               auth.py, users.py, write_queue.py}   # ← v1.2：认证与单写者
│   ├── ports/{data_source.py, clock.py, id_gen.py, model_registry.py,
│   │         repositories.py, event_bus.py, session_store.py,
│   │         platform.py}                    # ← v1.1 新增 Platform；v1.2 新增 SessionStore
│   ├── adapters/{simulated.py, replay.py, live_file.py, sqlite_repo.py,
│   │            parquet_ts.py, sklearn_models.py,
│   │            platform_windows.py, platform_linux.py, platform_fake.py,
│   │            session_sqlite.py}                     # ← v1.2 新增会话存储
│   ├── features/{windows.py, version.py}
│   ├── api/{equipment.py, diagnosis.py, warnings.py, analysis.py,
│   │        reports.py, kb.py, system.py,
│   │        auth.py, users.py, data_sources.py}        # ← v1.2 新增认证/用户/数据源
│   ├── pages/routes.py
│   ├── db/{models.py, session.py, migrations/}
│   ├── cli.py                                # ← v1.1 新增（--check 等）
│   └── bootstrap.py
├── static/{css/, js/, vendor/(+VERSIONS.md)}
├── templates/
├── datasets/{scenarios/, generated/}
├── tests/{unit/, component/, contract/, golden/, e2e/, package_smoke/,
│         platform/}                         # ← platform/ 放 FakePlatform 分支测试
└── scripts/{train.py, evaluate.py, gen_dataset.py, check_static.py,
            package.py, seed.py}
```

### B.1 页面路由清单（AC-01 / C-TEST-06 的"10 个页面"，v1.2 新增）

| # | 路由 | 页面 | 主要功能 |
|---|---|---|---|
| 1 | `/login` | 登录 | F-SYS-02、安全定位声明 |
| 2 | `/dashboard` | 首页态势 | F-DASH-01/02/03 |
| 3 | `/equipment` | 设备台账 | F-EQ-01 |
| 4 | `/equipment/{id}` | 设备 360 | F-EQ-02/03、F-HEAL-01/02、F-RUL-01、F-DIAG-03 |
| 5 | `/warnings` | 预警待办 | F-WARN-02 |
| 6 | `/diagnosis/{id}` | 诊断详情 | F-DIAG-01/02 |
| 7 | `/analysis` | 分析与节能 | F-ANL-01/02 |
| 8 | `/reports` | 报告 | F-REP-01/02 |
| 9 | `/settings` | 设置（含账号权限、审计、数据源） | F-SYS-01/02/03、F-DATA-01 |
| 10 | `/self-check` | 自检与平台信息 | F-SYS-04/05/06 |

> 冒烟脚本必须逐一访问上述 10 个路由并断言 200；`/settings` 下的账号、审计、数据源为同页 Tab，不单独计入页面数。新增页面必须同步更新本表并调整 AC-01。

### C. 从 v1.1 升级到 v1.2 的落地顺序（若已在建）

1. **`--check` 拆分只读探测与启动动作**：抽出 `self_check` 纯探测函数，正常启动再执行迁移/播种/后台任务；补"`--check` 前后数据目录无变化"的断言（C-ARCH-16、C-OBS-07）。
2. **`Platform` 端口补齐 5 个方法**：`arch()`、`glibc_version()`、`is_container()`、`is_readonly_root()`、`locale_is_utf8()`；`FakePlatform` 增加 glibc 低于下限、只读根两个分支（C-ARCH-13、C-TEST-10）。
3. **认证会话落地**：`session` 表 + `SessionStore` 端口 + `/api/auth/*`、`/api/users`、`/api/roles`；首启随机口令与强制改密；CSRF 中间件（C-SEC-10~12、6.3）。
4. **规则版本链**：`rule.version` + `content_sha256`，迁移脚本回填旧规则；`diagnosis`/`warning` 增加 `rule_version` 并落库（C-DATA-02、AC-02）。
5. **单写者队列**：`application/write_queue.py`，所有业务写收口；补并发诊断压测（C-ARCH-19、AC-PERF-01）。
6. **严格端口**：systemd unit、容器 CMD、compose 全部加 `--strict-port`；桌面模式保留漂移并打印实际地址（C-ARCH-20）。
7. **CI 构建基座切换**：Linux 产物改在 glibc 2.28 容器构建，Ubuntu 20.04 降级为运行验证；`BUILD-INFO.txt` 记录构建镜像与 `ldd --version`（NFR-PKG-02、AC-PKG-09）。
8. **备份与页面清单**：SQLite 在线备份 API + manifest + 恢复校验；按附录 B.1 的 10 个路由生成冒烟清单（C-PKG-17、AC-DATA-03、AC-01）。

> 以上 8 项是 v1.2 的全部增量，均为"修正既有设计"而非新增能力；不得与 M0–M4 的功能开发混在同一验收批次中。

### D. 需实测确认、不得凭推测填写的项

以下项目在文档中留白为 `«TBD»` 或需实测固化，**不得由文档作者凭经验填写**：

| 项 | 需确认内容 | 确认方式 |
|---|---|---|
| glibc 下限 | 实际构建产物要求的最低 glibc 版本，以及构建镜像自身的 glibc | 在目标发行版上 `./nom --check` 或 `ldd --version` 比对；`objdump -T` 查符号版本；记录构建镜像 digest |
| 冷启动时间 | NFR-PERF-04 各平台实际值 | 干净机器 3 次取中位数 |
| PyInstaller 对 sklearn/scipy 的收集行为 | 是否需要额外 `hiddenimports`/`binaries` | 逐版本试打包 + 冒烟 |
| 容器基础镜像 digest | `python:3.11-slim` 具体 digest（TBD-17） | `docker pull` 后 `docker inspect` |
| 认证默认参数 | 会话超时、锁定阈值、CSRF 策略是否满足现场运维习惯 | 与安全负责人确认（TBD-11 同批） |
| RUL 数据前提 | `run_to_failure_*` 场景是否覆盖目标故障模式（TBD-18） | 数据集 manifest 与退化函数评审 |
| 交付体积上限 | 实测是否 ≤ TBD-15 默认值（onedir 150 MB / 镜像 600 MB） | 打包后实测 |
| 系统库依赖清单 | `libgomp1`、`libstdc++6` 等是否必需 | `ldd` 扫描产物 |
| Linux 实机 systemd 行为 | `ProtectSystem=strict` 组合下的写权限边界 | 实机验证 |

---

**文档结束。** 本文档为 v1.5 完整版，可直接替换 v1.4 / v1.3 / v1.2 / v1.1 / v1.0 纳入仓库；本次修订清单见文首"v1.5 变更摘要"。所有平台相关结论均标注了验证方式（第 15 章 D），未将未实测数值写成既定事实。如需，我可以继续产出：①`ports/platform.py` + 两份实现 + `FakePlatform` 的可运行骨架；②`scripts/package.py` 平台分支 + CI matrix YAML；③`deploy/` 全套文件（systemd / logrotate / nginx / Dockerfile / compose）的可直接使用版本。
