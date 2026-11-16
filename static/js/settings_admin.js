/**
 * 设置页管理员功能（G04 用户管理、G06 审计日志、G17 平台配置）。
 *
 * 仅在管理员会话下初始化；所有写操作携带 double-submit CSRF 头。
 * 不使用内联 onclick：事件统一绑定到当前页面 DOM，SPA 替换内容后自动释放。
 */

(function () {
    'use strict';

    var PAGE_SIZE = 20;
    var state = {
        auditPage: 1,
        auditTotal: 0,
        dataSources: []
    };

    function csrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta && meta.content ? meta.content : '';
    }

    function escapeHtml(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
        });
    }

    function notify(message, type) {
        if (typeof window.showToast === 'function') {
            window.showToast(message, type || 'info');
        }
    }

    async function requestJson(url, options) {
        var opts = options || {};
        var headers = { 'Content-Type': 'application/json' };
        if (opts.method && opts.method !== 'GET') {
            var token = csrfToken();
            if (token) headers['X-CSRF-Token'] = token;
        }
        var response = await fetch(url, {
            method: opts.method || 'GET',
            headers: headers,
            credentials: 'include',
            body: opts.body === undefined ? undefined : JSON.stringify(opts.body)
        });
        var payload = await response.json().catch(function () { return {}; });
        if (!response.ok || payload.code !== 200) {
            throw new Error(payload.message || ('请求失败：HTTP ' + response.status));
        }
        return payload.data;
    }

    function field(id) {
        return document.getElementById(id);
    }

    function numberValue(id) {
        return Number(field(id).value);
    }

    function setValue(id, value) {
        var el = field(id);
        if (el) el.value = value;
    }

    // ------------------------------------------------------------------
    // 平台配置（G17）
    // ------------------------------------------------------------------
    async function loadPlatformSettings() {
        var data = await requestJson('/api/settings');
        setValue('confidence-high', data.thresholds.confidenceHigh);
        setValue('confidence-low', data.thresholds.confidenceLow);
        setValue('min-valid-sensors', data.thresholds.minValidSensors);
        setValue('weight-anomaly', data.thresholds.healthWeights.anomaly);
        setValue('weight-fault-prob', data.thresholds.healthWeights.faultProb);
        setValue('weight-life-consumed', data.thresholds.healthWeights.lifeConsumed);
        setValue('weight-rul-low', data.thresholds.healthWeights.rulLow);
        setValue('quality-jump-rate', data.thresholds.qualityJumpRateLimit);
        setValue('quality-flatline-points', data.thresholds.qualityFlatlinePoints);
        setValue('retention-days', data.retention.retentionDays);
        setValue('retention-time-series', data.retention.timeSeriesDays);
        setValue('retention-structured', data.retention.structuredDays);
        setValue('retention-unstructured', data.retention.unstructuredDays);
        setValue('retention-audit', data.retention.auditDays);
        state.dataSources = data.dataSources || [];
        renderDataSources(state.dataSources, data.retention.refuelingCycleDays);
    }

    function renderDataSources(sources, refuelingDays) {
        var container = field('data-source-list');
        if (!container) return;
        var refueling = document.createElement('p');
        refueling.className = 'text-muted';
        refueling.textContent = '换料周期折算值：' + refuelingDays + ' 天（只读）';
        container.innerHTML = '';
        container.appendChild(refueling);
        if (!sources || sources.length === 0) {
            var empty = document.createElement('p');
            empty.className = 'text-muted';
            empty.textContent = '当前未配置外部数据源（见 config/sources.yaml）。';
            container.appendChild(empty);
            return;
        }
        var table = document.createElement('table');
        table.className = 'admin-table';
        table.innerHTML = '<thead><tr><th>名称</th><th>类型</th><th>端点</th>' +
            '<th>轮询(ms)</th><th>超时(s)</th><th>质量位</th></tr></thead><tbody></tbody>';
        var tbody = table.querySelector('tbody');
        sources.forEach(function (source) {
            var row = document.createElement('tr');
            row.innerHTML = '<td>' + escapeHtml(source.name) + '</td>' +
                '<td>' + escapeHtml(source.type) + '</td>' +
                '<td>' + escapeHtml(source.endpoint) + '</td>' +
                '<td>' + escapeHtml(source.pollIntervalMs) + '</td>' +
                '<td>' + escapeHtml(source.timeoutSeconds) + '</td>' +
                '<td>' + escapeHtml(source.qualityFallback) + '</td>';
            tbody.appendChild(row);
        });
        container.appendChild(table);
    }

    function collectPlatformSettings() {
        return {
            thresholds: {
                confidenceHigh: numberValue('confidence-high'),
                confidenceLow: numberValue('confidence-low'),
                minValidSensors: numberValue('min-valid-sensors'),
                healthWeights: {
                    anomaly: numberValue('weight-anomaly'),
                    faultProb: numberValue('weight-fault-prob'),
                    lifeConsumed: numberValue('weight-life-consumed'),
                    rulLow: numberValue('weight-rul-low')
                },
                qualityJumpRateLimit: numberValue('quality-jump-rate'),
                qualityFlatlinePoints: numberValue('quality-flatline-points')
            },
            retention: {
                retentionDays: numberValue('retention-days'),
                timeSeriesDays: numberValue('retention-time-series'),
                structuredDays: numberValue('retention-structured'),
                unstructuredDays: numberValue('retention-unstructured'),
                auditDays: numberValue('retention-audit')
            }
        };
    }

    async function savePlatformSettings() {
        var button = field('save-platform-settings-btn');
        button.disabled = true;
        try {
            await requestJson('/api/settings', {
                method: 'PUT',
                body: collectPlatformSettings()
            });
            notify('配置已保存', 'success');
            await loadPlatformSettings();
        } catch (err) {
            notify(err.message, 'error');
            // 保存失败时回读服务端原值，确保界面与磁盘一致。
            try { await loadPlatformSettings(); } catch (ignored) { /* 保留原界面 */ }
        } finally {
            button.disabled = false;
        }
    }

    // ------------------------------------------------------------------
    // 账号管理（G04）
    // ------------------------------------------------------------------
    function userRow(user) {
        var status = user.disabled ? '已禁用' : '正常';
        var actions = '<button class="btn btn-sm" data-user-action="toggle" data-user-id="' +
            escapeHtml(user.id) + '" data-disabled="' + (user.disabled ? '1' : '0') + '">' +
            (user.disabled ? '启用' : '禁用') + '</button> ' +
            '<button class="btn btn-sm" data-user-action="reset" data-user-id="' +
            escapeHtml(user.id) + '">重置口令</button> ' +
            '<button class="btn btn-sm btn-danger" data-user-action="delete" data-user-id="' +
            escapeHtml(user.id) + '">删除</button>';
        return '<tr><td>' + escapeHtml(user.username) + '</td>' +
            '<td>' + escapeHtml(user.role) + '</td>' +
            '<td>' + escapeHtml(status) + '</td>' +
            '<td>' + actions + '</td></tr>';
    }

    async function loadUsers() {
        var data = await requestJson('/api/users');
        var tbody = field('users-table-body');
        if (!tbody) return;
        if (!data.items || data.items.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4">暂无用户</td></tr>';
            return;
        }
        tbody.innerHTML = data.items.map(userRow).join('');
    }

    async function createUser(event) {
        event.preventDefault();
        var username = field('new-username').value.trim();
        var role = field('new-user-role').value;
        var password = field('new-user-password').value;
        if (!username) {
            notify('请填写用户名', 'error');
            return;
        }
        var body = { username: username, role: role };
        if (password) body.password = password;
        try {
            var data = await requestJson('/api/users', { method: 'POST', body: body });
            if (data.temporaryPassword) {
                window.prompt('用户已创建。请复制一次性临时口令（仅显示一次）', data.temporaryPassword);
            } else {
                notify('用户已创建', 'success');
            }
            field('create-user-form').reset();
            await loadUsers();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    async function handleUserAction(event) {
        var button = event.target.closest('[data-user-action]');
        if (!button) return;
        var userId = button.getAttribute('data-user-id');
        var action = button.getAttribute('data-user-action');
        try {
            if (action === 'toggle') {
                var disabled = button.getAttribute('data-disabled') !== '1';
                await requestJson('/api/users/' + encodeURIComponent(userId), {
                    method: 'PUT',
                    body: { disabled: disabled }
                });
                notify(disabled ? '账号已禁用，旧会话已失效' : '账号已启用', 'success');
            } else if (action === 'reset') {
                if (!window.confirm('确定重置该用户口令？')) return;
                var data = await requestJson(
                    '/api/users/' + encodeURIComponent(userId) + '/reset-password',
                    { method: 'POST', body: {} }
                );
                window.prompt('口令已重置。请复制一次性临时口令（仅显示一次）', data.temporaryPassword);
            } else if (action === 'delete') {
                if (!window.confirm('确定删除该用户？此操作保留审计记录。')) return;
                await requestJson('/api/users/' + encodeURIComponent(userId), { method: 'DELETE' });
                notify('用户已删除', 'success');
            }
            await loadUsers();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ------------------------------------------------------------------
    // 审计日志（G06）
    // ------------------------------------------------------------------
    function auditQuery() {
        var params = new URLSearchParams();
        params.set('page', String(state.auditPage));
        params.set('pageSize', String(PAGE_SIZE));
        [
            ['actor', 'audit-filter-actor'],
            ['action', 'audit-filter-action'],
            ['result', 'audit-filter-result'],
            ['start', 'audit-filter-start'],
            ['end', 'audit-filter-end']
        ].forEach(function (pair) {
            var value = field(pair[1]).value.trim();
            if (value) params.set(pair[0], value);
        });
        return params;
    }

    function auditRow(entry) {
        return '<tr><td>' + escapeHtml(entry.ts) + '</td>' +
            '<td>' + escapeHtml(entry.actor) + '</td>' +
            '<td>' + escapeHtml(entry.role) + '</td>' +
            '<td>' + escapeHtml(entry.action) + '</td>' +
            '<td>' + escapeHtml(entry.targetType) + ':' + escapeHtml(entry.targetId) + '</td>' +
            '<td>' + escapeHtml(entry.result) + '</td></tr>';
    }

    async function loadAudit() {
        var data = await requestJson('/api/audit?' + auditQuery().toString());
        state.auditTotal = data.total;
        var tbody = field('audit-table-body');
        if (tbody) {
            tbody.innerHTML = (!data.items || data.items.length === 0)
                ? '<tr><td colspan="6">暂无审计记录</td></tr>'
                : data.items.map(auditRow).join('');
        }
        var pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
        field('audit-page-info').textContent =
            '第 ' + data.page + ' / ' + pages + ' 页，共 ' + data.total + ' 条';
        field('audit-prev-btn').disabled = data.page <= 1;
        field('audit-next-btn').disabled = data.page >= pages;
    }

    async function queryAudit(event) {
        if (event) event.preventDefault();
        state.auditPage = 1;
        try {
            await loadAudit();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    async function changePage(delta) {
        state.auditPage = Math.max(1, state.auditPage + delta);
        try {
            await loadAudit();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    async function exportAudit() {
        var filters = {};
        [
            ['actor', 'audit-filter-actor'],
            ['action', 'audit-filter-action'],
            ['result', 'audit-filter-result'],
            ['start', 'audit-filter-start'],
            ['end', 'audit-filter-end']
        ].forEach(function (pair) {
            var value = field(pair[1]).value.trim();
            if (value) filters[pair[0]] = value;
        });
        try {
            var response = await fetch('/api/audit/export', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-Token': csrfToken()
                },
                credentials: 'include',
                body: JSON.stringify(filters)
            });
            if (!response.ok) {
                var payload = await response.json().catch(function () { return {}; });
                throw new Error(payload.message || '导出失败');
            }
            var blob = await response.blob();
            var url = URL.createObjectURL(blob);
            var link = document.createElement('a');
            link.href = url;
            link.download = 'audit-export.csv';
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(url);
            notify('审计日志已导出', 'success');
            await loadAudit();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ------------------------------------------------------------------
    // 初始化
    // ------------------------------------------------------------------
    function init() {
        var user = window.CURRENT_USER || {};
        if (user.role !== 'admin') return;

        var saveBtn = field('save-platform-settings-btn');
        if (saveBtn) saveBtn.addEventListener('click', savePlatformSettings);

        var createForm = field('create-user-form');
        if (createForm) createForm.addEventListener('submit', createUser);
        var usersBody = field('users-table-body');
        if (usersBody) usersBody.addEventListener('click', handleUserAction);

        var auditForm = field('audit-filter-form');
        if (auditForm) auditForm.addEventListener('submit', queryAudit);
        var prevBtn = field('audit-prev-btn');
        if (prevBtn) prevBtn.addEventListener('click', function () { changePage(-1); });
        var nextBtn = field('audit-next-btn');
        if (nextBtn) nextBtn.addEventListener('click', function () { changePage(1); });
        var exportBtn = field('audit-export-btn');
        if (exportBtn) exportBtn.addEventListener('click', exportAudit);

        Promise.all([
            loadPlatformSettings().catch(function (err) { notify(err.message, 'error'); }),
            loadUsers().catch(function (err) { notify(err.message, 'error'); }),
            loadAudit().catch(function (err) { notify(err.message, 'error'); })
        ]);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();