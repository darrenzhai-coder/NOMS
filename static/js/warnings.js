/**
 * 预警待办与处理留痕逻辑 - F-WARN-02
 */

(function() {
    'use strict';

    /**
     * 预警值对象
     * @typedef {Object} Warning
     * @property {string} id
     * @property {string} equipmentId
     * @property {string} faultModeCode
     * @property {string} level
     * @property {string} type
     * @property {string} status
     * @property {string} ruleId
     * @property {string} ruleVersion
     * @property {number} value
     * @property {number} threshold
     * @property {string} firstSeenAt
     * @property {string} lastSeenAt
     * @property {string} handledBy
     * @property {string} handledAt
     * @property {string} handleNote
     * @property {number} count
     */

    /**
     * 预警待办页面控制器
     */
    class WarningsPage {
        /**
         * @param {ApiClient} apiClient
         * @param {HTMLElement} container
         */
        constructor(apiClient, container) {
            this.api = apiClient;
            this.container = container || document.body;
            this.currentWarning = null;
        }

        /**
         * 初始化页面
         */
        async init() {
            this._bindEvents();
            await this.loadWarnings();
        }

        /**
         * 加载预警列表
         * @param {string} level
         * @param {string} status
         * @param {string} equipmentId
         */
        async loadWarnings(level, status, equipmentId) {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'loading';
            }

            try {
                const params = {};
                if (level) params.level = level;
                if (status) params.status = status;
                if (equipmentId) params.equipment_id = equipmentId;

                const response = await this.api.get('/api/warnings', params);

                if (response.code === 200) {
                    this.renderTable(response.data || []);

                    if (stateContainer) {
                        stateContainer.dataset.state = 'loaded';
                    }
                } else {
                    this.showErrorState(new Error(response.message || '加载失败'));
                }
            } catch (err) {
                console.error('Load warnings error:', err);
                this.showErrorState(err);
            }
        }

        /**
         * 渲染表格
         * @param {Warning[]} warnings
         */
        renderTable(warnings) {
            const tbody = this.container.querySelector('#warnings-list');
            if (!tbody) return;

            if (!warnings || warnings.length === 0) {
                this.showEmptyState();
                return;
            }

            tbody.innerHTML = warnings.map(warning => `
                <tr data-warning-id="${warning.id}">
                    <td>
                        <span class="level-badge level-${warning.level}">
                            ${this._getLevelLabel(warning.level)}
                        </span>
                    </td>
                    <td>${this._escapeHtml(warning.equipmentName || '-')}</td>
                    <td>${this._escapeHtml(warning.faultModeCode || '-')}</td>
                    <td>
                        <span class="status-badge status-${warning.status}">
                            ${this._getStatusLabel(warning.status)}
                        </span>
                    </td>
                    <td>${warning.count || 1} 次</td>
                    <td>
                        <div class="time-info">
                            <div>首次: ${formatDateTime(warning.firstSeenAt)}</div>
                            <div>最近: ${formatDateTime(warning.lastSeenAt)}</div>
                        </div>
                    </td>
                    <td>
                        <div class="action-group">
                            <button class="btn btn-small btn-handle" data-id="${warning.id}">处理</button>
                        </div>
                    </td>
                </tr>
            `).join('');
        }

        /**
         * 处理过滤
         */
        handleFilter() {
            this.loadWarnings(
                this._getLevel(),
                this._getStatus(),
                this._getEquipmentId()
            );
        }

        /**
         * 操作人标识（优先会话用户名，回退匿名）
         */
        _actor() {
            const user = window.CURRENT_USER || {};
            return user.username || user.name || 'anonymous';
        }

        /**
         * 确认预警
         */
        async handleAcknowledge(id) {
            try {
                const by = encodeURIComponent(this._actor());
                const response = await this.api.post(`/api/warnings/${id}/ack?by=${by}`, {});

                if (response.code === 200) {
                    showToast('已确认', 'success');
                    this._closeHandleDialog();
                    this.loadWarnings();
                } else if (response.code === 409) {
                    showToast('预警状态已变更，请刷新后重试', 'error');
                    this.loadWarnings();
                } else {
                    showToast(response.message || '确认失败', 'error');
                }
            } catch (err) {
                showToast('网络错误', 'error');
            }
        }

        /**
         * 解决预警
         */
        async handleResolve(id) {
            try {
                const by = encodeURIComponent(this._actor());
                const response = await this.api.post(`/api/warnings/${id}/resolve?by=${by}`, {});

                if (response.code === 200) {
                    showToast('已解决', 'success');
                    this._closeHandleDialog();
                    this.loadWarnings();
                } else if (response.code === 409) {
                    showToast('预警状态已变更，请刷新后重试', 'error');
                    this.loadWarnings();
                } else {
                    showToast(response.message || '解决失败', 'error');
                }
            } catch (err) {
                showToast('网络错误', 'error');
            }
        }

        /**
         * 打开处理对话框
         */
        openHandleDialog(warning) {
            this.currentWarning = warning;
            const dialog = this.container.querySelector('#handle-dialog');
            if (dialog) {
                dialog.classList.add('is-open');
                dialog.querySelector('#handle-note').value = '';
            }
        }

        /**
         * 关闭处理对话框
         */
        _closeHandleDialog() {
            const dialog = this.container.querySelector('#handle-dialog');
            if (dialog) {
                dialog.classList.remove('is-open');
            }
            this.currentWarning = null;
        }

        /**
         * 显示空态
         */
        showEmptyState() {
            const tbody = this.container.querySelector('#warnings-list');
            if (tbody) {
                tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">暂无预警</td></tr>';
            }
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
                    <button class="btn" onclick="warningsPage.loadWarnings()">重试</button>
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
         * 绑定事件
         */
        _bindEvents() {
            // 筛选按钮
            const filterBtn = this.container.querySelector('#filter-btn');
            if (filterBtn) {
                filterBtn.addEventListener('click', () => this.handleFilter());
            }

            // 表格操作事件（委托）
            const tbody = this.container.querySelector('#warnings-list');
            if (tbody) {
                tbody.addEventListener('click', (e) => {
                    const handleBtn = e.target.closest('.btn-handle');
                    if (handleBtn) {
                        const row = handleBtn.closest('tr');
                        const warning = {
                            id: handleBtn.dataset.id,
                            level: row.querySelector('.level-badge')?.textContent,
                            status: row.querySelector('.status-badge')?.textContent
                        };
                        this.openHandleDialog(warning);
                    }
                });
            }

            // 处理对话框按钮
            const acknowledgeBtn = this.container.querySelector('#acknowledge-btn');
            if (acknowledgeBtn) {
                acknowledgeBtn.addEventListener('click', () => {
                    if (this.currentWarning) {
                        this.handleAcknowledge(this.currentWarning.id);
                    }
                });
            }

            const resolveBtn = this.container.querySelector('#resolve-btn');
            if (resolveBtn) {
                resolveBtn.addEventListener('click', () => {
                    if (this.currentWarning) {
                        this.handleResolve(this.currentWarning.id);
                    }
                });
            }

            // 取消按钮
            const cancelBtn = this.container.querySelector('#cancel-btn');
            if (cancelBtn) {
                cancelBtn.addEventListener('click', () => this._closeHandleDialog());
            }

            // 导出按钮
            const exportBtn = this.container.querySelector('#export-btn');
            if (exportBtn) {
                exportBtn.addEventListener('click', () => this._exportWarnings());
            }
        }

        /**
         * 获取等级筛选
         */
        _getLevel() {
            const select = this.container.querySelector('#level-filter');
            return select ? select.value : '';
        }

        /**
         * 获取状态筛选
         */
        _getStatus() {
            const select = this.container.querySelector('#status-filter');
            return select ? select.value : '';
        }

        /**
         * 获取设备筛选
         */
        _getEquipmentId() {
            const select = this.container.querySelector('#equipment-filter');
            return select ? select.value : '';
        }

        /**
         * 获取处理备注
         */
        _getHandleNote() {
            const input = this.container.querySelector('#handle-note');
            return input ? input.value.trim() : '';
        }

        /**
         * 获取等级标签
         */
        _getLevelLabel(level) {
            const labels = {
                critical: '严重',
                major: '重要',
                minor: '一般',
                info: '提示'
            };
            return labels[level] || level;
        }

        /**
         * 获取状态标签
         */
        _getStatusLabel(status) {
            const labels = {
                active: '待处理',
                acknowledged: '已确认',
                resolved: '已解决',
                expired: '已过期'
            };
            return labels[status] || status;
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
         * 导出预警
         */
        _exportWarnings() {
            showToast('导出功能开发中', 'info');
        }
    }

    // 导出
    window.WarningsPage = WarningsPage;

    // 页面初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            window.warningsPage = new WarningsPage(window.api, document.body);
            window.warningsPage.init();
        }
    });

})();