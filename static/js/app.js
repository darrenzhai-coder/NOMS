/**
 * 应用入口 - 客户端路由与页面初始化
 */

(function() {
    'use strict';

    /**
     * 应用主类
     */
    class App {
        constructor() {
            this.routes = new Map();
            this.currentRoute = window.location.pathname;
        }

        /**
         * 初始化应用
         */
        async init() {
            // 注册路由
            this._registerRoutes();

            // 检查认证状态
            if (!this.checkAuth()) {
                if (this.currentRoute !== '/login') {
                    window.location.href = '/login';
                    return;
                }
            }

            // 加载当前页面
            await this.loadPage(this.currentRoute);

            // 绑定全局事件
            this._bindEvents();
        }

        /**
         * 注册路由
         */
        _registerRoutes() {
            // 路由由服务端处理，前端只负责页面初始化
            // 这里可以注册页面特定的初始化函数
        }

        /**
         * 检查认证状态
         */
        checkAuth() {
            return !!window.CURRENT_USER && window.CURRENT_USER.is_authenticated;
        }

        /**
         * 加载页面
         */
        async loadPage(route) {
            // 页面特定的初始化逻辑
            // 各页面在各自的模板中通过 scripts 块定义
            this.currentRoute = route;

            // 更新导航激活状态
            this._updateNavActive(route);
        }

        /**
         * 导航到指定路由
         */
        navigate(route) {
            window.history.pushState(null, '', route);
            this.loadPage(route);
        }

        /**
         * 更新导航激活状态
         */
        _updateNavActive(route) {
            document.querySelectorAll('.nav-link').forEach(link => {
                const href = link.getAttribute('href');
                if (href === route) {
                    link.classList.add('active');
                } else {
                    link.classList.remove('active');
                }
            });
        }

        /**
         * 绑定全局事件
         */
        _bindEvents() {
            // 监听浏览器前进/后退
            window.addEventListener('popstate', () => {
                this.loadPage(window.location.pathname);
            });

            // 拦截导航链接点击
            document.addEventListener('click', (e) => {
                const link = e.target.closest('a');
                if (!link) return;

                const href = link.getAttribute('href');
                if (!href) return;

                // 只处理相对路径
                if (href.startsWith('/') && !href.startsWith('//')) {
                    // 跳过外部链接和下载链接
                    if (link.target === '_blank' || link.download) {
                        return;
                    }

                    e.preventDefault();
                    this.navigate(href);
                }
            });

            // 注销
            const logoutBtn = document.querySelector('.btn-logout');
            if (logoutBtn) {
                logoutBtn.addEventListener('click', async () => {
                    await this.logout();
                });
            }
        }

        /**
         * 注销
         */
        async logout() {
            try {
                const response = await fetch('/api/auth/logout', {
                    method: 'POST',
                    headers: {
                        'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]').content
                    },
                    credentials: 'include'
                });

                if (response.ok) {
                    window.location.href = '/login';
                }
            } catch (err) {
                console.error('Logout error:', err);
                showToast('注销失败', 'error');
            }
        }
    }

    // 启动应用
    document.addEventListener('DOMContentLoaded', () => {
        window.app = new App();
        window.app.init();
    });

})();