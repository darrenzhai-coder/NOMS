# 大屏三维集成方案（NOM-UI-PLAN-002）

> 本文是 `docs/ui-beautification-proposal.md`（NOM-UI-PROP-001）的 **v2.0 新增章节**，用于**取代**原 §4.2 的 M1~M8 局部思路与 §5.1 的 P2-2/P2-3 排期口径。
> 核心变化：**三维不再是首页的一个面板，而是大屏 `/wallboard` 的主体承载层**；全部业务信息以中等透明度浮窗叠加其上，同屏不切页。

| 项 | 内容 |
|---|---|
| 版本 | v1.0（2026-11-16） |
| 状态 | **待你确认后实施**（本文件只含方案与步骤，不含代码改动） |
| 关联 | `F-DASH-06`（既有三维只读）、**待新增 `F-DASH-07`**、`AC-DASH-06`、`ADR-0013`、`C-SCOPE-01`、`C-FE-01/05/07`、`ADR-0006` |
| 前置 | 主文档需升 **v1.11** 新增 `F-DASH-07` + `AC-DASH-07`（C-GEN-01） |

---

## 1. 模型注册表取证（已核实）

| 项 | 实测值 | 来源 |
|---|---|---|
| 注册表 | `static/models/equipment_mapping.json`，**schemaVersion 2.1**，2633 行 | 已读 |
| 场景/模型 | `NuclearPlant` / `nuclear_plant.glb`（**24 500 192 B ≈ 24.5 MB**） | 已读 |
| 设备总数 | **183 台**，83 种 `equipmentType` | 脚本统计 |
| 区域分布 | NIS 29 / CIS 21 / ELS 43 / CWS 12 / AUX 59 / ADM 19（共 6 区） | 脚本统计 |
| 关键字段 | `modelObjectName`、`equipmentId`、`equipmentName`、`equipmentType`、`area`、`monitoringEnabled`、`equipmentStatus`、`collection`、`monitoringAnchors` | 已读 |
| 锚点 | **27 台**有 `monitoringAnchors`（Interaction / Sensor_Environment / Sensor_Pressure / Sensor_Temperature / Sensor_Vibration / Warning） | 脚本统计 |
| 坐标 | Blender Z-up，导出 glTF **Y-up 米制** | 注册表 `coordinateSystem` |
| 相机预设 | `views.json`，**14 个**（`positionGlb`/`targetGlb`/`fovDegrees`/`near`/`far`） | 脚本统计 |
| 别名映射 | `device_alias_mapping.json`：`homepageFocus` **5** 台 + `aliases` **13** 个，含 `resolutionOrder`（设备码→equipmentId→modelObjectName→未建模） | 已读 |
| 碰撞代理 | `collision_proxies.glb`（防穿模） | 已入库 |

**模型标识三级体系**：`deviceCode`（展示码，如 `RCP-001`）→ `equipmentId`（资产号，如 `NIS-REB-005`）→ `modelObjectName`（场景节点名，如 `Reactor_Coolant_Pump_001`）。

**加载方式（复用现有链路）**：`NOM3D`（three r169 IIFE bundle）→ `GLTFLoader` → `plant3d_mapping.js` 三级索引 → `OrbitControls` + `plant3d_camera.js`（聚焦/防穿模）→ `plant3d.js` 生命周期。

> **路径与字段均明确，无待确认项。** 唯一注意：`equipmentStatus` 在注册表中**全部为 `unknown`**，不得当作实时状态渲染（沿用 `F-DASH-06` 红线）。

---

## 2. 口径与目标（依据 2026-11-16 答复）

| 编号 | 口径 | 结论 |
|---|---|---|
| A | 「一个界面包含所有内容」 | **同屏不切页；允许信息卡内部纵向滚动**（完整明细保留在卡内） |
| B | 「中透明度浮窗」 | **不透明度 72%~85%**：浅色 `rgba(255,255,255,0.82)` + 深色文字；深色 `rgba(17,24,39,0.72)` + 浅色文字；`backdrop-filter: blur(10px)` |
| C | 渲染器 | **复用 `plant3d.js` + `mode="wallboard"`**，共享映射/相机/销毁逻辑 |
| D | 状态着色 | **本轮包含**；需先升主文档补 `F-DASH-07` + `AC-DASH-07` |
| E | 分辨率 | **1920×1080 基准**，2560×1440 / 3840×2160 等比缩放；≤1600 紧凑布局 |
| F | 布局 | **左右双栏 + 底栏**，中央模型无遮挡区 **≥40% 屏宽**（1920 下 ≥768px） |
| G | 交互 | 悬停高亮；**点击 → 相机聚焦 + 右栏设备卡切换**；支持 `views.json` 预设巡览 |

**明确不做**：多页面/多视图切换、轮播自动切页、三维下发任何操作指令、用颜色替代文字结论。

---

## 3. 总体架构（五层）

```
┌ z=20 顶栏：品牌 / 时间 / 连接状态 / 视角预设下拉 / 巡览开关 ──────────────┐
│                                                                        │
│  z=10 左栏 22vw        z=0 三维画布（全屏铺满）        z=10 右栏 22vw   │
│  ┌────────────┐                                    ┌────────────┐    │
│  │ KPI 2×2    │        canvas（24.5MB GLB）         │ 关注设备Top5│    │
│  │ 区域健康   │        OrbitControls + Raycaster    │ 选中设备卡  │    │
│  │ 预警等级   │                                    │（可滚动）  │    │
│  └────────────┘                                    └────────────┘    │
│                                                                        │
│  z=10 底栏 18vh：健康趋势 / 预警趋势（双图并排）                        │
├ z=30 页脚：免责声明 + 只读模式 ────────────────────────────────────────┤
└────────────────────────────────────────────────────────────────────────┘
```

| 层 | 实现 | 关键约束 |
|---|---|---|
| 画布层 | `<canvas>` 绝对定位，`inset: 0`，`z-index: 0` | 常驻、无折叠、自动加载 |
| 浮窗层 | `.wb-overlay`（`pointer-events: none`）+ `.wb-panel`（`pointer-events: auto`） | **只有面板拦截事件，空白区穿透给模型** |
| 顶栏 | 半透明同规格浮窗，高 6vh | 不遮挡模型中央区 |
| 底栏 | 双图并排，高 18vh | 图表在浮窗内渲染 |
| 弹层 | 设备详情抽屉 / 预设菜单 | `z-index` 30，Esc 关闭 |

**层级（复用 token）**：`--z-nav:50` 不使用；新增 `--z-wallboard-canvas:0`、`--z-wallboard-panel:10`、`--z-wallboard-bar:20`、`--z-wallboard-popup:30`、`--z-toast:1000`（已有）。

---

## 4. 视觉规范：透明度、可读性与操作性的平衡

### 4.1 浮窗样式（浅色为默认）

| 属性 | 浅色 | 深色 |
|---|---|---|
| 背景 | `rgba(255,255,255,0.82)` | `rgba(17,24,39,0.72)` |
| 模糊 | `backdrop-filter: blur(10px)` | 同左 |
| 边框 | `1px solid rgba(255,255,255,0.55)` | `1px solid rgba(255,255,255,0.10)` |
| 阴影 | `--shadow-lg` | `--shadow-lg` |
| 圆角 | `--radius-lg`（12px） | 同左 |
| 正文色 | `var(--color-text)` `#1f2937` | `#f3f4f6` |
| 次要色 | `var(--color-text-light)` | `#9ca3af` |

**对比度核算（依据 WCAG）**：`#1f2937` on 0.82 白（等效 `#f7f8fa`）≈ **13:1**；`#f3f4f6` on 0.72 深灰（等效 `#2b3038`）≈ **11:1**，均高于 AA 4.5:1 与 AAA 7:1。**透明度降低到 0.72 以下会使中等灰文字跌破 4.5:1，因此下限锁定 0.72。**

### 4.2 可读性与可操作性的四条平衡规则

1. **中央留白**：左右栏各 22vw、底栏 18vh，中央无遮挡 ≥40% 屏宽；1920 下模型操作区 ≥768×560px。
2. **事件穿透**：浮窗容器 `pointer-events:none`，面板 `pointer-events:auto`；模型拖拽/滚轮缩放不被浮窗吞掉。
3. **信息降级而非遮挡**：窄屏时左栏 KPI 由 2×2 降为 2×1 紧凑条，右栏设备卡收起为「展开」按钮；**不通过加深不透明度解决拥挤**。
4. **动效克制**：浮窗仅做 150ms 淡入；巡览与聚焦用 `--ease-standard`；`prefers-reduced-motion` 下自动关闭巡览与过渡。

### 4.3 状态着色（F-DASH-07）的三通道约束

- 颜色仅映射到材质 `emissive`（不改变 `opacity`），图例常驻右栏底部。
- **颜色 + 图例 + 文字**三者必须同时存在：`fault` 红 / `risk` 红（空心标）/ `degraded` 黄 / `healthy` 绿 / `unknown` 灰。
- `unknown` **不得隐藏、不得折叠**（183 台初始全为 unknown，若隐藏则大屏空场）。
- 实时状态以浮窗文字为准，三维颜色只作空间索引。

---

## 5. 分辨率适配方案

| 视口 | 策略 |
|---|---|
| **3840×2160** | `rem` 基准 18px + `clamp()`；`renderer.setPixelRatio(min(dpr, 1.25))`；关闭阴影与 FXAA；左右栏各 20vw，底栏 16vh |
| **2560×1440** | 基准 17px；`pixelRatio ≤1.5`；左右栏 21vw，底栏 17vh |
| **1920×1080（基准）** | 基准 16px；左右栏 22vw，底栏 18vh；中央 ≥40vw |
| **1600×900 及以下** | 紧凑模式：KPI 单行 5 项、右栏设备卡折叠、底栏仅保留趋势图；**低于 1280 提示"建议 1920×1080"并退化为纯浮窗视图（不加载 3D）** |

实现：统一 `html { font-size: clamp(14px, 0.833vw, 18px) }`（1920 恰为 16px）；布局用 `grid-template-columns: 22vw 1fr 22vw` + `minmax()`；断点 `@media (max-width: 1600px)`、`(max-width: 1280px)`。

---

## 6. 交互设计

| 交互 | 行为 | 性能/边界 |
|---|---|---|
| 悬停设备 | 描边高亮（复用 `BoxHelper`），右栏顶部显示设备名 | 鼠标移动 100ms 节流；不触发相机动画 |
| 点击设备 | 相机平滑聚焦（`focusOnEquipment`，含防穿模）+ 右栏设备卡切换为该设备（名称/区域/健康分/活跃预警/最近诊断/跳转 360） | 拖拽位移 >5px 或时长 >300ms 不判定为点击（沿用 P2-1） |
| 预设巡览 | 顶栏下拉选择 `views.json` 14 个预设；"巡览"开关按 15s 自动切换 | 巡览时禁用射线拾取；`reduced-motion` 默认关闭 |
| 旋转/缩放 | `OrbitControls`，限制 `minDistance/maxDistance`、`maxPolarAngle`（不钻地） | 缩放不做每帧重绘以外的额外计算 |
| 卡片内滚动 | 右栏设备卡 `overflow-y: auto`（口径 A） | 滚动不触发相机变化；滚动链不外溢 |

**只读边界**：点击仅切换展示与相机，不提供确认/消除/下发；页脚保留免责声明。

---

## 7. 适用场景与不适用场景

| 适用 | 说明 |
|---|---|
| 集控室/展厅大屏 | 1920~4K 常驻展示，全局态势 + 空间定位 |
| 交接班/汇报 | 单屏讲清"哪里异常、什么设备、什么趋势" |
| 培训讲解 | 预设巡览 + 区域视角 |

| 不适用 | 原因 |
|---|---|
| 笔记本/移动端 | 24.5MB GLB + 全屏渲染不划算，退化为浮窗列表视图 |
| 安全级操作 | 三维永不作为操作入口（`C-SCOPE-01`） |
| 深度诊断 | 仍需设备 360 / 诊断详情页 |

---

## 8. 性能与兼容性

| 项 | 措施 | 验收 |
|---|---|---|
| 首屏 | 24.5MB GLB：进度条 + 失败重试 + `fetch` 30s 超时；渲染完成前浮窗先内容后置灰 | 局域网首屏 <3s（实测记录，不预设） |
| 帧率 | **脏渲染**：仅交互/相机动画/巡览时绘制；`visibilitychange` 暂停；`IntersectionObserver` 移出视口暂停 | 单帧 ≤16ms（`renderer.info` 采样） |
| 4K 压力 | `pixelRatio` 上限 1.25–1.5；关闭阴影/FXAA；`antialias` 按 dpr 动态 | 4K 下不出现持续掉帧 |
| 内存 | `destroy()` 释放 geometry/material/texture；SPA 切页走 `__nomPlant3DCleanup` | 反复进出 5 次内存不单调上升 |
| 兼容 | WebGL 不可用 → **纯浮窗降级**（不白屏）；无 WebGL2 用 WebGL1 路径 | 用 `isWebGLAvailable()` 判定 |
| 离线 | 全部本地资源，无 CDN | 断网可加载 |

---

## 9. 实施步骤（S0~S8）

| 步骤 | 内容 | 依赖 | 工时 |
|---|---|---|---|
| **S0 文档升版（阻塞）** | 主文档升 **v1.11**：新增 `F-DASH-07`（大屏三维态势与浮窗集成，只读）+ `AC-DASH-07`；`ADR-0013` 增补"wallboard 模式"决策或新增 `ADR-0022`；`dev-plan` 新增 `M4-11` | 你批准本方案 | 0.5 人日 |
| **S1 渲染器模式** | `plant3d.js` 支持 `data-mode="wallboard"`：全屏铺满、无折叠、自动加载、禁用折叠按钮、暴露 `setPreset(name)`、`pickAt(clientX,Y)` | S0 | 1 人日 |
| **S2 大屏骨架重构** | `wallboard.html` 改为 `canvas + overlay`；移除 3 个 `carousel-slide` 与指示器；KPI/图表 DOM 迁入浮窗；保留 `loadData/轮询/断线` 逻辑 | S1 | 1.5 人日 |
| **S3 浮窗视觉规范** | 新增 `--wb-*` token 与 `.wb-panel/.wb-bar` 组件；浅/深两套；`pointer-events` 处理；对比度断言 | S2 | 1 人日 |
| **S4 状态着色（F-DASH-07）** | 复用 `/api/equipment` 的 `healthScore` → 材质 `emissive`；图例；unknown 灰不隐藏；开关（默认开） | S0、S3 | 1.5 人日 |
| **S5 点选联动 + 预设巡览** | 复用 P2-1 拾取；右栏设备卡；`views.json` 下拉 + 15s 巡览 | S1、S3 | 1.5 人日 |
| **S6 性能与降级** | 脏渲染、可见性暂停、dpr 自适应、WebGL 降级视图 | S2 | 1 人日 |
| **S7 分辨率适配** | rem/clamp 基准、2K/4K 断点、≤1600 紧凑、≤1280 纯浮窗 | S3 | 0.5 人日 |
| **S8 测试与验收** | 更新 `test_wallboard.py`（移除轮播断言，改为"单屏无切页 + 浮窗存在 + 中央无遮挡"）；新增 3D 静态断言；三档截图；全量回归 | S2~S7 | 1 人日 |

**合计约 10 人日**（不含 S0 之后的评审往返）。**算法改动 0**：仅消费既有 `healthScore` 与预警数据。

### 关键改动文件清单

| 文件 | 动作 |
|---|---|
| `templates/wallboard.html` | 重构为 canvas + overlay（当前 487 行，轮播段删除） |
| `static/css/pages.css` | 新增 `.wallboard-3d`/`.wb-*` 命名空间（与首页 `.plant3d-*` 隔离） |
| `static/css/tokens.css` | 新增 `--z-wallboard-*`、`--wb-panel-bg/--wb-panel-bg-dark` |
| `static/js/plant3d.js` | 增加 `wallboard` 模式与 `setPreset/pickAt` |
| `static/js/wallboard3d.js`（可选） | 若 `plant3d.js` 超 900 行则拆出浮窗联动逻辑 |
| `src/nom/api/routes/pages.py` | `asset_files` 增加新增 JS/CSS |
| `docs/dev-plan.md` | 新增 M4-11 |
| 主文档 | v1.11 + F-DASH-07 / AC-DASH-07 |

---

## 10. 验收标准（可自动断言）

1. `/wallboard` 加载后存在 `<canvas data-wallboard-canvas>` 且 `.carousel-slide` 数量为 **0**。
2. 1920×1080 下 `canvas` 覆盖视口；中央无遮挡宽度 ≥40vw（用 `getBoundingClientRect` 断言）。
3. 浮窗计算样式：`background-color` 的 alpha ∈ [0.72, 0.85]；`backdrop-filter` 含 `blur`。
4. 点击模型设备（模拟 pointerdown/up 同点）→ 右栏 `[data-selected-equipment]` 文本变化，且相机动画启动。
5. `views.json` 14 个预设全部可选，切换后相机位置变化。
6. 状态着色：至少 3 种 `emissive` 颜色出现；图例含 `unknown`；`unknown` 设备数 > 0（初始 183）。
7. 4K/2K/1920/1600 四档无横向滚动；≤1280 时不请求 GLB。
8. WebGL 禁用时页面仍有 KPI/趋势/设备列表（降级可用）。
9. 全量回归：`pytest tests/ --ignore=e2e --ignore=package_smoke` 保持 0 failed；e2e 更新后全绿。
10. 性能采样：空闲 10s 内 `renderer.info.render.frame` 不增长（脏渲染生效）。

---

## 11. 风险与应对

| 风险 | 等级 | 应对 |
|---|---|---|
| 4K 全屏 24.5MB 模型掉帧 | 中 | dpr 上限 + 关闭阴影 + 脏渲染；必要时 4K 降为 2K 渲染再放大 |
| 浮窗遮挡导致模型难操作 | 中 | `pointer-events` 分层 + 中央 ≥40vw + 窄屏折叠面板（不加深不透明度） |
| 状态着色触碰"不得仅靠颜色"红线 | **高** | 三通道强制：颜色+图例+文字；`unknown` 不隐藏；评审复核 |
| 移除轮播破坏既有 e2e | 中 | S8 同步把"轮播 10s"改为"单屏无切页"新断言，并在文档记录变更理由（**属功能变更，非降标**） |
| 大屏信息密度过高 | 中 | 口径 A 允许卡片内滚动；KPI 仅保留 5 项；趋势图降为简版 |
| `equipmentStatus` 全 unknown 被误读 | **高** | 图例明确"未登记"，浮窗显示"状态未登记"，禁用实时状态措辞 |
| `plant3d.js` 继续膨胀 | 低 | 超过 900 行则拆 `wallboard3d.js` |

---

## 12. 待确认

| 编号 | 事项 | 状态 |
|---|---|---|
| Q-W-01 | 本方案是否批准（批准后执行 S0 主文档升 v1.11 + F-DASH-07） | **待确认** |
| Q-W-02 | 大屏是否需要保留"自动轮巡视角"（15s 切换预设）作为默认行为 | 待确认（默认关闭更稳） |
| Q-W-03 | 深色大屏主题是否需要（默认仅浅色，深色 token 预留） | 待确认 |
| Q-W-04 | 状态着色默认开关（默认开，图例常驻） | 待确认 |