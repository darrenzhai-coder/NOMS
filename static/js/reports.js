/**
 * 报告页逻辑 - 报告生成/预览/导出
 * F-REP-01/02、Q-03（导出用 GET + query 参数）
 */

(function() {
    'use strict';

    /**
     * 报告 @typedef {Object} Report
     * @property {string} id - 报告ID
     * @property {string} title - 标题
     * @property {string} periodStart - 期间开始
     * @property {string} periodEnd - 期间结束
     * @property {string} generatedAt - 生成时间
     * @property {string} generatedBy - 生成人
     */

    /**
     * 报告页控制器
     */
    class ReportsPage {
        /**
         * @param {ApiClient} apiClient - API 客户端
         * @param {HTMLElement} container - 容器元素
         */
        constructor(apiClient, container) {
            this.api = apiClient;
            this.container = container || document.body;
            this.currentReport = null;
        }

        /**
         * 初始化页面
         */
        async init() {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) stateContainer.dataset.state = 'loading';

            try {
                await this.loadReports();
                this._bindEvents();
            } catch (err) {
                console.error('Reports init error:', err);
                this._handleError(err, stateContainer);
            }
        }

        /**
         * 加载报告列表 GET /api/reports
         */
        async loadReports() {
            const stateContainer = this.container.querySelector('.state-container');
            try {
                if (stateContainer) stateContainer.dataset.state = 'loading';
                const response = await this.api.get('/reports');
                const reports = response.data || [];
                this.renderList(reports);
                if (stateContainer) {
                    stateContainer.dataset.state = reports.length > 0 ? 'loaded' : 'empty';
                }
                return reports;
            } catch (err) {
                console.error('Load reports error:', err);
                if (stateContainer) stateContainer.dataset.state = 'error';
                throw err;
            }
        }

        /**
         * 渲染报告列表
         * @param {Report[]} reports - 报告数组
         */
        renderList(reports) {
            const tbody = this.container.querySelector('#reports-list');
            if (!tbody) return;

            if (!reports || reports.length === 0) {
                tbody.innerHTML = '<tr><td colspan="5" class="empty-cell">暂无报告</td></tr>';
                return;
            }

            tbody.innerHTML = reports.map(report => `
                <tr data-report-id="${this._escapeHtml(report.id)}">
                    <td>${this._escapeHtml(report.title)}</td>
                    <td>${this._escapeHtml(report.periodStart)} ~ ${this._escapeHtml(report.periodEnd)}</td>
                    <td>${this._formatDateTime(report.generatedAt)}</td>
                    <td>${this._escapeHtml(report.generatedBy)}</td>
                    <td>
                        <button class="btn btn-small btn-preview" data-id="${this._escapeHtml(report.id)}">预览</button>
                        <button class="btn btn-small btn-export" data-id="${this._escapeHtml(report.id)}">导出PDF</button>
                    </td>
                </tr>
            `).join('');
        }

        /**
         * 生成报告 POST /api/reports
         */
        async handleGenerate() {
            const btn = this.container.querySelector('#generate-report-btn');
            if (!btn) return;

            const originalText = btn.textContent;
            btn.disabled = true;
            btn.textContent = '生成中...';

            try {
                const response = await this.api.post('/reports');
                if (response) {
                    showToast('报告生成成功', 'success');
                    await this.loadReports();
                }
            } catch (err) {
                console.error('Generate report error:', err);
                showToast('报告生成失败', 'error');
            } finally {
                btn.disabled = false;
                btn.textContent = originalText;
            }
        }

        /**
         * 预览报告 GET /api/reports/{id}
         * @param {string} id - 报告ID
         */
        async handleView(id) {
            if (!id) return;
            try {
                const response = await this.api.get(`/reports/${encodeURIComponent(id)}`);
                const report = response.data;
                if (report) {
                    this.currentReport = report;
                    this._showPreviewDialog(report);
                }
            } catch (err) {
                console.error('Preview report error:', err);
                showToast('预览失败', 'error');
            }
        }

        /**
         * 导出报告 PDF GET /api/reports/{id}/export（Q-03：保持 GET）
         * @param {string} id - 报告ID
         */
        handleExport(id) {
            if (!id) return;
            const url = `/api/reports/${encodeURIComponent(id)}/export?format=pdf`;
            window.open(url, '_blank');
        }

        /**
         * 显示空态/错误态/无权限态
         */
        showEmptyState() { this._setState('empty'); }
        showErrorState() { this._setState('error'); }
        showForbiddenState() { this._setState('forbidden'); }
        _setState(state) {
            const sc = this.container.querySelector('.state-container');
            if (sc) sc.dataset.state = state;
        }

        /**
         * 绑定事件
         */
        _bindEvents() {
            const generateBtn = this.container.querySelector('#generate-report-btn');
            if (generateBtn) generateBtn.addEventListener('click', () => this.handleGenerate());

            const closeBtn = this.container.querySelector('#close-dialog-btn');
            if (closeBtn) closeBtn.addEventListener('click', () => this._hidePreviewDialog());

            const downloadBtn = this.container.querySelector('#download-pdf-btn');
            if (downloadBtn) downloadBtn.addEventListener('click', () => {
                if (this.currentReport) this.handleExport(this.currentReport.id);
            });

            const tbody = this.container.querySelector('#reports-list');
            if (tbody) tbody.addEventListener('click', (e) => {
                const previewBtn = e.target.closest('.btn-preview');
                const exportBtn = e.target.closest('.btn-export');
                if (previewBtn) this.handleView(previewBtn.dataset.id);
                else if (exportBtn) this.handleExport(exportBtn.dataset.id);
            });

            const dialog = this.container.querySelector('#report-dialog');
            if (dialog) dialog.addEventListener('click', (e) => {
                if (e.target === dialog) this._hidePreviewDialog();
            });
        }

        /**
         * 显示预览对话框
         * @param {Report} report - 报告数据
         */
        _showPreviewDialog(report) {
            const dialog = this.container.querySelector('#report-dialog');
            const preview = this.container.querySelector('#report-preview');
            const title = this.container.querySelector('#report-title');
            if (!dialog || !preview) return;
            if (title) title.textContent = report.title || '报告预览';
            preview.innerHTML = this._buildPreviewHtml(report);
            dialog.classList.add('is-open');
        }

        /** 隐藏预览对话框 */
        _hidePreviewDialog() {
            const dialog = this.container.querySelector('#report-dialog');
            if (dialog) dialog.classList.remove('is-open');
            this.currentReport = null;
        }

        /**
         * 构建预览 HTML（含元信息页脚 + 免责声明 AC-REP-01）
         * @param {Report} report - 报告数据
         * @returns {string} HTML 字符串
         */
        _buildPreviewHtml(report) {
            const content = report.content || {};
            const meta = report.meta || {};
            let healthRows = '';
            if (content.healthDistribution) {
                for (const [level, count] of Object.entries(content.healthDistribution)) {
                    healthRows += `<tr><td>${this._escapeHtml(level)}</td><td>${count}</td></tr>`;
                }
            }
            let riskRows = '';
            if (content.topRiskEquipments) {
                for (const [eqId, score] of content.topRiskEquipments) {
                    riskRows += `<tr><td>${this._escapeHtml(eqId)}</td><td>${score.toFixed(1)}</td></tr>`;
                }
            }
            return `
                <div class="report-content">
                    <h2>摘要</h2>
                    <p>${this._escapeHtml(content.summary || '无')}</p>
                    <h2>关键指标</h2>
                    <table class="report-table">
                        <tr><th>指标</th><th>数值</th></tr>
                        <tr><td>设备数</td><td>${content.equipmentCount || 0}</td></tr>
                        <tr><td>诊断数</td><td>${content.diagnosesCount || 0}</td></tr>
                        <tr><td>预警数</td><td>${content.warningsCount || 0}</td></tr>
                        <tr><td>设备利用率</td><td>${((content.utilizationRate || 0) * 100).toFixed(1)}%</td></tr>
                    </table>
                    <h2>健康分布</h2>
                    <table class="report-table"><tr><th>等级</th><th>数量</th></tr>${healthRows}</table>
                    <h2>Top 风险设备</h2>
                    <table class="report-table"><tr><th>设备ID</th><th>健康分</th></tr>${riskRows}</table>
                    <h2>节能与碳减排</h2>
                    <ul class="report-list">
                        <li>预计年节能量：${(content.energySavings?.kwh || 0).toFixed(0)} kWh</li>
                        <li>预计年节省电费：${(content.energySavings?.cost || 0).toFixed(0)} 元</li>
                        <li>预计年碳减排：${(content.carbonReduction?.co2 || 0).toFixed(0)} kg CO₂</li>
                    </ul>
                    <div class="report-footer">
                        <p><strong>生成时间：</strong>${this._formatDateTime(report.generatedAt || '')}</p>
                        <p><strong>生成人：</strong>${this._escapeHtml(report.generatedBy || '')}</p>
                        <p><strong>平台信息：</strong>核电智能运维平台 ${meta.platformVersion || '1.0.0'}</p>
                        <p><strong>模型版本：</strong>${meta.modelVersion || '1.0.0'} | <strong>特征版本：</strong>${meta.featureVersion || '1.0.0'}</p>
                        <p class="disclaimer"><strong>免责声明：</strong>本报告由核电智能运维平台自动生成，仅供参考。诊断结论与预警信息不作为生产控制指令。如需操作，请按正式规程并经值长/运行人员确认。</p>
                    </div>
                </div>`;
        }

        /**
         * 处理错误
         * @param {Error} err - 错误对象
         * @param {HTMLElement} stateContainer - 状态容器
         */
        _handleError(err, stateContainer) {
            if (!stateContainer) return;
            if (err.name === 'ApiError' && (err.code === 401 || err.code === 403)) {
                stateContainer.dataset.state = 'forbidden';
            } else {
                stateContainer.dataset.state = 'error';
            }
        }

        /**
         * HTML 转义
         * @param {string} str - 字符串
         * @returns {string} 转义后的字符串
         */
        _escapeHtml(str) {
            if (!str) return '';
            const div = document.createElement('div');
            div.textContent = str;
            return div.innerHTML;
        }

        /**
         * 格式化日期时间
         * @param {string} isoString - ISO 格式字符串
         * @returns {string} 格式化后的字符串
         */
        _formatDateTime(isoString) {
            if (!isoString) return '';
            try {
                const date = new Date(isoString);
                if (isNaN(date.getTime())) return isoString;
                return date.toLocaleString('zh-CN', {
                    year: 'numeric', month: '2-digit', day: '2-digit',
                    hour: '2-digit', minute: '2-digit'
                });
            } catch {
                return isoString;
            }
        }
    }

    // 导出
    window.ReportsPage = ReportsPage;

    // 页面初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            window.reportsPage = new ReportsPage(window.api, document.body);
            window.reportsPage.init();
        }
    });

})();