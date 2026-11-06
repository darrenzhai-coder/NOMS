/**
 * 应用入口 - SPA 路由与页面初始化
 * 渐进式 SPA：fetch + DOMParser + history API
 * 左侧导航固定，右侧 #app-content 动态替换，页面脚本从 #page-scripts 提取执行
 */

(function() {
    'use strict';

    class App {
        constructor() {
            this.currentRoute = window.location.pathname;
        }

        async init() {
            var isAuthenticated = await this.checkAuth();

            if (!isAuthenticated) {
                if (this.currentRoute !== '/login') {
                    window.location.href = '/login';
                    return;
                }
            } else {
                if (this.currentRoute === '/login') {
                    window.location.href = '/dashboard';
                    return;
                }
            }

            // 首次加载：内容已在 DOM 中，只需执行页面脚本
            this._executePageScripts();
            this._updateNavActive(this.currentRoute);
            this._bindEvents();
        }

        async checkAuth() {
            try {
                var response = await fetch('/api/auth/session', { credentials: 'include' });
                var result = await response.json();
                if (result.code === 200 && result.data && result.data.user) {
                    window.CURRENT_USER = {
                        id: result.data.user.id,
                        username: result.data.user.username,
                        name: result.data.user.username,
                        role: result.data.user.role,
                        is_authenticated: true,
                        mustChangePassword: result.data.user.mustChangePassword || false,
                        avatar: null
                    };
                    return true;
                }
                return false;
            } catch (err) {
                return !!window.CURRENT_USER && window.CURRENT_USER.is_authenticated;
            }
        }

        /**
         * SPA 路由：fetch 目标页面 → DOMParser 提取 #app-content + #page-scripts → 替换 DOM
         */
        async loadPage(route) {
            this.currentRoute = route;
            this._updateNavActive(route);

            var content = document.getElementById('app-content');
            if (!content) {
                window.location.href = route;
                return;
            }

            // 清理旧图表实例
            if (window.destroyAllCharts) {
                window.destroyAllCharts();
            }

            // 清理旧页面脚本
            document.querySelectorAll('script[data-page-script]').forEach(function(s) {
                s.remove();
            });

            content.style.opacity = '0.5';

            try {
                var response = await fetch(route, { credentials: 'include' });

                if (response.status === 401) {
                    window.location.href = '/login';
                    return;
                }

                if (!response.ok) throw new Error('HTTP ' + response.status);

                var html = await response.text();
                var doc = new DOMParser().parseFromString(html, 'text/html');

                // 提取并替换内容
                var newContent = doc.getElementById('app-content');
                if (newContent) {
                    content.innerHTML = newContent.innerHTML;
                }

                // 提取并执行页面脚本
                var pageScripts = doc.getElementById('page-scripts');
                if (pageScripts) {
                    this._runScripts(pageScripts.content.querySelectorAll('script'));
                }

                // 更新标题
                var newTitle = doc.querySelector('title');
                if (newTitle) document.title = newTitle.textContent;

                content.style.opacity = '1';

            } catch (err) {
                console.error('Load page error:', err);
                content.style.opacity = '1';
                if (typeof showToast === 'function') {
                    showToast('页面加载失败', 'error');
                }
            }
        }

        /**
         * 首次加载：执行当前页面 #page-scripts 模板中的脚本
         */
        _executePageScripts() {
            var template = document.getElementById('page-scripts');
            if (!template) return;
            this._runScripts(template.content.querySelectorAll('script'));
        }

        /**
         * 执行脚本列表（innerHTML 插入的 script 不执行，需手动创建）
         * SPA 模式下脚本在 DOMContentLoaded 之后动态执行，
         * 临时替换 addEventListener 让 DOMContentLoaded 监听器立即执行
         */
        _runScripts(scripts) {
            var origAddEventListener = document.addEventListener.bind(document);
            document.addEventListener = function(type, listener, options) {
                if (type === 'DOMContentLoaded' && document.readyState !== 'loading') {
                    try {
                        listener.call(document, new Event('DOMContentLoaded'));
                    } catch (e) {
                        console.error('Page script init error:', e);
                    }
                } else {
                    origAddEventListener(type, listener, options);
                }
            };

            scripts.forEach(function(oldScript) {
                var newScript = document.createElement('script');
                if (oldScript.src) {
                    newScript.src = oldScript.src;
                } else {
                    // 用 IIFE 包裹：页面脚本的顶层 const/let 若直接进入全局词法
                    // 环境，SPA 再次进入同一页面会抛 "Identifier already
                    // declared"，导致整段脚本不执行（表现为页面加载失败）。
                    newScript.textContent = '(function(){\n' + oldScript.textContent + '\n})();';
                }
                newScript.setAttribute('data-page-script', '');
                document.body.appendChild(newScript);
            });

            // 恢复原始 addEventListener
            document.addEventListener = origAddEventListener;
        }

        navigate(route) {
            window.history.pushState(null, '', route);
            this.loadPage(route);
        }

        _updateNavActive(route) {
            document.querySelectorAll('.nav-link').forEach(function(link) {
                var href = link.getAttribute('href');
                if (href === route) {
                    link.classList.add('active');
                } else {
                    link.classList.remove('active');
                }
            });
        }

        _bindEvents() {
            var self = this;

            // 浏览器前进/后退
            window.addEventListener('popstate', function() {
                self.loadPage(window.location.pathname);
            });

            // 拦截导航链接点击（SPA 路由）
            document.addEventListener('click', function(e) {
                var link = e.target.closest('a');
                if (!link) return;

                var href = link.getAttribute('href');
                if (!href) return;

                // 只处理相对路径
                if (!href.startsWith('/') || href.startsWith('//')) return;

                // 排除 API、静态资源、新窗口、下载
                if (href.startsWith('/api/') || href.startsWith('/static/')) return;
                if (link.target === '_blank' || link.download) return;

                e.preventDefault();
                self.navigate(href);
            });

            // 注销按钮
            var logoutBtn = document.querySelector('.dropdown-logout');
            if (logoutBtn) {
                logoutBtn.addEventListener('click', async function(e) {
                    e.preventDefault();
                    await self.logout();
                });
            }

            // 移动端抽屉导航（≤768px 生效，桌面端元素不显示）
            var menuBtn = document.getElementById('mobile-menu-btn');
            var overlay = document.getElementById('mobile-overlay');
            var sidebar = document.getElementById('app-sidebar');

            function setDrawer(open) {
                if (!sidebar || !menuBtn || !overlay) return;
                sidebar.classList.toggle('is-open', open);
                menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
                overlay.hidden = !open;
            }

            if (menuBtn) {
                menuBtn.addEventListener('click', function() {
                    setDrawer(!sidebar.classList.contains('is-open'));
                });
            }

            if (overlay) {
                overlay.addEventListener('click', function() {
                    setDrawer(false);
                });
            }

            document.addEventListener('keydown', function(e) {
                if (e.key === 'Escape') setDrawer(false);
            });

            // 抽屉内点击导航后自动收起（SPA 只替换内容区，抽屉需复位）
            if (sidebar) {
                sidebar.addEventListener('click', function(e) {
                    if (e.target.closest('a[href]')) setDrawer(false);
                });
            }

            // 触屏没有 hover：点击用户菜单区域切换下拉
            var userMenu = document.querySelector('.user-menu');
            if (userMenu) {
                userMenu.addEventListener('click', function(e) {
                    if (e.target.closest('a, button')) return;
                    userMenu.classList.toggle('is-open');
                });
            }
        }

        async logout() {
            try {
                var csrfMeta = document.querySelector('meta[name="csrf-token"]');
                var response = await fetch('/api/auth/logout', {
                    method: 'POST',
                    headers: csrfMeta ? { 'X-CSRF-Token': csrfMeta.content } : {},
                    credentials: 'include'
                });
                if (response.ok) {
                    window.location.href = '/login';
                }
            } catch (err) {
                console.error('Logout error:', err);
                if (typeof showToast === 'function') {
                    showToast('注销失败', 'error');
                }
            }
        }
    }

    document.addEventListener('DOMContentLoaded', function() {
        window.app = new App();
        window.app.init();
    });

})();