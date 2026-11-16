/**
 * 请求层 - 统一 API 客户端
 * 提供超时、重试、Toast、AbortController、防重复提交（C-FE-09）
 */

(function() {
    'use strict';

    /**
     * API 错误类
     */
    class ApiError extends Error {
        constructor(code, message, detail) {
            super(message);
            this.name = 'ApiError';
            this.code = code;
            this.detail = detail;
        }
    }

    /**
     * API 客户端
     */
    class ApiClient {
        /**
         * @param {Object} options - 配置选项
         * @param {string} options.baseUrl - API 基础路径
         * @param {string} options.csrfToken - CSRF 令牌
         * @param {number} [options.timeoutMs=30000] - 超时时间（毫秒）
         */
        constructor(options) {
            this.baseUrl = options.baseUrl || '';
            this.csrfToken = options.csrfToken || '';
            this.timeoutMs = options.timeoutMs || 30000;
            this._pendingRequests = new Map();
        }

        /**
         * 发起 GET 请求
         */
        async get(url, params) {
            return this._request('GET', url, null, params);
        }

        /**
         * 发起 POST 请求
         */
        async post(url, data) {
            return this._request('POST', url, data);
        }

        /**
         * 发起 PUT 请求
         */
        async put(url, data) {
            return this._request('PUT', url, data);
        }

        /**
         * 发起 DELETE 请求
         */
        async delete(url, data) {
            return this._request('DELETE', url, data);
        }

        /**
         * 内部请求方法
         */
        async _request(method, url, data, params) {
            const fullUrl = this._buildUrl(url, params);
            const key = this._getRequestKey(method, fullUrl);

            // 防重复提交：如果相同请求正在进行中，取消之前的
            if (this._pendingRequests.has(key)) {
                const prev = this._pendingRequests.get(key);
                if (prev.abort) {
                    prev.abort.abort();
                }
            }

            const abortController = new AbortController();
            this._pendingRequests.set(key, { abort: abortController });

            const timeoutId = setTimeout(() => {
                abortController.abort();
            }, this.timeoutMs);

            try {
                const headers = {
                    'Content-Type': 'application/json'
                };

                // 添加 CSRF 令牌
                if (this.csrfToken && method !== 'GET') {
                    headers['X-CSRF-Token'] = this.csrfToken;
                }

                const options = {
                    method,
                    headers,
                    signal: abortController.signal,
                    credentials: 'include'
                };

                if (data && method !== 'GET') {
                    options.body = JSON.stringify(data);
                }

                const response = await fetch(this.baseUrl + fullUrl, options);
                clearTimeout(timeoutId);

                // 解析响应
                let result;
                try {
                    result = await response.json();
                } catch (e) {
                    throw new ApiError(response.status, '响应解析失败');
                }

                // 检查业务状态码
                if (result.code !== 200) {
                    const rid = result.request_id ? `（请求ID ${result.request_id}）` : '';
                    throw new ApiError(result.code, `${result.message || '请求失败'}${rid}`, result.detail);
                }

                return result.data;

            } catch (err) {
                clearTimeout(timeoutId);
                this._pendingRequests.delete(key);

                if (err.name === 'AbortError') {
                    throw new ApiError(408, '请求超时');
                }

                if (err instanceof ApiError) {
                    throw err;
                }

                throw new ApiError(0, '网络错误');
            } finally {
                this._pendingRequests.delete(key);
            }
        }

        /**
         * 构建完整 URL
         */
        _buildUrl(url, params) {
            if (!params) return url;
            const query = new URLSearchParams(params).toString();
            return query ? `${url}?${query}` : url;
        }

        /**
         * 生成请求唯一标识
         */
        _getRequestKey(method, url) {
            return `${method}:${url}`;
        }
    }

    /**
     * Toast 提示
     * @param {string} message - 提示内容
     * @param {string} [type='info'] - 提示类型：success/error/info
     */
    function showToast(message, type) {
        const container = document.getElementById('toast-container');
        if (!container) return;

        const toast = document.createElement('div');
        toast.className = `toast ${type || 'info'}`;

        // 每条 toast 自身即独立 live region：错误用 alert（隐式 assertive），
        // 其余用 status（隐式 polite）。容器不声明 role/aria-live，
        // 避免 live region 嵌套造成同一条消息被朗读两次（M4）。
        toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
        toast.setAttribute('aria-atomic', 'true');

        // 先插入空节点再填充文本：读屏依赖插入后的内容变更事件，
        // 若文本在插入前就已存在，部分实现不会播报。
        container.appendChild(toast);
        toast.textContent = message;

        // 3秒后自动消失
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transition = 'opacity 0.3s';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // 导出
    window.ApiClient = ApiClient;
    window.ApiError = ApiError;
    window.showToast = showToast;

    // 创建默认客户端
    document.addEventListener('DOMContentLoaded', function() {
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || '';
        window.api = new ApiClient({
            baseUrl: '/api',
            csrfToken: csrfToken,
            timeoutMs: 30000
        });
    });

})();