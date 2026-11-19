# ADR-0013：厂区三维视图与设备定位的前端实现方式

| 项 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-09 |
| 决策人 | 技术负责人 |
| 关联 | C-GEN-01、C-GEN-02、F-DASH-06、AC-DASH-06、Q-3D-04、Q-3D-05、Q-3D-06、T-27 |

## 背景

用户要求在首页 `/dashboard` 接入 `NuclearPlant3D_Delivery_v1.2` 厂区三维模型，并支持"点击设备名称后相机平滑聚焦到对应设备"。交付包提供：

- `nuclear_plant.glb`：23.4MB，872 节点 / 626 网格 / 44 材质，0 贴图、0 动画、0 glTF 扩展，**不需要 Draco**；
- `equipment_mapping.json`：183 条设备/建筑记录，含 `equipmentId`、`modelObjectName`、`monitoringAnchors`；
- `device_alias_mapping.json`：首页 5 台关注设备 + 13 个常用 drill-down 设备的显式映射（v1.2 新增）；
- `views.json`：14 个相机预设（glTF Y-up 米制）；
- 交付方已用 **three.js r169** 的 `GLTFLoader` 做无头加载验证（183/183 ID、162/162 锚点、14/14 视图、172/172 extras.equipment_id 一致）；
- 验收报告（`docs/acceptance_report.md`）确认全部 12 项交付要求通过，模型可直接作为数字孪生基础。

约束来自现有实现，而非偏好：

1. 前端无框架，`static/js/app.js` 以 IIFE + `class App` 实现渐进式 SPA；
2. 页面脚本由 `_runScripts()` 从 `<template id="page-scripts">` 提取后动态插入，**只复制 `src` 或 `textContent`，不复制 `type`/`defer`/`async`**；
3. 页面脚本被包成 `(function(){...})()`，禁止依赖顶层 `let/const` 跨次执行；
4. 交付链不含 Node/npm，运行时不联网；
5. 现有 8 台演示设备（`RCP-001` 等）与模型 183 条 `equipmentId` **体系不重合**，对应关系无依据 → **v1.2 已补全首页 5 台显式映射**（见下）。

不决策的后果：三维能力无法进入 F/AC 体系（违反 C-GEN-01），或被迫采用与现有脚本机制不兼容的 ESM 方案，导致 SPA 切页后整页脚本报错。

## 决策

**在 `/dashboard` 内嵌只读三维视图；Three.js 锁定 r169，以一次性本地构建的 IIFE bundle 入库；模型与映射静态存放于 `static/models/`；设备定位严格按映射精确匹配。**

适用范围与实现要点：

1. **承载页**：`/dashboard`，区块位于 `.dashboard-main` 之后、`.dashboard-bottom` 之前；不新增路由、不改导航与 `PAGES`。
2. **依赖形态**：`static/js/vendor/three/three.bundle.min.js`，IIFE，暴露 `window.THREE`，内含 `GLTFLoader` 与 `OrbitControls`；同时入库 `LICENSE`（MIT）。
3. **构建方式**：仅开发期一次性构建，产物入库；CI 与交付产物**不需要 Node**。构建入口逻辑：

   ```js
   import * as THREE from 'three'
   import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
   import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
   // 模块命名空间对象不可扩展，必须浅拷贝后再挂 addon
   window.THREE = Object.assign({}, THREE, { GLTFLoader, OrbitControls })
   ```

   命令：`npx esbuild entry.js --bundle --minify --format=iife --outfile=three.bundle.min.js`。
4. **资产位置**：`static/models/{nuclear_plant.glb,equipment_mapping.json,views.json,collision_proxies.glb}`，原样入库、不改写；随 `static/**/*` 进入 onedir 产物。
5. **加载时机**：首页五个数据接口渲染完成后自动加载；`localStorage["nom.plant3d.autoload"]="0"` 时改为手动按钮触发；设置页新增「显示」分组提供开关。
6. **定位规则**：`equipmentId` → `equipmentMapping.equipment[].modelObjectName` → `scene.getObjectByName()`；未登记、节点缺失、名称重复三种情况分别提示，相机不移动，**禁止按名称相似度猜测**。
7. **只读边界**：无写接口、无控制通道、无工单下发；模型 `equipment_status`（恒为 `unknown`）不得渲染为实时状态；高亮仅用中性色，禁止复用故障/风险色板。
8. **生命周期**：`window.__nomPlant3DCleanup` 挂入 `app.js::_cleanupPageState()`，释放 rAF、`AbortController`、`ResizeObserver`、控制器、几何/材质/纹理、WebGL 上下文与 DOM。

**明确不做**：新增 `/plant` 独立页；`/equipment` 与 `/wallboard` 的联动；三维场景内浮动设备标签；实时状态注入；模型编辑；移动端自动加载。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| importmap + ESM `vendor/three.module.js` | `_runScripts` 不复制 `type`，SPA 切页后模块脚本按经典脚本执行，`import` 直接语法错误；且 importmap 必须在模块解析前存在，动态注入不受支持 |
| 运行时 CDN 或任何联网加载 | 违反"运行时不联网"红线，核电内网无外网 |
| 新增独立 `/plant` 页面 | 需同步改 `_NAV_PAGES` 与 `PAGES`、页面清单与导航测试，改动面最大，与"最小改动"冲突 |
| 模型放 `data_dir` 并新增受保护只读路由 | 可鉴权、可不撑大包体，但需后端改动与额外 F 编号；本期取最小改动，体积与鉴权风险登记为已知项 |
| 按设备中文名称模糊匹配模型节点 | 现有设备名与模型名不完全一致，模糊匹配会产生错误定位，违反"不编造、不猜测"原则 |

## 后果

正面：

- 首页获得厂区空间定位能力，点击设备名称即可聚焦，不改变既有告警与健康分语义；
- 交付链仍无 Node 依赖，运行时零联网；
- 映射缺口显式化，避免"看起来能定位、实际定错设备"。

负面与新增风险：

- 发布包体增加约 24MB（模型 23.4MB + 映射/视角 0.1MB + bundle 约 0.7MB）；当前发布 zip 为 191MB，已偏离 150MB 基线，本项加剧该偏差（Q-3D-04 已登记）；
- 首次进入首页产生 23.4MB 传输（二次访问走 ETag/304）；
- WebGL 上下文有数量上限，清理不完整会导致"Too many active WebGL contexts"；
- `/static` 当前无鉴权，模型与映射可被未登录访问；交付包声明为概念性、非特定场址演示模型，本期接受并登记；
- 现有 5 台首页关注设备与模型 ID 的对应关系未获业务确认，在确认前点击将走"未登记"提示。

## 验证方式

1. `python scripts/check_static.py`：新增文件名 ASCII、无空格、无大小写冲突，模板引用精确存在；
2. `python scripts/check_traceability.py`：F 编号 46 条、AC 覆盖闭合（本 ADR 不改变 6 条既有 FAIL 的判定）；
3. `AC-DASH-06` 浏览器验收：渲染成功、聚焦 ≤1s、三类未命中提示、无写入口、重复进入 3 次无上下文增长、切页后资源释放、加载失败降级；
4. 静态断言：`plant3d*.js` 不含 `import `/`export `；`dashboard.html` 不含 `type="module"`；`_cleanupPageState` 含 `__nomPlant3DCleanup`；
5. 体积实测：记录 `static/models/` 与 bundle 实际大小及 `dist` 增量。

## 完成状态

### P0 前置（✅ 已完成）
- F-DASH-06 / AC-DASH-06 登记（主文档 v1.9）
- ADR-0013 已接受
- 三维资产入库（5 个文件，SHA-256 已登记）
- vendor bundle 已生成（744,927 字节，r169，以 IIFE + `--global-name=NOM3D` 导出，含 GLTFLoader + OrbitControls）
- T-27 / T-28 风险已关闭

### P1 页面代码（✅ 已完成）
- `static/js/plant3d_mapping.js`（设备索引，~110 行）
- `static/js/plant3d_camera.js`（相机聚焦，~140 行）
- `static/js/plant3d.js`（入口自举，~260 行）
- `templates/dashboard.html`（三维区块 + 设备名按钮 + 转义）
- `templates/settings.html`（#display 分组 + localStorage 开关）
- `src/nom/api/routes/pages.py`（asset_files +4，SETTINGS_SECTIONS +1）
- `static/js/app.js`（_cleanupPageState +7 __nomPlant3DCleanup）
- `static/css/pages.css`（.dashboard-3d / .plant3d-* / .eq-name 重置）
- `tests/unit/test_plant3d_static.py`（静态断言，~180 行）
- `tests/unit/test_settings_page_structure.py`（display anchor 同步）

### P2 增强（⏳ 待实施）
- 进度条（ReadableStream 百分比）
- 防穿模（collision_proxies.glb 已入库，待 plant3d.js 接入）
- 移动端降级（deviceMemory ≤ 4 提示）
- 折叠优化（折叠时停止 rAF）

### P3 验收（⏳ 待实施）
- 浏览器验收（聚焦 ≤1s、3 次进入无上下文增长、切页释放）
- 打包/自检回归

## 已入库资产校验值

| 文件 | 字节 | SHA-256 |
|---|---|---|
| `static/models/nuclear_plant.glb` | 24,550,192 | `32944ad9aa5b1ef9460bed00643a7612f6b9e483578886583da7960b58af6ac8` |
| `static/models/equipment_mapping.json` | 95,526 | `d7fb10b0b4afcdcd92bb034b015cb3c3c7f37751cfb20028e7f481a06df575dd` |
| `static/models/device_alias_mapping.json` | 20,370 | `8dccea1e8a0904b9f54a5403f17377f7fe61acad9af47bf2372e36edfb587f0c` |
| `static/models/views.json` | 4,668 | `71a6ed84f5d6a842ff52f84e51be47d520378925eef919da5f3b1173fe332b9f` |
| `static/models/collision_proxies.glb` | 40,616 | `e72713ec714afe1dbc09788b0f8c157574102bb6bf14f4c55a0ddb5c8660d71f` |
| `static/js/vendor/three/three.bundle.min.js` | 744,927 | `eb9696942d274a20eb319d42a69974e4f964baf29ff3d54fb11007d2e2e2db74` |

> v1.2 新增 `device_alias_mapping.json`，首页 5 台关注设备 + 13 个常用 drill-down 设备已显式映射；T-27 已关闭。
> 
> P0 阻塞解除：vendor bundle 已生成（729.7KB，r169，含 GLTFLoader + OrbitControls），T-28 已关闭。

## 增补：wallboard 模式（2026-11-16）

| 项 | 内容 |
|---|---|
| 触发 | 用户反馈首页局部三维效果不理想，要求把三维升级为大屏 `/wallboard` 的**主体承载层** |
| 决策 | 复用 `plant3d.js` 并新增 `mode="wallboard"`：全屏铺满、常驻、无折叠、自动加载；业务信息以不透明度 72%~85% 浮窗叠加；同屏不切页、移除轮播；支持 `views.json` 14 个预设与自动巡览 |
| 新增能力 | 设备级健康着色（`F-DASH-07`），仅映射材质发光色，**必须颜色 + 图例 + 文字三通道**；`unknown` 灰且不隐藏 |
| 红线 | 三维只读、不提供任何写/控制通道；着色不得替代三态结论；浮窗不得遮挡中央 ≥40% 视口宽；≤1280 不加载 GLB |
| 依据 | `docs/wallboard-3d-integration-plan.md`（NOM-UI-PLAN-002）、`AC-DASH-07` |

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-09 | 建立；确定承载页 `/dashboard`、Three.js r169 IIFE、`static/models/`、自动加载可关闭 | 用户 2026-11-09 决策：Q-3D-05=③、Q-3D-06=①、P0 开工 |
| 2026-11-16 | 增补 wallboard 模式：三维升级为大屏主体层、浮窗叠加、设备级状态着色与预设巡览 | 用户 2026-11-16 决策（A 宽松单屏 / B 72%~85% / 含着色 / 1920+2K/4K / 左右双栏 / 点选+巡览）；主文档 v1.11、F-DASH-07 |