/**
 * 知识库检索页 - POST /api/kb/search（逐条引用只读，不构成判定或操作指令）。
 *
 * 与 request.js 的约定保持一致：JSON + X-CSRF-Token + credentials + 超时取消。
 * 本页自行管理 AbortController 与超时定时器，原因是 SPA 切页时需要立刻停止
 * 在途请求（request.js 的全局客户端不支持外部取消）。
 * 进入页面注册的监听与定时器统一登记，由 app.js 的 _cleanupPageState() 调用
 * window.__nomKnowledgeCleanup 释放（M1 切页清理约定）。
 */

(function() {
    'use strict';

    var PAGE_SIZE = 10;
    var REQUEST_TIMEOUT_MS = 15000;
    // 与模板下拉项一致；未登记值不向后端透传，避免拼接口径不一致。
    var CATEGORY_VALUES = ['维修', '设备', '电气', '仪控', '运行'];
    var ESCAPE_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

    var listeners = [];
    var timers = [];
    var abortController = null;
    var stale = false;
    var inFlight = false;
    var initialized = false;
    var resultState = { items: [], total: 0, page: 1 };

    function byId(id) {
        return document.getElementById(id);
    }

    function track(target, type, handler) {
        if (!target) return;
        target.addEventListener(type, handler);
        listeners.push({ target: target, type: type, handler: handler });
    }

    function setTimer(callback, ms) {
        var id = window.setTimeout(callback, ms);
        timers.push(id);
        return id;
    }

    function cleanup() {
        stale = true;
        inFlight = false;
        timers.forEach(function(id) {
            window.clearTimeout(id);
        });
        timers = [];
        if (abortController) {
            try {
                abortController.abort();
            } catch (err) {
                console.error('Knowledge abort error:', err);
            }
            abortController = null;
        }
        listeners.forEach(function(entry) {
            try {
                entry.target.removeEventListener(entry.type, entry.handler);
            } catch (err) {
                console.error('Knowledge listener cleanup error:', err);
            }
        });
        listeners = [];
    }

    function escapeHtml(value) {
        return String(value === null || value === undefined ? '' : value).replace(
            /[&<>"']/g,
            function(ch) {
                return ESCAPE_MAP[ch];
            }
        );
    }

    function textOr(value, fallback) {
        var text = value === null || value === undefined ? '' : String(value).trim();
        return text || fallback;
    }

    /** ingestMode 含独立 dev 词元时加 dev 标识（兼容 dev / dev-rebuild）。 */
    function isDevItem(item) {
        var mode = item ? item.ingestMode : '';
        if (typeof mode !== 'string') return false;
        return /(^|[^a-z])dev([^a-z]|$)/i.test(mode);
    }

    function setState(name) {
        var box = byId('kb-state');
        if (box) box.dataset.state = name;
    }

    function setNotice(message, isError) {
        var notice = byId('kb-notice');
        if (!notice) return;
        if (!message) {
            notice.hidden = true;
            notice.textContent = '';
            notice.classList.remove('kb-notice--danger');
            return;
        }
        notice.textContent = message;
        notice.classList.toggle('kb-notice--danger', !!isError);
        notice.hidden = false;
    }

    function setBusy(busy) {
        var btn = byId('kb-search-btn');
        var results = byId('kb-results');
        if (btn) {
            btn.disabled = busy;
            btn.textContent = busy ? '检索中...' : '检索';
        }
        if (results) results.setAttribute('aria-busy', busy ? 'true' : 'false');
    }

    function hideHint() {
        var hint = byId('kb-hint');
        if (hint) hint.hidden = true;
    }

    function renderMetaItem(label, value) {
        return '<span class="kb-meta-item">' +
            '<span class="kb-meta-label">' + escapeHtml(label) + '</span>' +
            '<span class="kb-meta-value">' + escapeHtml(value) + '</span>' +
            '</span>';
    }

    function renderItem(item, index, offset) {
        var data = item || {};
        var bodyId = 'kb-body-' + offset + '-' + (index + 1);
        var content = textOr(data.content, '');
        var title = textOr(data.title, '未命名条目');
        var category = textOr(data.category, '未分类');
        var classification = textOr(data.classification, '未分级');
        var docId = textOr(data.docId, '-');
        var section = textOr(data.section, '-');
        var updated = data.updatedAt ? window.formatDateTime(data.updatedAt) : '-';
        var pageNo = data.page === null || data.page === undefined || data.page === ''
            ? '-'
            : String(data.page);
        var snippet = textOr(data.snippet, '（无片段摘要）');
        var devChip = isDevItem(data) ? '<span class="kb-chip kb-chip-dev">dev</span>' : '';

        var toggle = '';
        var body = '';
        if (content) {
            toggle = '<div class="kb-item-actions">' +
                '<button class="btn btn-small kb-toggle" type="button" aria-expanded="false"' +
                ' aria-controls="' + bodyId + '">展开全文</button></div>';
            body = '<div class="kb-item-body" id="' + bodyId + '">' +
                escapeHtml(content) + '</div>';
        }

        return '<article class="kb-item" data-kb-id="' + escapeHtml(textOr(data.id, bodyId)) + '">' +
            '<div class="kb-item-head">' +
            '<h2 class="kb-item-title">' + escapeHtml(title) + '</h2>' +
            '<span class="kb-chip">' + escapeHtml(category) + '</span>' +
            devChip +
            '</div>' +
            '<p class="kb-snippet">' + escapeHtml(snippet) + '</p>' +
            '<div class="kb-meta">' +
            renderMetaItem('文档编号', docId) +
            renderMetaItem('章节', section) +
            renderMetaItem('页码', pageNo) +
            renderMetaItem('密级', classification) +
            renderMetaItem('更新', updated) +
            '</div>' +
            toggle + body +
            '</article>';
    }

    function renderResults(items, page) {
        var box = byId('kb-results');
        if (!box) return;
        var offset = Math.max(0, (page - 1) * PAGE_SIZE);
        box.innerHTML = items.map(function(item, index) {
            return renderItem(item, index, offset);
        }).join('');
    }

    function renderSummary(total, page) {
        var summary = byId('kb-summary');
        var totalEl = byId('kb-total');
        var pageInfo = byId('kb-page-info');
        var totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
        if (totalEl) totalEl.textContent = String(total);
        if (pageInfo) pageInfo.textContent = '第 ' + Math.min(page, totalPages) + ' / ' + totalPages + ' 页';
        if (summary) summary.hidden = false;
    }

    function hideSummary() {
        var summary = byId('kb-summary');
        if (summary) summary.hidden = true;
    }

    function renderPagination(total, page) {
        var box = byId('kb-pagination');
        if (!box) return;
        if (typeof window.createPagination !== 'function') {
            box.innerHTML = '';
            return;
        }
        window.createPagination(box, total, page, PAGE_SIZE, function(next) {
            if (stale) return;
            doSearch(next);
        });
    }

    function applyResult(data, page) {
        var items = data && Array.isArray(data.items) ? data.items : [];
        var total = data && typeof data.total === 'number' && isFinite(data.total)
            ? data.total
            : items.length;
        resultState = { items: items, total: total, page: page };

        renderResults(items, page);
        renderPagination(total, page);

        if (items.length === 0) {
            setState('empty');
            if (total > 0) {
                // 页码越界：仍显示总条数，提示用分页回退，避免"共 N 条却空白"。
                renderSummary(total, page);
                setNotice('当前页无返回结果，请使用下方分页切换页码。', false);
            } else {
                hideSummary();
                setNotice('');
            }
            return;
        }
        setState('loaded');
        renderSummary(total, page);
        setNotice('');
    }

    function toggleItem(button) {
        var item = button.closest('.kb-item');
        if (!item) return;
        // 展开态唯一真理源：.kb-item.is-open（aria-expanded 仅作语义镜像）。
        var open = !item.classList.contains('is-open');
        item.classList.toggle('is-open', open);
        button.setAttribute('aria-expanded', open ? 'true' : 'false');
        button.textContent = open ? '收起全文' : '展开全文';
    }

    function handleFailure(message, hasExisting) {
        if (hasExisting) {
            // 已有结果不清空，仅在上方提示错误（要求：失败不影响已渲染内容）。
            setNotice(message, true);
            return;
        }
        setState('error');
        setNotice('', false);
    }

    async function doSearch(page) {
        if (stale || inFlight) return;
        var input = byId('kb-keyword');
        var select = byId('kb-category');
        if (!input || !select) return;

        var keyword = (input.value || '').trim();
        var category = CATEGORY_VALUES.indexOf(select.value) >= 0 ? select.value : '';

        if (!keyword) {
            input.setAttribute('aria-invalid', 'true');
            input.focus();
            setNotice('请输入检索关键词后再检索。', false);
            return;
        }
        input.removeAttribute('aria-invalid');

        var target = Math.max(1, parseInt(page, 10) || 1);
        var hasExisting = resultState.items.length > 0;

        setNotice('', false);
        hideHint();
        setBusy(true);
        inFlight = true;
        if (!hasExisting) setState('loading');

        var controller = new AbortController();
        abortController = controller;
        var timeoutId = setTimer(function() {
            controller.abort();
        }, REQUEST_TIMEOUT_MS);

        try {
            var payload = { keyword: keyword, page: target, page_size: PAGE_SIZE };
            if (category) payload.category = category;

            var csrfMeta = document.querySelector('meta[name="csrf-token"]');
            var headers = { 'Content-Type': 'application/json' };
            if (csrfMeta && csrfMeta.content) headers['X-CSRF-Token'] = csrfMeta.content;

            var response = await fetch('/api/kb/search', {
                method: 'POST',
                headers: headers,
                credentials: 'include',
                body: JSON.stringify(payload),
                signal: controller.signal
            });
            window.clearTimeout(timeoutId);
            if (stale) return;

            if (response.status === 401) {
                window.location.href = '/login';
                return;
            }
            if (response.status === 403) {
                if (hasExisting) {
                    setNotice('无权限访问知识库，请联系管理员确认角色。', true);
                } else {
                    setState('forbidden');
                }
                return;
            }

            var body = null;
            try {
                body = await response.json();
            } catch (err) {
                body = null;
            }
            if (!response.ok || !body || body.code !== 200) {
                var message = body && body.message
                    ? body.message
                    : '检索失败（HTTP ' + response.status + '）';
                throw new Error(message);
            }
            applyResult(body.data || { items: [], total: 0 }, target);
        } catch (err) {
            if (stale) return;
            var isTimeout = err && err.name === 'AbortError';
            var text = isTimeout ? '检索超时，请稍后重试。' : (err && err.message ? err.message : '检索失败，请稍后重试。');
            console.error('Knowledge search error:', err);
            handleFailure(text, hasExisting);
        } finally {
            if (!stale) {
                inFlight = false;
                setBusy(false);
            }
        }
    }

    function init() {
        if (initialized) return;
        var form = byId('kb-search-form');
        if (!form) return;
        initialized = true;
        stale = false;

        track(form, 'submit', function(event) {
            event.preventDefault();
            doSearch(1);
        });

        var input = byId('kb-keyword');
        track(input, 'input', function() {
            if (input) input.removeAttribute('aria-invalid');
        });

        var results = byId('kb-results');
        track(results, 'click', function(event) {
            var button = event.target.closest('.kb-toggle');
            if (button) toggleItem(button);
        });

        // 由 app.js 的 _cleanupPageState() 调用，释放监听/定时器/在途请求。
        window.__nomKnowledgeCleanup = cleanup;
    }

    window.KnowledgePage = { search: doSearch };

    // 外部脚本在 SPA 中被动态插入，DOMContentLoaded 可能已触发：
    // 就绪时立即初始化，避免依赖一次性事件导致切页后不执行。
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();