/**
 * 分析页逻辑 - 设备利用率/节能/碳减排
 * F-ANL-01/02、AC-ANL-02（大屏/分析/报告三处数字一致）
 */

(function() {
    'use strict';

    // ---------------------------------------------------------------------------
    // 值对象
    // ---------------------------------------------------------------------------

    /**
     * 设备利用率数据
     * @typedef {Object} UtilizationData
     * @property {string} label - 设备名称
     * @property {number} value - 利用率（0-100）
     * @property {string} id - 设备ID
     */

    /**
     * 节能与碳减排指标
     * @typedef {Object} EnergyMetrics
     * @property {number} utilizationRate - 平均利用率（0-1）
     * @property {number} kwh - 预计年节能量（kWh）
     * @property {number} cost - 预计年节省电费（元）
     * @property {number} co2 - 预计年碳减排（kg CO₂）
     * @property {number} equipmentCount - 设备总数
     * @property {number} runningCount - 运行设备数
     */

    // ---------------------------------------------------------------------------
    // 分析页控制器
    // ---------------------------------------------------------------------------

    /**
     * 分析页控制器
     */
    class AnalysisPage {
        /**
         * @param {ApiClient} apiClient - API 客户端
         * @param {HTMLElement} container - 容器元素
         */
        constructor(apiClient, container) {
            this.api = apiClient;
            this.container = container || document.body;
            this.charts = new Map();
        }

        /**
         * 初始化页面
         */
        async init() {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'loading';
            }

            try {
                // 并行加载分析数据（AC-ANL-02：三处数字一致）
                const [utilization, energy] = await Promise.all([
                    this.loadUtilization(),
                    this.loadEnergySaving()
                ]);

                // 渲染利用率图表
                if (utilization) {
                    this.renderUtilizationChart(utilization);
                }

                // 渲染节能/碳减排卡片
                if (energy) {
                    this.renderEnergySaving(energy);
                }

                // 更新状态
                if (stateContainer) {
                    stateContainer.dataset.state = 'loaded';
                }

            } catch (err) {
                console.error('Analysis init error:', err);
                this._handleError(err, stateContainer);
            }
        }

        /**
         * 加载设备利用率数据
         * GET /api/analysis/utilization
         * @returns {Promise<UtilizationData[]>}
         */
        async loadUtilization() {
            try {
                const response = await this.api.get('/analysis/utilization');
                return response.data || [];
            } catch (err) {
                console.error('Load utilization error:', err);
                return null;
            }
        }

        /**
         * 加载节能与碳减排指标
         * GET /api/analysis/energy-saving
         * @returns {Promise<EnergyMetrics>}
         */
        async loadEnergySaving() {
            try {
                const response = await this.api.get('/analysis/energy-saving');
                return response.data || null;
            } catch (err) {
                console.error('Load energy saving error:', err);
                return null;
            }
        }

        /**
         * 渲染利用率分布图表
         * @param {UtilizationData[]} data - 利用率数据
         */
        renderUtilizationChart(data) {
            const canvas = this.container.querySelector('#utilization-chart');
            if (!canvas) return;

            if (!data || data.length === 0) {
                this._showChartEmpty(canvas, '暂无利用率数据');
                return;
            }

            // 验证数据：利用率 ∈ [0, 100]
            const validData = data.filter(d => d.value >= 0 && d.value <= 100);

            const chart = createChart('utilization-chart', 'bar', validData, {
                title: '设备利用率分布',
                xLabel: '设备',
                yLabel: '利用率 (%)',
                scales: {
                    y: {
                        min: 0,
                        max: 100
                    }
                },
                plugins: {
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const label = context.label || '';
                                const value = context.raw || 0;
                                return `${label}: ${value.toFixed(1)}%`;
                            }
                        }
                    }
                }
            });

            if (chart) {
                this.charts.set('utilization', chart);
            }

            // 渲染利用率统计卡片
            this._renderUtilizationStats(data);
        }

        /**
         * 渲染利用率统计卡片
         * @param {UtilizationData[]} data - 利用率数据
         */
        _renderUtilizationStats(data) {
            const container = this.container.querySelector('#utilization-stats');
            if (!container) return;

            if (!data || data.length === 0) {
                container.innerHTML = '<div class="empty-state">暂无数据</div>';
                return;
            }

            const values = data.map(d => d.value);
            const avgValue = values.reduce((sum, v) => sum + v, 0) / values.length;
            const maxDevice = data.reduce((max, d) => d.value > max.value ? d : max, data[0]);
            const minDevice = data.reduce((min, d) => d.value < min.value ? d : min, data[0]);

            container.innerHTML = `
                <div class="stat-card">
                    <span class="stat-value">${avgValue.toFixed(1)}%</span>
                    <span class="stat-label">平均利用率</span>
                </div>
                <div class="stat-card">
                    <span class="stat-value">${data.length}</span>
                    <span class="stat-label">监测设备数</span>
                </div>
                <div class="stat-card">
                    <span class="stat-value">${maxDevice.label}</span>
                    <span class="stat-label">最高: ${maxDevice.value.toFixed(1)}%</span>
                </div>
                <div class="stat-card">
                    <span class="stat-value">${minDevice.label}</span>
                    <span class="stat-label">最低: ${minDevice.value.toFixed(1)}%</span>
                </div>
            `;
        }

        /**
         * 渲染节能与碳减排卡片
         * @param {EnergyMetrics} metrics - 节能指标
         */
        renderEnergySaving(metrics) {
            if (!metrics) return;

            // 节能测算卡片
            const savingsContainer = this.container.querySelector('#energy-savings');
            if (savingsContainer) {
                savingsContainer.innerHTML = `
                    <div class="savings-card">
                        <h3>预计年节能量</h3>
                        <p class="savings-value">${this._formatNumber(metrics.kwh, 0)} kWh</p>
                        <p class="savings-label">基于目标效率 ${(metrics.utilizationRate * 100).toFixed(1)}%</p>
                    </div>
                    <div class="savings-card">
                        <h3>预计年节省电费</h3>
                        <p class="savings-value">${this._formatNumber(metrics.cost, 0)} 元</p>
                        <p class="savings-label">按当前电价计算</p>
                    </div>
                `;
            }

            // 碳减排测算卡片
            const carbonContainer = this.container.querySelector('#carbon-reduction');
            if (carbonContainer) {
                carbonContainer.innerHTML = `
                    <div class="savings-card">
                        <h3>预计年碳减排</h3>
                        <p class="savings-value">${this._formatNumber(metrics.co2, 0)} kg CO₂</p>
                        <p class="savings-label">按碳排放因子计算</p>
                    </div>
                    <div class="savings-card">
                        <h3>设备运行状态</h3>
                        <p class="savings-value">${metrics.runningCount || 0} / ${metrics.equipmentCount || 0}</p>
                        <p class="savings-label">运行/总数</p>
                    </div>
                `;
            }
        }

        /**
         * 显示空态
         */
        showEmptyState() {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'empty';
            }
        }

        /**
         * 显示错误态
         */
        showErrorState() {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'error';
            }
        }

        /**
         * 显示无权限态
         */
        showForbiddenState() {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'forbidden';
            }
        }

        /**
         * 销毁图表资源
         */
        destroy() {
            this.charts.forEach(chart => {
                if (chart.dispose) {
                    chart.dispose();
                }
            });
            this.charts.clear();
        }

        // ---------------------------------------------------------------------------
        // 内部方法
        // ---------------------------------------------------------------------------

        /**
         * 处理错误
         * @param {Error} err - 错误对象
         * @param {HTMLElement} stateContainer - 状态容器
         */
        _handleError(err, stateContainer) {
            if (!stateContainer) return;

            if (err.name === 'ApiError') {
                if (err.code === 401 || err.code === 403) {
                    stateContainer.dataset.state = 'forbidden';
                } else {
                    stateContainer.dataset.state = 'error';
                }
            } else {
                stateContainer.dataset.state = 'error';
            }
        }

        /**
         * 格式化数字
         * @param {number} num - 数字
         * @param {number} decimals - 小数位数
         * @returns {string} 格式化后的字符串
         */
        _formatNumber(num, decimals) {
            if (num === null || num === undefined) return '0';
            return num.toLocaleString('zh-CN', {
                minimumFractionDigits: decimals,
                maximumFractionDigits: decimals
            });
        }

        /**
         * 显示图表空态
         * @param {HTMLCanvasElement} canvas - Canvas 元素
         * @param {string} message - 提示信息
         */
        _showChartEmpty(canvas, message) {
            const ctx = canvas.getContext('2d');
            const width = canvas.width;
            const height = canvas.height;

            ctx.clearRect(0, 0, width, height);
            ctx.fillStyle = '#f3f4f6';
            ctx.fillRect(0, 0, width, height);

            ctx.fillStyle = '#6b7280';
            ctx.font = '14px sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(message, width / 2, height / 2);
        }
    }

    // ---------------------------------------------------------------------------
    // 导出
    // ---------------------------------------------------------------------------

    window.AnalysisPage = AnalysisPage;

    // 页面初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            const page = new AnalysisPage(window.api, document.body);
            page.init();

            // 暴露到全局以便调试
            window.analysisPage = page;
        }
    });

})();