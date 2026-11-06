/**
 * 诊断详情页面逻辑 (F-DIAG-01/02/03)
 *
 * 职责：
 * - 加载诊断详情数据 (GET /api/diagnosis/{id})
 * - 渲染结论卡片 (C-FE-05)
 * - 渲染判据贡献度图表 (Chart.js 条形图)
 * - 渲染相似案例列表
 * - 渲染规则命中列表
 * - 四态容器管理 (loading/empty/error/forbidden)
 *
 * 依赖：
 * - request.js: ApiClient
 * - components.js: createChart, createConclusionCard, createStateContainer
 * - vendor/chart.js: Chart
 */

(function() {
    'use strict';

    // =========================================================================
    // 值对象定义 (Value Objects)
    // 与后端领域模型对应 (src/nom/adapters/fusion.py)
    // =========================================================================

    /**
     * @typedef {Object} FusionResult
     * @property {string} equipment_id - 设备ID
     * @property {string} observed_at - 观测时间 (ISO 8601)
     * @property {string} status - 诊断状态: confirmed | uncertain | insufficient
     * @property {number} anomaly_score - 异常分数 [0, 1]
     * @property {string|null} fault_mode_code - 故障模式编码
     * @property {Object|null} fault_probs - 故障概率分布
     * @property {number|null} health_score - 健康评分 [0, 100]
     * @property {Evidence[]} evidence - 判据列表
     * @property {RuleHitEvidence[]} rule_hits - 规则命中列表
     * @property {string} model_version - 模型版本
     * @property {string} feature_version - 特征版本
     * @property {string|null} rule_version - 规则版本
     * @property {string} data_source - 数据来源
     * @property {number} confidence - 置信度 [0, 1]
     */

    /**
     * @typedef {Object} Evidence
     * @property {string} source - 判据来源
     * @property {string} metric - 指标名称
     * @property {number} value - 指标值
     * @property {number} contribution - 贡献度 [0, 1]
     * @property {string} description - 描述
     */

    /**
     * @typedef {Object} RuleHitEvidence
     * @property {string} rule_id - 规则ID
     * @property {string} rule_version - 规则版本
     * @property {string} fault_hint - 故障提示
     * @property {string} severity - 严重等级: info | warning | critical
     * @property {number} value - 实际值
     * @property {number} threshold - 阈值
     */

    /**
     * @typedef {Object} SimilarCase
     * @property {string} id - 案例ID
     * @property {number} score - 评分
     * @property {number} similarity - 相似度 [0, 1]
     * @property {string} date - 日期 (ISO 8601)
     */

    // =========================================================================
    // 常量定义
    // =========================================================================

    /** 状态颜色映射 */
    const STATUS_COLORS = {
        confirmed: '#059669',    // 绿色 - 明确判定
        uncertain: '#d97706',    // 黄色 - 不确定
        insufficient: '#6b7280'  // 灰色 - 数据不足
    };

    /** 状态标签映射 */
    const STATUS_LABELS = {
        confirmed: '明确判定',
        uncertain: '不确定',
        insufficient: '数据不足'
    };

    /** 严重等级颜色映射 */
    const SEVERITY_COLORS = {
        info: '#0ea5e9',
        warning: '#f59e0b',
        critical: '#ef4444'
    };

    /** 严重等级标签映射 */
    const SEVERITY_LABELS = {
        info: '提示',
        warning: '警告',
        critical: '严重'
    };

    // =========================================================================
    // DiagnosisDetailPage 类
    // =========================================================================

    /**
     * 诊断详情页面控制器
     * 管理诊断详情的加载、渲染与状态管理
     */
    class DiagnosisDetailPage {
        /**
         * 构造函数
         * @param {ApiClient} apiClient - API客户端实例
         * @param {HTMLElement} container - 容器元素
         * @param {string} diagnosisId - 诊断ID
         */
        constructor(apiClient, container, diagnosisId) {
            this.apiClient = apiClient;
            this.container = container;
            this.diagnosisId = diagnosisId;

            /** @type {FusionResult|null} */
            this.data = null;

            /** @type {Chart|null} */
            this._evidenceChart = null;
        }

        /**
         * 初始化页面
         * @returns {Promise<void>}
         */
        async init() {
            await this.loadDiagnosis();
        }

        /**
         * 加载诊断详情
         * GET /api/diagnosis/{id}
         * @returns {Promise<void>}
         */
        async loadDiagnosis() {
            this._setState('loading');

            try {
                const result = await this.apiClient.get(`/diagnosis/${this.diagnosisId}`);

                if (!result || typeof result !== 'object') {
                    this._setState('empty');
                    return;
                }

                // 存储数据
                this.data = /** @type {FusionResult} */ (result);

                // 渲染各组件
                this.renderConclusionCard(this.data);
                this.renderEvidenceChart(this.data.evidence || []);
                this.renderSimilarCases(this.data.similar_cases || []);
                this.renderRuleHits(this.data.rule_hits || []);

                // 渲染诊断信息
                this._renderDiagnosisInfo();

                // 设置状态为已加载
                this._setState('loaded');

            } catch (err) {
                console.error('Load diagnosis error:', err);

                // 根据错误码显示对应状态
                if (err.code === 404) {
                    this._setState('empty');
                } else if (err.code === 403) {
                    this._setState('forbidden');
                } else {
                    this._setState('error');
                }
            }
        }

        /**
         * 渲染结论卡片 (C-FE-05)
         * @param {FusionResult} result - 融合结果
         * @returns {void}
         */
        renderConclusionCard(result) {
            const card = this.container.querySelector('#conclusion-card');
            if (!card) return;

            const status = result.status || 'insufficient';
            const confidence = result.confidence ?? 0;
            const statusColor = STATUS_COLORS[status] || STATUS_COLORS.insufficient;
            const statusLabel = STATUS_LABELS[status] || '数据不足';

            // 构建结论卡片HTML
            let html = `
                <div class="conclusion-card-body" style="border-left: 4px solid ${statusColor}">
                    <div class="conclusion-header">
                        <span class="conclusion-status" style="background-color: ${statusColor}; color: white; padding: 4px 12px; border-radius: 4px; font-size: 14px;">
                            ${statusLabel}
                        </span>
                        <span class="conclusion-confidence" style="margin-left: auto; font-size: 14px; color: #666;">
                            置信度: ${(confidence * 100).toFixed(1)}%
                        </span>
                    </div>
            `;

            // 故障模式
            if (result.fault_mode_code) {
                html += `
                    <div class="conclusion-fault" style="margin-top: 12px;">
                        <span style="font-weight: 600;">故障模式:</span>
                        <span style="margin-left: 8px;">${result.fault_mode_code}</span>
                    </div>
                `;
            }

            // 异常分数与健康评分
            if (result.anomaly_score != null || result.health_score != null) {
                html += `
                    <div class="conclusion-scores" style="margin-top: 8px; display: flex; gap: 24px;">
                `;
                if (result.anomaly_score != null) {
                    html += `
                        <span style="font-size: 14px;">
                            异常分数: <strong>${result.anomaly_score.toFixed(4)}</strong>
                        </span>
                    `;
                }
                if (result.health_score != null) {
                    html += `
                        <span style="font-size: 14px;">
                            健康评分: <strong>${result.health_score.toFixed(1)}</strong>
                        </span>
                    `;
                }
                html += `</div>`;
            }

            // 判据贡献度摘要
            if (result.evidence && result.evidence.length > 0) {
                html += `
                    <div class="conclusion-evidence" style="margin-top: 12px;">
                        <span style="font-weight: 600; font-size: 14px;">判据:</span>
                        <ul style="margin: 4px 0 0 16px; padding: 0; font-size: 13px;">
                `;
                result.evidence.slice(0, 3).forEach(ev => {
                    const pct = ((ev.contribution || 0) * 100).toFixed(0);
                    html += `<li>${ev.source || ev.metric}: ${pct}%</li>`;
                });
                html += `</ul></div>`;
            }

            // 版本信息
            html += `
                <div class="conclusion-meta" style="margin-top: 12px; padding-top: 8px; border-top: 1px solid #eee; font-size: 12px; color: #999;">
                    <span>模型版本: ${result.model_version || '-'}</span>
                    <span style="margin-left: 16px;">特征版本: ${result.feature_version || '-'}</span>
                    ${result.rule_version ? `<span style="margin-left: 16px;">规则版本: ${result.rule_version}</span>` : ''}
                </div>
            `;

            html += `</div>`;
            card.innerHTML = html;
        }

        /**
         * 渲染判据贡献度图表
         * @param {Evidence[]} evidence - 判据列表
         * @returns {void}
         */
        renderEvidenceChart(evidence) {
            const canvas = this.container.querySelector('#evidence-chart');
            if (!canvas) return;

            // 销毁旧图表
            if (this._evidenceChart) {
                this._evidenceChart.destroy();
                this._evidenceChart = null;
            }

            // 无数据时显示空状态
            if (!evidence || evidence.length === 0) {
                canvas.style.display = 'none';
                const parent = canvas.parentElement;
                if (parent) {
                    const emptyEl = parent.querySelector('.chart-empty');
                    if (!emptyEl) {
                        const emptyDiv = document.createElement('div');
                        emptyDiv.className = 'chart-empty';
                        emptyDiv.textContent = '暂无判据数据';
                        emptyDiv.style.cssText = 'text-align: center; padding: 40px; color: #999;';
                        parent.appendChild(emptyDiv);
                    }
                }
                return;
            }

            // 显示canvas
            canvas.style.display = 'block';

            // 移除空状态提示
            const parent = canvas.parentElement;
            if (parent) {
                const emptyEl = parent.querySelector('.chart-empty');
                if (emptyEl) emptyEl.remove();
            }

            // 准备图表数据
            const labels = evidence.map((e, i) => e.source || e.metric || `判据${i + 1}`);
            const values = evidence.map(e => ((e.contribution || 0) * 100).toFixed(1));
            const colors = evidence.map((_, i) => this._getChartColor(i));

            // 创建图表
            const ctx = canvas.getContext('2d');
            if (!ctx) return;

            // 使用Chart.js或组件工厂
            if (typeof createChart === 'function') {
                // 使用组件工厂
                const chartData = evidence.map(e => ({
                    label: e.source || e.metric,
                    value: (e.contribution || 0) * 100
                }));
                this._evidenceChart = createChart('evidence-chart', 'bar', chartData, {
                    title: '判据贡献度',
                    xLabel: '判据',
                    yLabel: '贡献度 (%)'
                });
            } else {
                // 直接使用Chart.js
                this._evidenceChart = new Chart(ctx, {
                    type: 'bar',
                    data: {
                        labels: labels,
                        datasets: [{
                            label: '贡献度 (%)',
                            data: values,
                            backgroundColor: colors,
                            borderColor: colors,
                            borderWidth: 1
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                            legend: {
                                display: false
                            },
                            title: {
                                display: true,
                                text: '判据贡献度 (%)',
                                font: {
                                    size: 14
                                }
                            }
                        },
                        scales: {
                            y: {
                                beginAtZero: true,
                                max: 100,
                                ticks: {
                                    callback: function(value) {
                                        return value + '%';
                                    }
                                }
                            }
                        }
                    }
                });
            }
        }

        /**
         * 渲染相似案例列表
         * @param {SimilarCase[]} cases - 相似案例列表
         * @returns {void}
         */
        renderSimilarCases(cases) {
            const container = this.container.querySelector('#similar-cases');
            if (!container) return;

            if (!cases || cases.length === 0) {
                container.innerHTML = '<div class="empty-state" style="text-align: center; padding: 24px; color: #999;">暂无相似案例</div>';
                return;
            }

            const maxSimilarity = Math.max(...cases.map(c => c.similarity || 0));

            const html = cases.map(c => {
                const similarity = c.similarity || 0;
                const barWidth = maxSimilarity > 0 ? (similarity / maxSimilarity * 100) : 0;
                const date = c.date ? new Date(c.date).toLocaleDateString('zh-CN') : '-';

                return `
                    <div class="similar-case-item" data-case-id="${c.id}" style="padding: 12px; border-bottom: 1px solid #eee;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                            <span style="font-weight: 600;">案例 #${c.id}</span>
                            <span style="font-size: 12px; color: #666;">${date}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 12px;">
                            <div style="flex: 1;">
                                <div style="height: 8px; background: #e5e7eb; border-radius: 4px; overflow: hidden;">
                                    <div style="height: 100%; width: ${barWidth}%; background: #3b82f6; border-radius: 4px;"></div>
                                </div>
                            </div>
                            <span style="font-size: 13px; font-weight: 600; min-width: 60px; text-align: right;">
                                ${(similarity * 100).toFixed(1)}%
                            </span>
                        </div>
                        ${c.score != null ? `
                            <div style="font-size: 12px; color: #666; margin-top: 4px;">
                                评分: ${c.score.toFixed(2)}
                            </div>
                        ` : ''}
                    </div>
                `;
            }).join('');

            container.innerHTML = html;
        }

        /**
         * 渲染规则命中列表
         * @param {RuleHitEvidence[]} hits - 规则命中列表
         * @returns {void}
         */
        renderRuleHits(hits) {
            const container = this.container.querySelector('#rule-hits');
            if (!container) return;

            if (!hits || hits.length === 0) {
                container.innerHTML = '<div class="empty-state" style="text-align: center; padding: 24px; color: #999;">无规则命中</div>';
                return;
            }

            const html = hits.map(h => {
                const severityColor = SEVERITY_COLORS[h.severity] || SEVERITY_COLORS.info;
                const severityLabel = SEVERITY_LABELS[h.severity] || '提示';

                return `
                    <div class="rule-hit-item" data-rule-id="${h.rule_id}" style="padding: 12px; border-bottom: 1px solid #eee;">
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                            <div>
                                <span style="font-weight: 600;">${h.rule_id}</span>
                                ${h.rule_version ? `<span style="font-size: 12px; color: #999; margin-left: 8px;">v${h.rule_version}</span>` : ''}
                            </div>
                            <span style="font-size: 12px; padding: 2px 8px; border-radius: 4px; background-color: ${severityColor}20; color: ${severityColor}; font-weight: 500;">
                                ${severityLabel}
                            </span>
                        </div>
                        ${h.fault_hint ? `
                            <div style="font-size: 13px; color: #333; margin-bottom: 8px;">${h.fault_hint}</div>
                        ` : ''}
                        <div style="display: flex; gap: 16px; font-size: 12px; color: #666;">
                            <span>实际值: <strong>${h.value?.toFixed(4) ?? '-'}</strong></span>
                            <span>阈值: <strong>${h.threshold?.toFixed(4) ?? '-'}</strong></span>
                        </div>
                    </div>
                `;
            }).join('');

            container.innerHTML = html;
        }

        /**
         * 显示空状态
         * @returns {void}
         */
        showEmptyState() {
            this._setState('empty');
        }

        /**
         * 显示错误状态
         * @returns {void}
         */
        showErrorState() {
            this._setState('error');
        }

        /**
         * 显示无权限状态
         * @returns {void}
         */
        showForbiddenState() {
            this._setState('forbidden');
        }

        // =========================================================================
        // 私有方法
        // =========================================================================

        /**
         * 设置四态容器状态
         * @param {string} state - 状态: loading | empty | error | forbidden | loaded
         * @returns {void}
         * @private
         */
        _setState(state) {
            const container = this.container.querySelector('.state-container');
            if (!container) return;

            // 使用组件工厂或直接设置
            if (typeof createStateContainer === 'function') {
                createStateContainer(container, state);
            } else {
                container.dataset.state = state;
            }
        }

        /**
         * 渲染诊断信息网格
         * @returns {void}
         * @private
         */
        _renderDiagnosisInfo() {
            const container = this.container.querySelector('#diagnosis-info');
            if (!container || !this.data) return;

            const d = this.data;
            const items = [
                { label: '设备ID', value: d.equipment_id },
                { label: '观测时间', value: d.observed_at ? this._formatDateTime(d.observed_at) : '-' },
                { label: '故障模式', value: d.fault_mode_code || '-' },
                { label: '异常分数', value: d.anomaly_score != null ? d.anomaly_score.toFixed(4) : '-' },
                { label: '健康评分', value: d.health_score != null ? d.health_score.toFixed(1) : '-' },
                { label: '数据来源', value: d.data_source || '-' }
            ];

            const html = items.map(item => `
                <div class="info-item" style="display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid #f0f0f0;">
                    <span style="color: #666;">${item.label}</span>
                    <span style="font-weight: 500;">${item.value}</span>
                </div>
            `).join('');

            container.innerHTML = html;
        }

        /**
         * 格式化日期时间
         * @param {string} isoString - ISO 8601 日期字符串
         * @returns {string} 格式化后的日期时间
         * @private
         */
        _formatDateTime(isoString) {
            try {
                const date = new Date(isoString);
                if (isNaN(date.getTime())) return isoString;

                const year = date.getFullYear();
                const month = String(date.getMonth() + 1).padStart(2, '0');
                const day = String(date.getDate()).padStart(2, '0');
                const hours = String(date.getHours()).padStart(2, '0');
                const minutes = String(date.getMinutes()).padStart(2, '0');
                const seconds = String(date.getSeconds()).padStart(2, '0');

                return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`;
            } catch {
                return isoString;
            }
        }

        /**
         * 获取图表颜色
         * @param {number} index - 索引
         * @returns {string} 颜色值
         * @private
         */
        _getChartColor(index) {
            const colors = [
                '#1a56db', // 蓝色
                '#059669', // 绿色
                '#d97706', // 橙色
                '#dc2626', // 红色
                '#0284c7', // 浅蓝
                '#7c3aed', // 紫色
                '#ec4899', // 粉色
                '#65a30d'  // 青色
            ];
            return colors[index % colors.length];
        }
    }

    // =========================================================================
    // 导出
    // =========================================================================

    // 导出到全局命名空间
    window.DiagnosisDetailPage = DiagnosisDetailPage;

    // 页面自动初始化
    document.addEventListener('DOMContentLoaded', function() {
        // 检查是否在诊断详情页面
        const pathParts = window.location.pathname.split('/');
        const diagnosisId = pathParts[pathParts.length - 1];

        // 匹配 /diagnosis/{id} 或 /diagnosis/{id}/ 路径
        if (pathParts.length < 3 || pathParts[pathParts.length - 2] !== 'diagnosis') {
            return;
        }

        // 检查必要的DOM元素
        const container = document.querySelector('.diagnosis-detail');
        if (!container) return;

        // 创建并初始化页面控制器
        if (window.apiClient || window.api) {
            const apiClient = window.apiClient || window.api;
            const page = new DiagnosisDetailPage(apiClient, container, diagnosisId);
            page.init().catch(err => {
                console.error('Diagnosis page init error:', err);
            });
        }
    });

})();