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
        const chartData = _buildChartData(type, data, options);
        const chartOptions = _buildChartOptions(type, options);

        let chart;
        if (typeof Chart !== 'undefined') {
            // Chart.js 可用 → 使用 Chart.js 渲染
            chart = new Chart(ctx, { type: type, data: chartData, options: chartOptions });
        } else {
            // Chart.js 不可用 → Canvas 2D fallback
            chart = _renderCanvasChart(canvas, ctx, type, chartData, chartOptions);
        }

        _chartInstances.set(canvasId, chart);

        chart.dispose = function() {
            _chartInstances.delete(canvasId);
            if (this.destroy) this.destroy();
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

    // ============================================================
    // Canvas 2D fallback（Chart.js 不可用时使用原生 Canvas API）
    // ============================================================

    function _renderCanvasChart(canvas, ctx, type, data, options) {
        if (!canvas.width || !canvas.height) {
            const p = canvas.parentElement;
            canvas.width = (p && p.clientWidth) || 400;
            canvas.height = (p && p.clientHeight) || 300;
        }
        const w = canvas.width, h = canvas.height;
        const fn = type === 'pie' ? _renderCanvasPie
                 : type === 'line' ? _renderCanvasLine
                 : type === 'bar'  ? _renderCanvasBar
                 : _renderCanvasDefault;
        fn(ctx, w, h, data, options);
        return {
            destroy: function() { ctx.clearRect(0, 0, w, h); },
            update:  function() { fn(ctx, w, h, data, options); }
        };
    }

    function _renderCanvasPie(ctx, w, h, data) {
        ctx.clearRect(0, 0, w, h);
        const labels = data.labels || [];
        const ds = (data.datasets && data.datasets[0]) || {};
        const values = ds.data || [];
        const colors = ds.backgroundColor || [];
        const total = values.reduce(function(s, v) { return s + (v || 0); }, 0);

        if (total === 0) {
            ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif';
            ctx.textAlign = 'center'; ctx.fillText('暂无数据', w / 2, h / 2);
            return;
        }

        var cx = w * 0.35, cy = h / 2, r = Math.min(w * 0.28, h * 0.38);
        var angle = -Math.PI / 2;
        values.forEach(function(val, i) {
            var slice = ((val || 0) / total) * 2 * Math.PI;
            ctx.beginPath(); ctx.moveTo(cx, cy);
            ctx.arc(cx, cy, r, angle, angle + slice); ctx.closePath();
            ctx.fillStyle = colors[i] || _getColor(i); ctx.fill();
            ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.stroke();
            angle += slice;
        });

        var lx = w * 0.68, ly = cy - labels.length * 11;
        ctx.font = '12px sans-serif'; ctx.textAlign = 'left';
        labels.forEach(function(label, i) {
            ctx.fillStyle = colors[i] || _getColor(i);
            ctx.fillRect(lx, ly, 12, 12);
            ctx.fillStyle = '#374151';
            ctx.fillText(label + ': ' + (values[i] || 0), lx + 16, ly + 10);
            ly += 22;
        });
    }

    function _renderCanvasLine(ctx, w, h, data) {
        ctx.clearRect(0, 0, w, h);
        var labels = data.labels || [];
        var ds = (data.datasets && data.datasets[0]) || {};
        var values = ds.data || [];
        var color = ds.borderColor || '#1a56db';

        if (values.length === 0) {
            ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif';
            ctx.textAlign = 'center'; ctx.fillText('暂无数据', w / 2, h / 2);
            return;
        }

        var pad = { t: 20, r: 20, b: 35, l: 45 };
        var cw = w - pad.l - pad.r, ch = h - pad.t - pad.b;
        var vals = values.map(function(v) { return v || 0; });
        var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
        var range = hi - lo || 1;
        var yMin = Math.floor(lo - range * 0.1), yMax = Math.ceil(hi + range * 0.1);

        ctx.font = '10px sans-serif'; ctx.textAlign = 'right';
        for (var i = 0; i <= 5; i++) {
            var y = pad.t + ch - (i / 5) * ch;
            ctx.fillStyle = '#6b7280';
            ctx.fillText((yMin + (yMax - yMin) * i / 5).toFixed(0), pad.l - 6, y + 3);
            ctx.strokeStyle = '#e5e7eb';
            ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
        }

        ctx.textAlign = 'center'; ctx.fillStyle = '#6b7280';
        var step = Math.max(1, Math.ceil(labels.length / 7));
        labels.forEach(function(label, i) {
            if (i % step !== 0 && i !== labels.length - 1) return;
            var x = pad.l + (i / (labels.length - 1 || 1)) * cw;
            ctx.fillText(label, x, h - pad.b + 14);
        });

        ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.beginPath();
        vals.forEach(function(val, i) {
            var x = pad.l + (i / (vals.length - 1 || 1)) * cw;
            var y = pad.t + ch - ((val - yMin) / (yMax - yMin)) * ch;
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.stroke();

        ctx.fillStyle = color;
        vals.forEach(function(val, i) {
            var x = pad.l + (i / (vals.length - 1 || 1)) * cw;
            var y = pad.t + ch - ((val - yMin) / (yMax - yMin)) * ch;
            ctx.beginPath(); ctx.arc(x, y, 3, 0, 2 * Math.PI); ctx.fill();
        });
    }

    function _renderCanvasBar(ctx, w, h, data) {
        ctx.clearRect(0, 0, w, h);
        var labels = data.labels || [];
        var ds = (data.datasets && data.datasets[0]) || {};
        var values = ds.data || [];
        var colors = ds.backgroundColor || [];

        if (values.length === 0) {
            ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif';
            ctx.textAlign = 'center'; ctx.fillText('暂无数据', w / 2, h / 2);
            return;
        }

        var pad = { t: 20, r: 20, b: 35, l: 45 };
        var cw = w - pad.l - pad.r, ch = h - pad.t - pad.b;
        var max = Math.max.apply(null, values.map(function(v) { return v || 0; })) || 1;
        var barW = cw / values.length * 0.7, gap = cw / values.length * 0.3;

        ctx.font = '10px sans-serif'; ctx.textAlign = 'right';
        for (var i = 0; i <= 5; i++) {
            var y = pad.t + ch - (i / 5) * ch;
            ctx.fillStyle = '#6b7280';
            ctx.fillText((max * i / 5).toFixed(0), pad.l - 6, y + 3);
            ctx.strokeStyle = '#e5e7eb';
            ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
        }

        values.forEach(function(val, i) {
            var x = pad.l + i * (barW + gap) + gap / 2;
            var barH = ((val || 0) / max) * ch, y = pad.t + ch - barH;
            ctx.fillStyle = colors[i] || _getColor(i);
            ctx.fillRect(x, y, barW, barH);
            ctx.fillStyle = '#6b7280'; ctx.textAlign = 'center'; ctx.font = '10px sans-serif';
            ctx.fillText(labels[i] || '', x + barW / 2, h - pad.b + 14);
        });
    }

    function _renderCanvasDefault(ctx, w, h) {
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif';
        ctx.textAlign = 'center'; ctx.fillText('不支持的图表类型', w / 2, h / 2);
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
                html += `<span class="current-page" aria-current="page">${i}</span>`;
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
    window.destroyAllCharts = function() {
        _chartInstances.forEach(function(chart) { if (chart.destroy) chart.destroy(); });
        _chartInstances.clear();
    };

    // 页面卸载时清理图表
    window.addEventListener('beforeunload', function() {
        _chartInstances.forEach(chart => chart.destroy());
        _chartInstances.clear();
    });

})();