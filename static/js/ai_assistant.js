/* AI 运维助手侧栏（F-KB-02、ADR-0021）。
   在 SPA 中常驻：面板 DOM 位于 #app-content 之外，切页不重建、不丢失对话。
   所有回答仅作建议，服务端强制 decisionScope=advisory 且需人工确认。 */
(function () {
    'use strict';

    var API = {
        status: '/api/assistant/status',
        context: '/api/assistant/context',
        chat: '/api/assistant/chat'
    };
    var REFRESH_MS = 30000;

    var state = {
        open: false,
        busy: false,
        timer: null,
        initialized: false
    };

    function byId(id) {
        return document.getElementById(id);
    }

    function csrfToken() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.content : '';
    }

    function request(path, options) {
        var opts = options || {};
        var headers = { 'Accept': 'application/json' };
        if (opts.body !== undefined) {
            headers['Content-Type'] = 'application/json';
            headers['X-CSRF-Token'] = csrfToken();
        }
        return fetch(path, {
            method: opts.method || 'GET',
            credentials: 'include',
            headers: headers,
            body: opts.body === undefined ? undefined : JSON.stringify(opts.body)
        }).then(function (resp) {
            if (resp.status === 401) {
                window.location.href = '/login';
                throw new Error('unauthorized');
            }
            return resp.json().then(function (payload) {
                if (!resp.ok || (payload && typeof payload.code === 'number' && payload.code !== 200)) {
                    var message = (payload && payload.message) || ('HTTP ' + resp.status);
                    throw new Error(message);
                }
                return payload ? payload.data : null;
            });
        });
    }

    function setStatus(text, stateName) {
        var badge = byId('ai-status-badge');
        if (!badge) return;
        badge.textContent = text;
        badge.setAttribute('data-state', stateName || 'unknown');
    }

    function setMeta(data) {
        var source = byId('ai-meta-source');
        var time = byId('ai-meta-time');
        if (source) {
            var label = data && data.dataSource === 'simulated' ? '仿真数据' : (data && data.dataSource) || '—';
            source.textContent = '数据源：' + label;
        }
        if (time) {
            var generated = data && data.generatedAt ? new Date(data.generatedAt) : null;
            time.textContent = '更新：' + (generated ? generated.toLocaleTimeString('zh-CN') : '—');
        }
    }

    function appendMessage(role, text, meta) {
        var list = byId('ai-messages');
        if (!list) return null;
        var node = document.createElement('div');
        node.className = 'ai-msg ' + (role === 'user' ? 'user' : 'bot');
        if (meta && meta.degraded) node.classList.add('is-degraded');
        node.textContent = text;
        if (meta && meta.tag) {
            var tag = document.createElement('span');
            tag.className = 'ai-msg-tag';
            tag.textContent = meta.tag;
            node.appendChild(tag);
        }
        list.appendChild(node);
        list.scrollTop = list.scrollHeight;
        return node;
    }

    function refreshContext() {
        return request(API.context).then(function (data) {
            setMeta(data || {});
            return data;
        }).catch(function (err) {
            if (err && err.message === 'unauthorized') return;
            setMeta({});
        });
    }

    function refreshStatus() {
        return request(API.status).then(function (data) {
            if (!data) return;
            if (data.state === 'ok') {
                setStatus('已连接 ' + (data.model || ''), 'ok');
            } else if (data.state === 'degraded') {
                setStatus('模板模式（无密钥）', 'degraded');
            } else {
                setStatus('离线模板', 'disabled');
            }
        }).catch(function (err) {
            if (err && err.message === 'unauthorized') return;
            setStatus('不可用', 'disabled');
        });
    }

    function renderAnswer(data) {
        var text = (data && data.answer) || '（无回答）';
        var tagParts = [];
        if (data && data.mode === 'llm') {
            tagParts.push('模型：' + (data.model || 'llm'));
        } else {
            tagParts.push('模板降级：' + ((data && data.degradeReason) || '未启用 LLM'));
        }
        if (data && data.requiresHumanApproval) tagParts.push('需人工确认');
        if (data && data.dataSource === 'simulated') tagParts.push('仿真数据');
        appendMessage('bot', text, {
            degraded: !!(data && data.mode !== 'llm'),
            tag: tagParts.join('｜')
        });
    }

    function submit(question) {
        if (state.busy) return;
        var text = (question || '').trim();
        if (!text) return;
        state.busy = true;
        var send = byId('ai-send');
        var input = byId('ai-input');
        if (send) send.disabled = true;
        if (input) input.disabled = true;
        appendMessage('user', text);
        var pending = appendMessage('bot', '正在分析当前运维数据…');
        request(API.chat, { method: 'POST', body: { question: text, include_context: true } })
            .then(function (data) {
                if (pending && pending.parentNode) pending.parentNode.removeChild(pending);
                renderAnswer(data || {});
            })
            .catch(function (err) {
                if (pending && pending.parentNode) pending.parentNode.removeChild(pending);
                if (err && err.message === 'unauthorized') return;
                appendMessage('bot', '请求失败：' + (err && err.message ? err.message : '未知错误') +
                    '\n可稍后重试，或检查网络与 LLM 配置。', { degraded: true });
            })
            .then(function () {
                state.busy = false;
                if (send) send.disabled = false;
                if (input) {
                    input.disabled = false;
                    input.value = '';
                    input.focus();
                }
            });
    }

    function openPanel() {
        var panel = byId('ai-panel');
        var trigger = byId('ai-trigger');
        if (!panel) return;
        state.open = true;
        panel.classList.add('is-open');
        panel.setAttribute('aria-hidden', 'false');
        document.body.classList.add('ai-open');
        if (trigger) trigger.setAttribute('aria-expanded', 'true');
        if (!state.initialized) {
            state.initialized = true;
            refreshStatus();
            refreshContext();
        }
        if (state.timer) clearInterval(state.timer);
        state.timer = setInterval(function () {
            if (state.open) refreshContext();
        }, REFRESH_MS);
        var input = byId('ai-input');
        if (input) setTimeout(function () { input.focus(); }, 60);
    }

    function closePanel() {
        var panel = byId('ai-panel');
        var trigger = byId('ai-trigger');
        if (!panel) return;
        state.open = false;
        panel.classList.remove('is-open');
        panel.setAttribute('aria-hidden', 'true');
        document.body.classList.remove('ai-open');
        if (trigger) {
            trigger.setAttribute('aria-expanded', 'false');
            trigger.focus();
        }
        if (state.timer) {
            clearInterval(state.timer);
            state.timer = null;
        }
    }

    function init() {
        var trigger = byId('ai-trigger');
        var panel = byId('ai-panel');
        if (!trigger || !panel) return;

        trigger.addEventListener('click', function () {
            if (state.open) closePanel();
            else openPanel();
        });

        var closeBtn = byId('ai-panel-close');
        if (closeBtn) closeBtn.addEventListener('click', closePanel);

        var form = byId('ai-compose');
        if (form) {
            form.addEventListener('submit', function (event) {
                event.preventDefault();
                var input = byId('ai-input');
                submit(input ? input.value : '');
            });
        }

        var input = byId('ai-input');
        if (input) {
            input.addEventListener('keydown', function (event) {
                if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault();
                    submit(input.value);
                }
            });
        }

        var refreshBtn = byId('ai-context-refresh');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', function () {
                refreshStatus();
                refreshContext().then(function () {
                    appendMessage('bot', '已刷新运维上下文快照（数据源：仿真）。', { tag: '数据刷新' });
                });
            });
        }

        document.addEventListener('keydown', function (event) {
            if (event.key !== 'Escape' || !state.open) return;
            if (panel.contains(document.activeElement)) closePanel();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();