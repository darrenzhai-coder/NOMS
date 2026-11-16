/**
 * 设备台账逻辑 - F-EQ-01
 */

(function() {
    'use strict';

    /**
     * 设备值对象
     * @typedef {Object} Device
     * @property {string} id
     * @property {string} code
     * @property {string} name
     * @property {string} model
     * @property {string} category
     * @property {string} status
     * @property {number} healthScore
     * @property {number} version
     */

    /**
     * 设备台账页面控制器
     */
    class EquipmentPage {
        /**
         * @param {ApiClient} apiClient
         * @param {HTMLElement} container
         */
        constructor(apiClient, container) {
            this.api = apiClient;
            this.container = container || document.body;
            this.currentPage = 1;
            this.pageSize = 20;
            this.total = 0;
        }

        /**
         * 初始化页面
         */
        async init() {
            this._bindEvents();
            await this.loadList();
        }

        /**
         * 加载设备列表
         * @param {string} keyword
         * @param {string} status
         * @param {string} category
         * @param {number} page
         */
        async loadList(keyword, status, category, page) {
            const stateContainer = this.container.querySelector('.state-container');
            if (stateContainer) {
                stateContainer.dataset.state = 'loading';
            }

            try {
                const params = {
                    page: page || this.currentPage,
                    page_size: this.pageSize
                };

                if (keyword) params.search = keyword;
                if (status) params.status = status;
                if (category) params.category = category;

                const response = await this.api.get('/api/equipment', params);

                if (response.code === 200) {
                    const data = response.data;
                    this.total = data.total || 0;
                    this.currentPage = data.page || 1;

                    this.renderTable(data.items || [], this.total, this.currentPage, this.pageSize);

                    if (stateContainer) {
                        stateContainer.dataset.state = 'loaded';
                    }
                } else {
                    this.showErrorState(new Error(response.message || '加载失败'));
                }
            } catch (err) {
                console.error('Load equipment error:', err);
                this.showErrorState(err);
            }
        }

        /**
         * 渲染表格
         * @param {Device[]} devices
         * @param {number} total
         * @param {number} page
         * @param {number} pageSize
         */
        renderTable(devices, total, page, pageSize) {
            const tbody = this.container.querySelector('#equipment-list');
            if (!tbody) return;

            if (!devices || devices.length === 0) {
                this.showEmptyState();
                return;
            }

            tbody.innerHTML = devices.map(device => `
                <tr data-device-id="${device.id}">
                    <td>
                        <span class="device-code">${this._escapeHtml(device.code)}</span>
                        ${device.version > 1 ? '<span class="version-badge">v' + device.version + '</span>' : ''}
                    </td>
                    <td>${this._escapeHtml(device.name)}</td>
                    <td>
                        <span class="category-badge">${this._escapeHtml(device.category || '-')}</span>
                    </td>
                    <td>
                        <span class="status-badge status-${device.status}">
                            ${this._getStatusLabel(device.status)}
                        </span>
                    </td>
                    <td>
                        <span class="health-score ${this._getHealthColor(device.healthScore)}">
                            ${device.healthScore ? device.healthScore.toFixed(0) : '-'}
                        </span>
                    </td>
                    <td>
                        <div class="action-group">
                            <a href="/equipment/${device.id}" class="btn btn-small">查看</a>
                            <button class="btn btn-small btn-edit" data-id="${device.id}">编辑</button>
                            <button class="btn btn-small btn-delete" data-id="${device.id}">删除</button>
                        </div>
                    </td>
                </tr>
            `).join('');

            this.renderPagination(total, page, pageSize);
        }

        /**
         * 渲染分页
         */
        renderPagination(total, page, pageSize) {
            const container = this.container.querySelector('#pagination');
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
            const start = Math.max(1, page - 2);
            const end = Math.min(totalPages, page + 2);

            for (let i = start; i <= end; i++) {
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

            // 总记录数
            html += `<span class="total-info">共 ${total} 条</span>`;

            container.innerHTML = html;

            // 绑定事件
            container.querySelectorAll('button[data-page]').forEach(btn => {
                btn.addEventListener('click', () => {
                    this.loadList(
                        this._getKeyword(),
                        this._getStatus(),
                        this._getCategory(),
                        parseInt(btn.dataset.page)
                    );
                });
            });
        }

        /**
         * 处理搜索
         */
        handleSearch() {
            this.currentPage = 1;
            this.loadList(
                this._getKeyword(),
                this._getStatus(),
                this._getCategory(),
                1
            );
        }

        /**
         * 新增设备
         */
        async handleAdd() {
            const dialog = this._showEditDialog('新增设备');
            const result = await dialog;

            if (result) {
                try {
                    const response = await this.api.post('/api/equipment', result);
                    if (response.code === 200) {
                        showToast('新增成功', 'success');
                        this.loadList();
                    } else {
                        showToast(response.message || '新增失败', 'error');
                    }
                } catch (err) {
                    showToast('网络错误', 'error');
                }
            }
        }

        /**
         * 编辑设备
         */
        async handleEdit(id) {
            try {
                const response = await this.api.get(`/api/equipment/${id}`);
                if (response.code === 200) {
                    const dialog = this._showEditDialog('编辑设备', response.data);
                    const result = await dialog;

                    if (result) {
                        const updateRes = await this.api.put(`/api/equipment/${id}`, result);
                        if (updateRes.code === 200) {
                            showToast('更新成功', 'success');
                            this.loadList();
                        } else {
                            showToast(updateRes.message || '更新失败', 'error');
                        }
                    }
                }
            } catch (err) {
                showToast('加载设备信息失败', 'error');
            }
        }

        /**
         * 删除设备（软删除）
         */
        async handleDelete(id) {
            if (!confirm('确定要删除该设备吗？删除后历史记录仍可查。')) {
                return;
            }

            try {
                const response = await this.api.delete(`/api/equipment/${id}`);
                if (response.code === 200) {
                    showToast('删除成功（软删除）', 'success');
                    this.loadList();
                } else {
                    showToast(response.message || '删除失败', 'error');
                }
            } catch (err) {
                showToast('网络错误', 'error');
            }
        }

        /**
         * 显示空态
         */
        showEmptyState() {
            const tbody = this.container.querySelector('#equipment-list');
            if (tbody) {
                tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">暂无设备数据</td></tr>';
            }

            const pagination = this.container.querySelector('#pagination');
            if (pagination) {
                pagination.innerHTML = '';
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
                    <button class="btn" onclick="equipmentPage.loadList()">重试</button>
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
            // 搜索按钮
            const searchBtn = this.container.querySelector('#search-btn');
            if (searchBtn) {
                searchBtn.addEventListener('click', () => this.handleSearch());
            }

            // 回车搜索
            const searchInput = this.container.querySelector('#search-input');
            if (searchInput) {
                searchInput.addEventListener('keypress', (e) => {
                    if (e.key === 'Enter') {
                        this.handleSearch();
                    }
                });
            }

            // 筛选器
            const statusFilter = this.container.querySelector('#status-filter');
            const categoryFilter = this.container.querySelector('#category-filter');
            if (statusFilter || categoryFilter) {
                const onChange = () => this.handleSearch();
                if (statusFilter) statusFilter.addEventListener('change', onChange);
                if (categoryFilter) categoryFilter.addEventListener('change', onChange);
            }

            // 新增按钮
            const addBtn = this.container.querySelector('#add-equipment-btn');
            if (addBtn) {
                addBtn.addEventListener('click', () => this.handleAdd());
            }

            // 表格操作事件（委托）
            const tbody = this.container.querySelector('#equipment-list');
            if (tbody) {
                tbody.addEventListener('click', (e) => {
                    const editBtn = e.target.closest('.btn-edit');
                    const deleteBtn = e.target.closest('.btn-delete');

                    if (editBtn) {
                        this.handleEdit(editBtn.dataset.id);
                    } else if (deleteBtn) {
                        this.handleDelete(deleteBtn.dataset.id);
                    }
                });
            }
        }

        /**
         * 获取搜索关键词
         */
        _getKeyword() {
            const input = this.container.querySelector('#search-input');
            return input ? input.value.trim() : '';
        }

        /**
         * 获取状态筛选
         */
        _getStatus() {
            const select = this.container.querySelector('#status-filter');
            return select ? select.value : '';
        }

        /**
         * 获取分类筛选
         */
        _getCategory() {
            const select = this.container.querySelector('#category-filter');
            return select ? select.value : '';
        }

        /**
         * 获取状态标签
         */
        _getStatusLabel(status) {
            const labels = {
                online: '在线',
                maintenance: '维护中',
                retired: '已退役',
                decommissioned: '已报废'
            };
            return labels[status] || status;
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
         * 显示编辑对话框
         */
        _showEditDialog(title, data) {
            return new Promise((resolve) => {
                const dialog = document.createElement('div');
                dialog.className = 'dialog is-open';
                dialog.innerHTML = `
                    <div class="dialog-content">
                        <h3>${title}</h3>
                        <form id="equipment-form">
                            <div class="form-group">
                                <label>设备编码</label>
                                <input type="text" name="code" value="${data?.code || ''}" required>
                            </div>
                            <div class="form-group">
                                <label>设备名称</label>
                                <input type="text" name="name" value="${data?.name || ''}" required>
                            </div>
                            <div class="form-group">
                                <label>型号</label>
                                <input type="text" name="model" value="${data?.model || ''}">
                            </div>
                            <div class="form-group">
                                <label>分类</label>
                                <select name="category">
                                    <option value="pump" ${data?.category === 'pump' ? 'selected' : ''}>泵</option>
                                    <option value="valve" ${data?.category === 'valve' ? 'selected' : ''}>阀门</option>
                                    <option value="motor" ${data?.category === 'motor' ? 'selected' : ''}>电机</option>
                                    <option value="other" ${data?.category === 'other' || !data?.category ? 'selected' : ''}>其他</option>
                                </select>
                            </div>
                            <div class="form-group">
                                <label>状态</label>
                                <select name="status">
                                    <option value="online" ${data?.status === 'online' ? 'selected' : ''}>在线</option>
                                    <option value="maintenance" ${data?.status === 'maintenance' ? 'selected' : ''}>维护中</option>
                                    <option value="retired" ${data?.status === 'retired' ? 'selected' : ''}>已退役</option>
                                </select>
                            </div>
                            <div class="dialog-actions">
                                <button type="button" class="btn btn-primary" id="save-btn">保存</button>
                                <button type="button" class="btn" id="cancel-btn">取消</button>
                            </div>
                        </form>
                    </div>
                `;

                document.body.appendChild(dialog);

                dialog.querySelector('#save-btn').addEventListener('click', () => {
                    const form = dialog.querySelector('#equipment-form');
                    const formData = new FormData(form);
                    const result = {
                        code: formData.get('code'),
                        name: formData.get('name'),
                        model: formData.get('model'),
                        category: formData.get('category'),
                        status: formData.get('status')
                    };
                    document.body.removeChild(dialog);
                    resolve(result);
                });

                dialog.querySelector('#cancel-btn').addEventListener('click', () => {
                    document.body.removeChild(dialog);
                    resolve(null);
                });
            });
        }
    }

    // 导出
    window.EquipmentPage = EquipmentPage;

    // 页面初始化
    document.addEventListener('DOMContentLoaded', function() {
        if (window.api) {
            window.equipmentPage = new EquipmentPage(window.api, document.body);
            window.equipmentPage.init();
        }
    });

})();