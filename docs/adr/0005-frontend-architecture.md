# ADR-0005：M3 前端架构——Jinja2 + 预构建静态产物 + 服务端渲染

| 项 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-06 |
| 决策人 | 技术负责人 |
| 关联 | C-ARCH-10/11、C-FE-01~13、F-SYS-02、AC-01、M3 |

## 背景

M0 已落地 API 骨架与观测基线，M1/M2 已落地完整数据链路。M3 需要实现 10 个页面 + 认证会话 + E2E。前端架构必须在离线可用、单进程、无 Node 构建链的前提下满足 C-FE-01~13 的 13 条前端约束。

## 决策

1. **渲染方式**：Jinja2 服务端渲染 + 预构建静态产物（CSS/JS/vendor）。**禁止**前后端分进程部署为默认方案（C-ARCH-12），`git clone` 后不得需要 `npm install`（C-ARCH-11）。
2. **静态产物**：`static/` 目录预置 CSS/JS/vendor，由 CI 在 Linux runner 上做大小写精确校验（C-FE-01、AC-PKG-03）。vendor 目录记录来源 URL、版本、sha256（C-FE-02）。
3. **前端 JS**：原生 JS + 轻量图表库（Chart.js 或 ECharts 预构建），**禁止**引入 React/Vue 等需要 Node 构建链的框架。所有异步请求经统一层（超时、重试、Toast、AbortController、防重复提交）（C-FE-09）。
4. **四态**：每个数据区域必须实现加载/空/错误/无权限（C-FE-04），用统一卡片范式：结论→置信度→判据→建议→相似案例→操作（C-FE-05）。
5. **图表工厂**：统一创建/卸载（dispose）接口（C-FE-06），状态编码三重冗余：颜色+图标/形状+文案（C-FE-07）。
6. **时间与数字**：时间显示由服务端 UTC + 前端时区转换；数字与百分比格式化显式指定，不依赖浏览器 locale（C-FE-13）。
7. **认证**：服务端会话 + HttpOnly/Secure/SameSite=Lax Cookie；CSRF 双提交令牌；首启强制改密（C-SEC-10/11/12）。
8. **10 个页面清单**：/login、/dashboard、/equipment、/equipment/{id}、/warnings、/diagnosis/{id}、/analysis、/reports、/settings、/self-check。

## 备选方案

| 方案 | 否决理由 |
|---|---|
| React/Vue SPA + Vite 构建 | 需要 Node 构建链，违反 C-ARCH-11；产物体积大，离线部署困难 |
| 纯静态 HTML + fetch API | 无法复用模板与统一信封，SEO 与首屏差 |
| htmx + Jinja2 | 引入额外依赖，违背"最小依赖"原则 |

## 后果

- **正面**：前端与后端同源分发，`git clone` 即可运行；静态资源由 CI 校验大小写。
- **负面**：复杂交互（如实时曲线）需手写原生 JS，开发效率低于现代框架；图表库需预构建并记录 sha256。
- **AC 影响**：AC-01（10 页 200、无 404、无控制台错误）可直接验证。
- **下游影响**：M4 打包时静态产物必须随 PyInstaller onedir 一起打包。

## 验证方式

1. AC-01：10 个页面 200、`/static/**` 200、核心 API 200、无控制台错误。
2. C-FE-01：`python scripts/check_static.py` 在 Linux runner 上通过。
3. C-SEC-10/11/12：会话/CSRF/首启口令测试通过。
4. AC-PKG-04：无 `$DISPLAY` 环境下启动不尝试打开浏览器。

## 变更记录

| 日期 | 变更 | 依据 |
|---|---|---|
| 2026-11-06 | 初版，M3 前端架构决策 | M2 完成、M3 开工 |