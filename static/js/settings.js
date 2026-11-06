/**
 * 设置页逻辑（F-SYS-01/02/03/04/06）
 * 设置页控制器：账号管理、审计日志、数据源、阈值规则
 */

import { ApiClient } from './request.js';

export class SettingsPage {
  constructor(apiClient, container) {
    this.api = apiClient;
    this.container = container;
  }

  async init() {
    await this.loadSettings();
    await this.loadUsers();
    await this.loadAuditLog();
    await this.loadDataSources();
    this.bindEvents();
  }

  async loadSettings() {
    const data = await this.api.get('/api/settings');
    this.renderSettings(data);
  }

  async saveSettings() {
    const data = this.collectSettings();
    await this.api.put('/api/settings', data);
    showToast('设置已保存', 'success');
  }

  async loadUsers() {
    const users = await this.api.get('/api/users');
    this.renderUsers(users);
  }

  async handleAddUser(user) {
    await this.api.post('/api/users', user);
    await this.loadUsers();
  }

  async handleEditUser(id, updates) {
    await this.api.put(`/api/users/${id}`, updates);
    await this.loadUsers();
  }

  async handleDeleteUser(id) {
    if (!confirm('确定删除？')) return;
    await this.api.delete(`/api/users/${id}`);
    await this.loadUsers();
  }

  async handleResetPassword(id) {
    await this.api.post(`/api/users/${id}/reset-password`);
    showToast('密码已重置', 'success');
  }

  async loadAuditLog() {
    const logs = await this.api.get('/api/audit');
    this.renderAuditLog(logs);
  }

  async loadDataSources() {
    const sources = await this.api.get('/api/data-sources');
    this.renderDataSources(sources);
  }

  async handleSwitchSource(kind) {
    await this.api.put('/api/data-sources/active', { kind });
    showToast('数据源已切换', 'success');
    await this.loadDataSources();
  }

  bindEvents() {
    this.container.querySelector('#save-settings-btn')?.addEventListener('click', () => this.saveSettings());
    this.container.querySelector('#add-user-btn')?.addEventListener('click', () => this.showAddUserDialog());
  }

  renderSettings(data) {
    const container = this.container.querySelector('#settings-form');
    if (!container) return;
    container.innerHTML = Object.entries(data).map(([key, value]) => `
      <div class="form-group">
        <label>${key}</label>
        <input type="text" name="${key}" value="${value}" />
      </div>
    `).join('');
  }

  renderUsers(users) {
    const container = this.container.querySelector('#users-table tbody');
    if (!container) return;
    container.innerHTML = users.map(u => `
      <tr>
        <td>${escapeHtml(u.username)}</td>
        <td>${escapeHtml(u.role)}</td>
        <td>${escapeHtml(u.status)}</td>
        <td>
          <button class="btn btn-sm" data-action="edit" data-id="${u.id}">编辑</button>
          <button class="btn btn-sm btn-danger" data-action="delete" data-id="${u.id}">删除</button>
        </td>
      </tr>
    `).join('');
  }

  renderAuditLog(logs) {
    const container = this.container.querySelector('#audit-table tbody');
    if (!container) return;
    container.innerHTML = logs.slice(0, 50).map(l => `
      <tr>
        <td>${escapeHtml(l.actor)}</td>
        <td>${escapeHtml(l.action)}</td>
        <td>${escapeHtml(l.target)}</td>
        <td>${formatDateTime(l.at)}</td>
      </tr>
    `).join('');
  }

  renderDataSources(sources) {
    const container = this.container.querySelector('#data-sources');
    if (!container) return;
    container.innerHTML = sources.map(s => `
      <div class="source-item">
        <span class="badge ${s.active ? 'active' : ''}">${escapeHtml(s.kind)}</span>
        <span class="status ${s.available ? 'available' : 'unavailable'}">
          ${s.available ? '可用' : '不可用'}
        </span>
        ${s.active ? '<span class="badge active">当前</span>' : `
          <button class="btn btn-sm" data-action="switch" data-kind="${escapeHtml(s.kind)}">切换</button>
        `}
      </div>
    `).join('');
  }

  showEmptyState() { showState(this.container, 'empty'); }
  showErrorState(error) { showState(this.container, 'error', error.message); }
  showForbiddenState() { showState(this.container, 'forbidden'); }
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function showState(container, state, message) {
  container.querySelectorAll('[data-state]').forEach(el => el.style.display = 'none');
  const stateEl = container.querySelector(`[data-state="${state}"]`);
  if (stateEl) {
    stateEl.style.display = 'block';
    if (message) stateEl.querySelector('.message').textContent = message;
  }
}