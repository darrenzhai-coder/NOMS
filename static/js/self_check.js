/**
 * 自检页逻辑（F-SYS-04/06）
 * 自检页控制器：健康检查、平台信息
 */

import { ApiClient } from './request.js';

export class SelfCheckPage {
  constructor(apiClient, container) {
    this.api = apiClient;
    this.container = container;
  }

  async init() {
    await this.loadCheckReport();
    this.bindEvents();
  }

  async loadCheckReport() {
    showState(this.container, 'loading');
    try {
      const report = await this.api.get('/api/health', { detailed: true });
      this.renderReport(report);
      this.renderPlatformInfo(report.platform);
      showState(this.container, 'loaded');
    } catch (err) {
      if (err.status === 403) showState(this.container, 'forbidden');
      else showState(this.container, 'error', err.message);
    }
  }

  async handleRunCheck() {
    const btn = this.container.querySelector('#run-check-btn');
    btn.disabled = true;
    btn.textContent = '检查中...';
    try {
      await this.api.get('/api/health?detailed=true');
      await this.loadCheckReport();
    } finally {
      btn.disabled = false;
      btn.textContent = '重新检查';
    }
  }

  bindEvents() {
    this.container.querySelector('#run-check-btn')?.addEventListener('click', () => this.handleRunCheck());
  }

  renderReport(report) {
    const container = this.container.querySelector('#check-report');
    if (!container) return;

    const items = report.checks || [];
    container.innerHTML = items.map(item => `
      <div class="check-item ${item.ok ? 'ok' : 'fail'}">
        <span class="status-icon">${item.ok ? '✓' : '✗'}</span>
        <span class="name">${escapeHtml(item.name)}</span>
        <span class="detail">${escapeHtml(item.detail || '')}</span>
      </div>
    `).join('');

    // 风险提示
    this.renderWarnings(items);
  }

  renderWarnings(items) {
    const warnings = [];
    const fs = items.find(i => i.name === 'fs_type');
    if (fs && !fs.ok) warnings.push('数据目录位于网络文件系统，WAL 可能损坏');
    const locale = items.find(i => i.name === 'locale');
    if (locale && !locale.ok) warnings.push('locale 非 UTF-8，中文与路径可能乱码');
    const port = items.find(i => i.name === 'port');
    const auth = this.container.dataset.authEnabled === 'true';
    const listenHost = this.container.dataset.listenHost;
    if (!auth && listenHost !== '127.0.0.1' && port && port.ok) {
      warnings.push('认证关闭但监听非回环地址，存在安全风险');
    }

    const container = this.container.querySelector('#risk-warnings');
    if (!container) return;
    if (warnings.length === 0) {
      container.innerHTML = '<div class="no-warnings">未检测到风险</div>';
      return;
    }
    container.innerHTML = warnings.map(w => `
      <div class="warning-item">
        <span class="warning-icon">⚠</span>
        <span>${escapeHtml(w)}</span>
      </div>
    `).join('');
  }

  renderPlatformInfo(platform) {
    const container = this.container.querySelector('#platform-info');
    if (!container || !platform) return;
    container.innerHTML = `
      <div class="info-row"><span>操作系统</span><span>${escapeHtml(platform.os || '-')}</span></div>
      <div class="info-row"><span>架构</span><span>${escapeHtml(platform.arch || '-')}</span></div>
      <div class="info-row"><span>glibc</span><span>${escapeHtml(platform.glibc || '-')}</span></div>
      <div class="info-row"><span>数据目录</span><span>${escapeHtml(platform.dataDir || '-')}</span></div>
      <div class="info-row"><span>locale</span><span>${escapeHtml(platform.locale || '-')}</span></div>
      <div class="info-row"><span>大小写敏感</span><span>${platform.caseSensitive ? '是' : '否'}</span></div>
    `;
  }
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