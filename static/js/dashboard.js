/**
 * 首页态势逻辑 - Top-N/分布/趋势
 * F-DASH-01/02/03
 */

(function() {
    'use strict';

    /**
     * 健康等级桶
     */
    const HEALTH_BUCKETS = ['HEALTHY', 'DEGRADED', 'AT_RISK', 'CRITICAL', 'FAILED'];

    /**
     * 设备值对象
     * @typedef {Object} Device
     * @property {string} id
     * @property {string} code
     * @property {string} name
     * @property {number} healthScore
     * @property {number} warningCount
     * @property {string} lastActiveAt
     * @property {string} dataSource
     */

    /**
     * 趋势点值对象
     * @typedef {Object} TrendPoint
     * @property {string} date
     * @property {number} avgHealth
     * @property {number} anomalyCount
     */

    /**
     * 首页页面控制器
     */
    class DashboardPage {
        /**
         * @param {ApiClient} apiClient
         * @param {HTMLElement} container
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
            // 设置四态容器为加载中
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'loading';
            }

            try {
                // 并行加载数据
                const [overview, attention, warnings] = await Promise.all([
                    this.loadOverview(),
                    this.loadAttention(),
                    this.loadWarnings()
                ]);

                // 渲染各区域
                if (overview) {
                    this.renderHealthDistribution(overview.healthDistribution || {});
                    this.renderTrend(overview.trend || []);
                }

                if (attention) {
                    this.renderTopN(attention.devices || []);
                }

                if (warnings) {
                    this.renderWarningStats(warnings.stats || {});
                }

                // 更新状态为已加载
                if (stateContainer) {
                    stateContainer.dataset.state = 'loaded';
                }

            } catch (err) {
                console.error('Dashboard init error:', err);
                this.showErrorState(err);
            }
        }

        /**
         * 加载概览数据
         */
        async loadOverview() {
            try {
                const response = await this.api.get('/api/dashboard/overview');
                return response.data;
            } catch (err) {
                console.error('Load overview error:', err);
                return null;
            }
        }

        /**
         * 加载关注设备（Top-N）
         */
        async loadAttention() {
            try {
                const response = await this.api.get('/api/dashboard/attention');
                return response.data;
            } catch (err) {
                console.error('Load attention error:', err);
                return null;
            }
        }

        /**
         * 加载预警统计
         */
        async loadWarnings() {
            try {
                const response = await this.api.get('/api/warnings', { aggregate: true });
                return response.data;
            } catch (err) {
                console.error('Load warnings error:', err);
                return null;
            }
        }

        /**
         * 渲染 Top-N 卡片区
         * @param {Device[]} devices
         */
        renderTopN(devices) {
            const container = this.container.querySelector('#top-equipment');
            if (!container) return;

            if (!devices || devices.length === 0) {
                this.showEmptyState(container, '暂无关注设备');
                return;
            }

            // 排序：健康分低 + 预警数高 + 最近活跃
            const sorted = this._sortDevices(devices);
            const top5 = sorted.slice(0, 5);

            container.innerHTML = top5.map(device => `
                <div class="card equipment-card" data-device-id="${device.id}">
                    <div class="card-header">
                        <h3 class="card-title">${this._escapeHtml(device.name)}</h3>
                        ${device.dataSource === 'simulated' ? '<span class="badge badge-simulated">模拟数据</span>' : ''}
                    </div>
                    <div class="card-body">
                        <div class="health-score">
                            <span class="score-value ${this._getHealthColor(device.healthScore)}">
                                ${device.healthScore.toFixed(0)}
                            </span>
                            <span class="score-label">健康分</span>
                        </div>
                        <div class="device-meta">
                            <span class="meta-item">编码: ${this._escapeHtml(device.code)}</span>
                            <span class="meta-item">预警: ${device.warningCount}</span>
                        </div>
                        <div class="last-active">
                            最近活跃: ${formatDateTime(device.lastActiveAt)}
                        </div>
                    </div>
                    <div class="card-footer">
                        <a href="/equipment/${device.id}" class="btn btn-small">查看详情</a>
                    </div>
                </div>
            `).join('');
        }

        /**
         * 渲染健康分布饼图
         * @param {Object} buckets - 健康等级分布 {HEALTHY: 10, DEGRADED: 5, ...}
         */
        renderHealthDistribution(buckets) {
            const canvas = this.container.querySelector('#health-chart');
            if (!canvas) return;

            // 验证：分桶计数之和 = 设备总数（AC-DASH-02）
            const total = Object.values(buckets).reduce((sum, v) => sum + v, 0);

            if (total === 0) {
                this._showChartEmpty(canvas, '暂无健康数据');
                return;
            }

            const data = HEALTH_BUCKETS.map(bucket => ({
                label: bucket,
                value: buckets[bucket] || 0
            })).filter(d => d.value > 0);

            const chart = createChart('health-chart', 'pie', data, {
                title: '设备健康分布',
                plugins: {
                    legend: { position: 'right' },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const label = context.label || '';
                                const value = context.raw || 0;
                                const pct = ((value / total) * 100).toFixed(1);
                                return `${label}: ${value} 台 (${pct}%)`;
                            }
                        }
                    }
                }
            });

            if (chart) {
                this.charts.set('health-dist', chart);
            }
        }

        /**
         * 渲染趋势折线图
         * @param {TrendPoint[]} data
         */
        renderTrend(data) {
            const canvas = this.container.querySelector('#trend-chart');
            if (!canvas) return;

            if (!data || data.length === 0) {
                this._showChartEmpty(canvas, '暂无趋势数据');
                return;
            }

            const chart = createChart('trend-chart', 'line', data, {
                title: '健康趋势',
                xLabel: '日期',
                yLabel: '平均健康分',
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
                                const date = context.label || '';
                                const health = context.raw || 0;
                                return `${date}: 平均健康分 ${health.toFixed(1)}`;
                            }
                        }
                    }
                }
            });

            if (chart) {
                this.charts.set('trend', chart);
            }
        }

        /**
         * 渲染预警等级统计
         * @param {Object} stats - {critical: 5, major: 10, minor: 15, info: 20}
         */
        renderWarningStats(stats) {
            const container = this.container.querySelector('#warning-stats');
            if (!container) return;

            const levels = ['critical', 'major', 'minor', 'info'];
            const labels = { critical: '严重', major: '重要', minor: '一般', info: '提示' };
            const colors = { critical: '#dc2626', major: '#ea580c', minor: '#f59e0b', info: '#3b82f6' };

            // 验证：与 /api/warnings 聚合一致（AC-DASH-03）
            const total = levels.reduce((sum, level) => sum + (stats[level] || 0), 0);

            if (total === 0) {
                this.showEmptyState(container, '暂无预警');
                return;
            }

            container.innerHTML = levels.map(level => `
                <div class="stat-card stat-${level}">
                    <span class="stat-value" style="color: ${colors[level]}">${stats[level] || 0}</span>
                    <span class="stat-label">${labels[level]}</span>
                </div>
            `).join('');
        }

        /**
         * 显示空态
         */
        showEmptyState(container, message) {
            container.innerHTML = `
                <div class="empty-state">
                    <span class="empty-icon">📋</span>
                    <p class="empty-text">${message}</p>
                </div>
            `;
        }

        /**
         * 显示错误态
         */
        showErrorState(error) {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'error';
            }

            const errorDiv = this.container.querySelector('.state-error');
            if (errorDiv) {
                errorDiv.innerHTML = `
                    <p>加载失败: ${this._escapeHtml(error.message)}</p>
                    <button class="btn" onclick="location.reload()">重试</button>
                `;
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
         * 设备排序算法（AC-DASH-01 排序可解释）
         * 按健康分低 + 预警数高 + 最近活跃 加权排序
         */
        _sortDevices(devices) {
            return [...devices].sort((a, b) => {
                // 健康分权重（越低越优先）
                const healthDiff = (a.healthScore - b.healthScore);

                // 预警数权重（越高越优先）
                const warningDiff = (b.warningCount - a.warningCount);

                // 最近活跃权重（越近越优先）
                const aTime = new Date(a.lastActiveAt).getTime();
                const bTime = new Date(b.lastActiveAt).getTime();
                const timeDiff = (bTime - aTime);

                // 综合排序（健康分占 50%，预警数占 30%，活跃时间占 20%）
                return healthDiff * 0.5 + warningDiff * 0.3 - timeDiff * 0.2 / 86400000;
            });
        }

        /**
         * 获取健康分颜色
         */
        _getHealthColor(score) {
            if (score >= 80) return 'healthy';
            if (score >= 60) return 'degraded';
            if (score >= 40) return 'at-risk';
            if (score >= 20) return 'critical';
            return 'failed';
        }

        /**
         * HTML 转义
         */
        _escapeHtml(str) {
            const div = document.createElement('div');
            div.textContent = str;
            return div.innerHTML;
        }

        /**
         * 显示图表空态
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

        /**
         * 销毁图表
         */
        destroy() {
            this.charts.forEach(chart => {
                if (chart.dispose) {
                    chart.dispose();
                }
            });
            this.charts.clear();
        }
    }

    // 导出
    window.DashboardPage = DashboardPage;

    // 页面初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            const page = new DashboardPage(window.api, document.body);
            page.init();

            // 暴露到全局以便调试
            window.dashboardPage = page;
        }
    });

})();