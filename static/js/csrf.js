/**
 * CSRF 令牌管理
 * C-SEC-11：CSRF 双提交令牌
 */

(function() {
    'use strict';

    /**
     * 获取 CSRF 令牌
     * @returns {string} CSRF 令牌
     */
    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.content : '';
    }

    /**
     * 刷新 CSRF 令牌
     * @returns {Promise<string>} 新的 CSRF 令牌
     */
    async function refreshCsrfToken() {
        try {
            const response = await fetch('/api/csrf', {
                method: 'GET',
                credentials: 'include'
            });

            if (response.ok) {
                const data = await response.json();
                const token = data.csrf_token || data.token;

                if (token) {
                    // 更新 meta 标签
                    const meta = document.querySelector('meta[name="csrf-token"]');
                    if (meta) {
                        meta.content = token;
                    }

                    // 更新表单中的隐藏域
                    document.querySelectorAll('input[name="csrf_token"]').forEach(input => {
                        input.value = token;
                    });

                    return token;
                }
            }
        } catch (err) {
            console.error('Refresh CSRF token error:', err);
        }

        return getCsrfToken();
    }

    /**
     * 向表单注入 CSRF 令牌
     * @param {FormData} formData - 表单数据
     * @returns {FormData} 注入后的表单数据
     */
    function injectCsrf(formData) {
        const token = getCsrfToken();
        if (token) {
            formData.set('csrf_token', token);
        }
        return formData;
    }

    /**
     * 请求拦截器：自动附加 CSRF 令牌
     */
    function setupCsrfInterceptor() {
        // 拦截 fetch
        const originalFetch = window.fetch;
        window.fetch = function(input, options) {
            const opts = options || {};
            const headers = opts.headers || {};

            // 对非 GET 请求附加 CSRF 令牌
            if (opts.method && opts.method !== 'GET') {
                const token = getCsrfToken();
                if (token) {
                    // 合并 headers
                    if (headers instanceof Headers) {
                        headers.set('X-CSRF-Token', token);
                    } else {
                        headers['X-CSRF-Token'] = token;
                    }
                }
            }

            return originalFetch(input, { ...opts, headers });
        };

        // 拦截 XMLHttpRequest
        const originalXHROpen = XMLHttpRequest.prototype.open;
        const originalXHRSetHeader = XMLHttpRequest.prototype.setRequestHeader;

        XMLHttpRequest.prototype.open = function(method, url) {
            this._method = method;
            return originalXHROpen.apply(this, arguments);
        };

        XMLHttpRequest.prototype.setRequestHeader = function(header, value) {
            // 如果是非 GET 请求且没有设置 CSRF 令牌
            if (this._method !== 'GET' && header.toLowerCase() === 'x-csrf-token') {
                return originalXHRSetHeader.call(this, header, value);
            }
            return originalXHRSetHeader.apply(this, arguments);
        };

        // 在 send 时添加 CSRF 令牌
        const originalXHRSend = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.send = function(body) {
            if (this._method !== 'GET') {
                const token = getCsrfToken();
                if (token) {
                    this.setRequestHeader('X-CSRF-Token', token);
                }
            }
            return originalXHRSend.call(this, body);
        };
    }

    // 导出
    window.getCsrfToken = getCsrfToken;
    window.refreshCsrfToken = refreshCsrfToken;
    window.injectCsrf = injectCsrf;
    window.setupCsrfInterceptor = setupCsrfInterceptor;

    // 自动初始化
    document.addEventListener('DOMContentLoaded', function() {
        setupCsrfInterceptor();
    });

})();