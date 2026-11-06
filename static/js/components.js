/**
 * 组件工厂 - 图表、结论卡片、四态容器、分页
 * 提供统一的组件创建与管理（C-FE-05/06/04）
 */

(function() {
    'use strict';

    // 图表实例存储（用于 dispose）
    const _chartInstances = new Map();

    /**
     * 图表工厂（C-FE-06）
     * @param {string} canvasId - Canvas 元素 ID
     * @param {string} type - 图表类型：line/bar/pie/gauge
     * @param {Array} data - 数据数组
     * @param {Object} options - 配置选项
     * @returns {Object} Chart 实例（必须调用 dispose() 卸载）
     */
    function createChart(canvasId, type, data, options) {
        const canvas = document.getElementById(canvasId);
        if (!canvas) {
            console.warn(`Canvas #${canvasId} not found`);
            return null;
        }

        // 销毁旧图表（如果存在）
        if (_chartInstances.has(canvasId)) {
            _chartInstances.get(canvasId).destroy();
        }

        const ctx = canvas.getContext('2d');
        const chart = new Chart(ctx, {
            type: type,
            data: _buildChartData(type, data, options),
            options: _buildChartOptions(type, options)
        });

        _chartInstances.set(canvasId, chart);

        // 添加 dispose 方法
        chart.dispose = function() {
            _chartInstances.delete(canvasId);
            this.destroy();
        };

        return chart;
    }

    /**
     * 构建图表数据
     */
    function _buildChartData(type, data, options) {
        if (!data || data.length === 0) {
            return { labels: [], datasets: [] };
        }

        switch (type) {
            case 'line':
                return {
                    labels: data.map(d => d.label || d.x),
                    datasets: [{
                        label: options.title || '',
                        data: data.map(d => d.value || d.y),
                        borderColor: '#1a56db',
                        backgroundColor: 'rgba(26, 86, 219, 0.1)',
                        fill: true,
                        tension: 0.4
                    }]
                };

            case 'bar':
                return {
                    labels: data.map(d => d.label || d.x),
                    datasets: [{
                        label: options.title || '',
                        data: data.map(d => d.value || d.y),
                        backgroundColor: data.map((_, i) => _getColor(i))
                    }]
                };

            case 'pie':
                return {
                    labels: data.map(d => d.label),
                    datasets: [{
                        data: data.map(d => d.value),
                        backgroundColor: data.map((_, i) => _getColor(i))
                    }]
                };

            case 'gauge':
                // 仪表盘使用环形图模拟
                return {
                    labels: ['健康分', '剩余'],
                    datasets: [{
                        data: [data.value || 0, 100 - (data.value || 0)],
                        backgroundColor: [_getHealthColor(data.value || 0), '#e5e7eb'],
                        circumference: 180,
                        rotation: 270
                    }]
                };

            default:
                return { labels: [], datasets: [] };
        }
    }

    /**
     * 构建图表配置
     */
    function _buildChartOptions(type, options) {
        const baseOptions = {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom'
                }
            }
        };

        if (type === 'pie') {
            baseOptions.plugins.legend = {
                position: 'right'
            };
        }

        if (type === 'gauge') {
            baseOptions.plugins = {
                legend: {
                    display: false
                }
            };
        }

        return Object.assign({}, baseOptions, options || {});
    }

    /**
     * 获取颜色
     */
    function _getColor(index) {
        const colors = [
            '#1a56db', '#059669', '#d97706', '#dc2626',
            '#0284c7', '#7c3aed', '#ec4899', '#65a30d'
        ];
        return colors[index % colors.length];
    }

    /**
     * 根据健康分获取颜色
     */
    function _getHealthColor(score) {
        if (score >= 80) return '#059669'; // 绿
        if (score >= 60) return '#d97706'; // 黄
        return '#dc2626'; // 红
    }

    /**
     * 结论卡片（C-FE-05）
     * @param {HTMLElement} container - 容器元素
     * @param {Object} conclusion - 结论数据
     */
    function createConclusionCard(container, conclusion) {
        if (!container) return;

        const status = conclusion.status || 'insufficient';
        const confidence = conclusion.confidence || 0;
        const evidence = conclusion.evidence || [];
        const suggestions = conclusion.suggestions || [];
        const similarCases = conclusion.similarCases || [];
        const actions = conclusion.actions || [];

        const statusLabels = {
            confirmed: '明确判定',
            uncertain: '不确定',
            insufficient: '数据不足'
        };

        const statusColors = {
            confirmed: 'confirmed',
            uncertain: 'uncertain',
            insufficient: 'insufficient'
        };

        let html = `
            <div class="conclusion-header">
                <span class="conclusion-status ${statusColors[status]}">${statusLabels[status]}</span>
                <span class="conclusion-confidence">置信度: ${(confidence * 100).toFixed(1)}%</span>
            </div>
        `;

        if (evidence.length > 0) {
            html += `
                <div class="evidence-list">
                    <h4>判据</h4>
                    ${evidence.map(e => `
                        <div class="evidence-item">
                            <span>${e.source || e.metric}</span>
                            <span>${e.value || ''} (${(e.contribution * 100).toFixed(0)}%)</span>
                        </div>
                    `).join('')}
                </div>
            `;
        }

        if (suggestions.length > 0) {
            html += `
                <div class="suggestions-list">
                    <h4>建议</h4>
                    <ul>
                        ${suggestions.map(s => `<li>${s}</li>`).join('')}
                    </ul>
                </div>
            `;
        }

        if (similarCases.length > 0) {
            html += `
                <div class="similar-cases">
                    <h4>相似案例</h4>
                    <ul>
                        ${similarCases.map(c => `<li>${c}</li>`).join('')}
                    </ul>
                </div>
            `;
        }

        if (actions.length > 0) {
            html += `
                <div class="actions-list">
                    <h4>操作</h4>
                    ${actions.map(a => `
                        <a href="${a.url}" class="btn btn-small">${a.label}</a>
                    `).join('')}
                </div>
            `;
        }

        container.innerHTML = html;
    }

    /**
     * 四态容器（C-FE-04）
     * @param {HTMLElement} container - 容器元素
     * @param {string} state - 状态：loading/empty/error/forbidden/loaded
     */
    function createStateContainer(container, state) {
        if (!container) return;
        container.dataset.state = state;
    }

    /**
     * 分页组件
     * @param {HTMLElement} container - 容器元素
     * @param {number} total - 总记录数
     * @param {number} page - 当前页码
     * @param {number} pageSize - 每页记录数
     * @param {Function} onPageChange - 页码变更回调
     */
    function createPagination(container, total, page, pageSize, onPageChange) {
        if (!container) return;

        const totalPages = Math.ceil(total / pageSize);
        if (totalPages <= 1) {
            container.innerHTML = '';
            return;
        }

        let html = '';

        // 上一页
        if (page > 1) {
            html += `<button class="btn btn-small" data-page="${page - 1}">上一页</button>`;
        }

        // 页码
        for (let i = 1; i <= totalPages; i++) {
            if (i === page) {
                html += `<span class="current-page">${i}</span>`;
            } else {
                html += `<button class="btn btn-small" data-page="${i}">${i}</button>`;
            }
        }

        // 下一页
        if (page < totalPages) {
            html += `<button class="btn btn-small" data-page="${page + 1}">下一页</button>`;
        }

        container.innerHTML = html;

        // 绑定事件
        container.querySelectorAll('button[data-page]').forEach(btn => {
            btn.addEventListener('click', function() {
                const newPage = parseInt(this.dataset.page);
                onPageChange(newPage);
            });
        });
    }

    // 导出
    window.createChart = createChart;
    window.createConclusionCard = createConclusionCard;
    window.createStateContainer = createStateContainer;
    window.createPagination = createPagination;

    // 页面卸载时清理图表
    window.addEventListener('beforeunload', function() {
        _chartInstances.forEach(chart => chart.destroy());
        _chartInstances.clear();
    });

})();